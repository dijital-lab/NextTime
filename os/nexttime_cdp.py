#!/usr/bin/env python3
"""
NextTime (OS level) - drives a course page through the Chrome DevTools Protocol.

Same job as the extension: wait for the countdown to sit at 00:00, wait a random
delay, scroll the Next button into view and click it. The difference is that the
input goes through Chrome's own input pipeline (Input.dispatchMouseEvent), so the
page sees isTrusted: true, and the real mouse and keyboard are never touched.

The Runtime domain is deliberately never used: Runtime.enable is the best-known
way pages fingerprint an attached CDP client. Only DOM, Input, Page and
Emulation are touched.
"""
import argparse
import asyncio
import collections
import contextlib
import html
import json
import math
import os
import random
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import websockets

DEFAULT_TIMER = 'in-timer h5, in-timer .dx-item h5, #ders-sayac'
DEFAULT_NEXT = ('dx-button[aria-label="İleri"], dx-button[aria-label="Ileri"], '
                '[aria-label="İleri"][role="button"], #ders-sonraki a[href]')
DEFAULT_FINISH = 'Dersi Tamamla'  # replaces Next on a lesson's last page

# XPath 1.0 has no lower-case(); fold with translate(). Turkish-aware, so
# "DERSİ TAMAMLA", "Dersi tamamla" and "DERSI TAMAMLA" all compare equal.
FOLD_FROM = 'ABCÇDEFGĞHIİJKLMNOÖPQRSŞTUÜVWXYZı'
FOLD_TO = 'abcçdefgğhiijklmnoöpqrsştuüvwxyzi'
BUTTONISH = ("self::dx-button or self::button or self::a or @role='button' or "
             "(self::input and (@type='button' or @type='submit'))")

TICK_S = 0.4
ZERO_CONFIRM_TICKS = 2    # timer must read 00:00 this many ticks in a row
POST_CLICK_WAIT_S = 3.5   # how long to watch for the lesson to advance
MAX_STALLED_CLICKS = 3    # give up after this many clicks that change nothing
DISABLED_WAIT_S = 15      # how long to wait for a disabled Next button
LOST_TIMER_S = 10         # no timer for this long -> look for the course in other tabs


class CdpError(Exception):
  pass


# ------------------------------------------------------------------ chrome

def chrome_path():
  if sys.platform == 'win32':
    roots = [os.environ.get(k) for k in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA')]
    candidates = [Path(r) / 'Google/Chrome/Application/chrome.exe' for r in roots if r]
  elif sys.platform == 'darwin':
    app = 'Google Chrome.app/Contents/MacOS/Google Chrome'
    candidates = [Path('/Applications') / app, Path.home() / 'Applications' / app]
  else:
    candidates = [Path(p) for p in ('/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium')]
  for c in candidates:
    if c.is_file():
      return str(c)
  sys.exit('Chrome not found. Pass its path with --chrome.')


def profile_dir():
  # Chrome 136+ refuses remote debugging on the default profile, and a separate
  # profile also keeps the open debug port away from the everyday logins.
  if sys.platform == 'win32':
    base = Path(os.environ['LOCALAPPDATA'])
  elif sys.platform == 'darwin':
    base = Path.home() / 'Library/Application Support'
  else:
    base = Path.home() / '.config'
  return base / 'NextTime' / 'profile'


def http_json(port, path):
  with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=1) as r:
    return json.load(r)


def ensure_chrome(args):
  try:
    http_json(args.port, '/json/version')
    return  # already running with this port
  except OSError:
    pass
  profile = profile_dir()
  profile.mkdir(parents=True, exist_ok=True)
  cmd = [
    args.chrome or chrome_path(),
    f'--remote-debugging-port={args.port}',
    f'--user-data-dir={profile}',
    '--no-first-run',
    '--no-default-browser-check',
    # Keep the page "visible" and its timers at full speed while the window
    # sits behind other windows.
    '--disable-backgrounding-occluded-windows',
    '--disable-background-timer-throttling',
    '--disable-renderer-backgrounding',
    args.url or 'about:blank',
  ]
  flags = 0
  if sys.platform == 'win32':
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
  subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   creationflags=flags, start_new_session=sys.platform != 'win32')
  deadline = time.time() + 20
  while time.time() < deadline:
    try:
      http_json(args.port, '/json/version')
      return
    except OSError:
      time.sleep(0.3)
  sys.exit(f'Chrome did not open the debug port {args.port}.')


# --------------------------------------------------------------------- cdp

class Cdp:
  """Minimal CDP client: one WebSocket per tab, request/response only."""

  def __init__(self, ws):
    self.ws = ws
    self.next_id = 0
    self.pending = {}
    self.reader = asyncio.create_task(self._read())

  @classmethod
  async def connect(cls, ws_url):
    ws = await websockets.connect(ws_url, max_size=None, open_timeout=5)
    return cls(ws)

  async def _read(self):
    try:
      async for raw in self.ws:
        msg = json.loads(raw)
        fut = self.pending.pop(msg.get('id'), None)
        if fut is None or fut.done():
          continue  # an event; nothing here subscribes to any
        if 'error' in msg:
          fut.set_exception(CdpError(msg['error'].get('message', 'CDP error')))
        else:
          fut.set_result(msg.get('result', {}))
    except websockets.ConnectionClosed:
      pass
    finally:
      for fut in self.pending.values():
        if not fut.done():
          fut.set_exception(ConnectionError('tab connection closed'))
      self.pending.clear()

  async def send(self, method, **params):
    if self.reader.done():
      raise ConnectionError('tab connection closed')
    self.next_id += 1
    fut = asyncio.get_running_loop().create_future()
    self.pending[self.next_id] = fut
    await self.ws.send(json.dumps({'id': self.next_id, 'method': method, 'params': params}))
    return await asyncio.wait_for(fut, 10)

  async def close(self):
    await self.ws.close()
    self.reader.cancel()


# -------------------------------------------------------------------- page

def parse_seconds(text):
  m = re.search(r'(\d{1,2}):(\d{2})(?::(\d{2}))?', text or '')
  if not m:
    return None
  if m.group(3) is not None:
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
  return int(m.group(1)) * 60 + int(m.group(2))


def fold(text):
  return ' '.join((text or '').split()).translate(str.maketrans(FOLD_FROM, FOLD_TO)).lower()


def finish_xpath(labels):
  """XPath for a button-like element labelled with one of the comma-separated texts.

  The length cap keeps "Dersi tamamlayabilirsiniz" (the hint next to the
  button) from matching "Dersi Tamamla".
  """
  tests = []
  for label in (fold(l) for l in (labels or '').split(',')):
    if not label or "'" in label:
      continue
    for src in ('.', '@aria-label', '@value', '@title'):
      tests.append(f"(contains(translate(normalize-space({src}),'{FOLD_FROM}','{FOLD_TO}'),'{label}')"
                   f" and string-length(normalize-space({src}))<={len(label) + 5})")
  return f"//*[{BUTTONISH}][{' or '.join(tests)}]" if tests else None


class Page:
  def __init__(self, cdp, args):
    self.cdp = cdp
    self.args = args
    self.mouse = None  # last pointer position we reported to the page
    self.finish_query = finish_xpath(args.finish_text)
    self.dom_enabled = False

  async def find_finish(self):
    """First rendered, enabled finish button, or (None, None)."""
    if not self.finish_query:
      return None, None
    if not self.dom_enabled:
      await self.cdp.send('DOM.enable')  # performSearch needs the DOM agent on
      self.dom_enabled = True
    found = await self.cdp.send('DOM.performSearch', query=self.finish_query)
    try:
      count = found.get('resultCount', 0)
      if not count:
        return None, None
      nodes = (await self.cdp.send('DOM.getSearchResults', searchId=found['searchId'],
                                   fromIndex=0, toIndex=min(count, 8)))['nodeIds']
    finally:
      with contextlib.suppress(CdpError):
        await self.cdp.send('DOM.discardSearchResults', searchId=found['searchId'])
    for node in nodes:
      if not node:
        continue
      box = await self.rect(node)
      if box and not await self.is_disabled(node):
        return node, box
    return None, None

  async def root(self):
    # Node ids from an earlier getDocument go stale once the page re-renders,
    # so every read starts from a fresh document.
    return (await self.cdp.send('DOM.getDocument', depth=0))['root']['nodeId']

  async def query_first(self, root, selector):
    for part in selector.split(','):
      sel = part.strip()
      if not sel:
        continue
      try:
        node = (await self.cdp.send('DOM.querySelector', nodeId=root, selector=sel))['nodeId']
      except CdpError:
        continue  # invalid selector fragment - skip
      if node:
        return node
    return None

  async def text(self, node):
    outer = (await self.cdp.send('DOM.getOuterHTML', nodeId=node))['outerHTML']
    return html.unescape(re.sub(r'<[^>]+>', '', outer)).strip()

  async def is_disabled(self, node):
    flat = (await self.cdp.send('DOM.getAttributes', nodeId=node))['attributes']
    attrs = dict(zip(flat[::2], flat[1::2]))
    return ('disabled' in attrs or attrs.get('aria-disabled') == 'true'
            or 'dx-state-disabled' in attrs.get('class', '').split())

  async def rect(self, node):
    """Viewport-relative CSS-pixel box of the node, or None if not rendered."""
    try:
      quads = (await self.cdp.send('DOM.getContentQuads', nodeId=node))['quads']
    except CdpError:
      return None
    for q in quads:
      xs, ys = q[0::2], q[1::2]
      left, top = min(xs), min(ys)
      w, h = max(xs) - left, max(ys) - top
      if w > 0 and h > 0:
        return left, top, w, h
    return None

  async def viewport(self):
    vp = (await self.cdp.send('Page.getLayoutMetrics'))['cssLayoutViewport']
    return vp['clientWidth'], vp['clientHeight']

  async def url(self):
    hist = await self.cdp.send('Page.getNavigationHistory')
    return hist['entries'][hist['currentIndex']]['url']

  async def snapshot(self):
    """One read of everything the loop decides on."""
    root = await self.root()
    timer = await self.query_first(root, self.args.timer)
    secs = parse_seconds(await self.text(timer)) if timer else None
    btn = await self.query_first(root, self.args.next)
    box = await self.rect(btn) if btn else None
    disabled = await self.is_disabled(btn) if box else None
    finish = False
    if not box or disabled:
      # No usable Next: the lesson's last page offers a finish button instead.
      fin, fin_box = await self.find_finish()
      if fin:
        btn, box, disabled, finish = fin, fin_box, False, True
    return {
      'timer_found': timer is not None,
      'secs': secs,
      'btn': btn if box else None,
      'disabled': disabled,
      'finish': finish,
    }

  async def lesson_advanced(self, href_before, was_finish):
    """New URL, timer running again, button gone/locked or swapped = the click landed."""
    if await self.url() != href_before:
      return True
    snap = await self.snapshot()
    if snap['secs'] is not None and snap['secs'] > 0:
      return True
    return snap['btn'] is None or snap['disabled'] or snap['finish'] != was_finish

  # ---------------------------------------------------------------- input

  async def move_to(self, x, y, vw, vh):
    """Bowed, eased pointer path instead of teleporting onto the target."""
    clamp = lambda v, hi: min(max(v, 1), hi - 2)
    if self.mouse is None:
      self.mouse = (clamp(x + random.uniform(-220, 220), vw), clamp(y + random.uniform(60, 200), vh))
    sx, sy = self.mouse
    dx, dy = x - sx, y - sy
    bow = random.uniform(-0.15, 0.15)
    steps = random.randint(9, 16)
    for i in range(1, steps + 1):
      t = i / steps
      ease = 1 - (1 - t) ** 2
      arc = bow * math.sin(math.pi * t)
      px = clamp(sx + dx * ease - dy * arc, vw)
      py = clamp(sy + dy * ease + dx * arc, vh)
      await self.cdp.send('Input.dispatchMouseEvent', type='mouseMoved', x=px, y=py, buttons=0)
      await asyncio.sleep(random.uniform(0.008, 0.024))
    self.mouse = (x, y)

  async def scroll_into_view(self, node):
    """Wheel-scroll until the button sits in the middle half of the viewport.

    Wheel events scroll whatever container is under the pointer, which also
    covers apps that scroll an inner <div> rather than the window.
    """
    vw, vh = await self.viewport()
    last_top, stuck = None, 0
    for _ in range(40):
      box = await self.rect(node)
      if not box:
        return
      left, top, w, h = box
      center = top + h / 2
      if vh * 0.25 < center < vh * 0.75:
        break
      stuck = stuck + 1 if top == last_top else 0
      if stuck >= 3:
        break  # wheel does nothing here; fall back below
      last_top = top
      px = min(max(left + w / 2, 10), vw - 10) + random.uniform(-30, 30)
      py = vh / 2 + random.uniform(-40, 40)
      await self.move_to(px, py, vw, vh)
      direction = 1 if center > vh / 2 else -1
      await self.cdp.send('Input.dispatchMouseEvent', type='mouseWheel', x=px, y=py,
                          deltaX=0, deltaY=direction * random.uniform(90, 140))
      await asyncio.sleep(random.uniform(0.04, 0.09))
    box = await self.rect(node)
    if box and not (0 <= box[1] and box[1] + box[3] <= vh):
      await self.cdp.send('DOM.scrollIntoViewIfNeeded', nodeId=node)
    await asyncio.sleep(random.uniform(0.25, 0.45))  # let smooth scrolling settle

  async def click(self, node):
    # DevExtreme listens on the inner content wrapper.
    inner = await self.query_first(node, '.dx-button-content') or node
    box = await self.rect(inner)
    if not box:
      return False
    left, top, w, h = box
    # Land somewhere in the middle third rather than the exact centre pixel.
    x = left + w * random.uniform(0.35, 0.65)
    y = top + h * random.uniform(0.35, 0.65)
    vw, vh = await self.viewport()
    await self.move_to(x, y, vw, vh)
    await asyncio.sleep(random.uniform(0.05, 0.15))
    if self.args.dry_run:
      return True
    await self.cdp.send('Input.dispatchMouseEvent', type='mousePressed', x=x, y=y,
                        button='left', buttons=1, clickCount=1)
    await asyncio.sleep(random.uniform(0.06, 0.13))
    await self.cdp.send('Input.dispatchMouseEvent', type='mouseReleased', x=x, y=y,
                        button='left', buttons=0, clickCount=1)
    return True


# --------------------------------------------------------------------- ui

def enable_vt():
  """Let the classic Windows console understand ANSI escape codes."""
  if sys.platform != 'win32':
    return
  import ctypes
  k32 = ctypes.windll.kernel32
  handle = k32.GetStdHandle(-11)
  mode = ctypes.c_uint32()
  if k32.GetConsoleMode(handle, ctypes.byref(mode)):
    k32.SetConsoleMode(handle, mode.value | 0x0004)  # ENABLE_VIRTUAL_TERMINAL_PROCESSING


class Keys:
  """Non-blocking single-key reader: returns 'esc', 'space', 'test' or None."""

  def __init__(self):
    self.active = sys.stdin.isatty()
    self.saved = None
    if self.active and sys.platform != 'win32':
      import termios
      import tty
      self.saved = termios.tcgetattr(sys.stdin.fileno())
      tty.setcbreak(sys.stdin.fileno())

  @staticmethod
  def _name(ch):
    return {'\x1b': 'esc', ' ': 'space', 't': 'test', 'T': 'test'}.get(ch)

  def read(self):
    if not self.active:
      return None
    if sys.platform == 'win32':
      import msvcrt
      while msvcrt.kbhit():
        ch = msvcrt.getwch()
        if ch in ('\x00', '\xe0'):
          msvcrt.getwch()  # arrow / function key: swallow its second half
          continue
        if self._name(ch):
          return self._name(ch)
      return None
    import select
    fd = sys.stdin.fileno()
    while select.select([fd], [], [], 0)[0]:
      ch = os.read(fd, 1).decode(errors='ignore')
      if ch == '\x1b' and select.select([fd], [], [], 0.03)[0]:
        os.read(fd, 16)  # start of an arrow-key sequence, not a lone Esc
        continue
      if self._name(ch):
        return self._name(ch)
    return None

  def restore(self):
    if self.saved is not None:
      import termios
      termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self.saved)


class Ui:
  """Popup-style panel in the terminal; plain log lines when not a terminal."""

  WIDTH = 66
  GREEN, YELLOW, RED, DIM, BOLD, RESET = '\x1b[32m', '\x1b[33m', '\x1b[31m', '\x1b[2m', '\x1b[1m', '\x1b[0m'

  def __init__(self, args):
    self.args = args
    self.tty = sys.stdout.isatty()
    self.paused = False
    self.test_requested = False
    self.fields = {'tab': '-', 'status': 'Starting...', 'next': '-', 'clicks': 0}
    self.lines = collections.deque(maxlen=8)
    self.dirty = True

  def set(self, **kw):
    for k, v in kw.items():
      if self.fields.get(k) != v:
        self.fields[k] = v
        self.dirty = True

  def status(self, text):
    self.set(status=text)

  def log(self, text):
    line = time.strftime('%H:%M:%S') + '  ' + text
    self.lines.append(line)
    self.dirty = True
    if not self.tty:
      print(line, flush=True)

  def open(self):
    if self.tty:
      enable_vt()
      sys.stdout.write('\x1b[?1049h\x1b[?25l')  # alternate screen, hide cursor

  def close(self):
    if self.tty:
      sys.stdout.write('\x1b[?25h\x1b[?1049l')
      sys.stdout.flush()

  def render(self):
    self.dirty = False
    if not self.tty:
      return
    a, f, w = self.args, self.fields, self.WIDTH
    rule = self.DIM + '─' * w + self.RESET
    if self.paused:
      badge = self.YELLOW + '❚❚ paused' + self.RESET
    else:
      badge = self.GREEN + '● running' + self.RESET
    if a.dry_run:
      badge += self.DIM + ' · dry run' + self.RESET
    next_color = {'ready': self.GREEN, 'finish button ready': self.GREEN, 'disabled': self.YELLOW, 'not found': self.RED}.get(f['next'], '')
    cut = lambda s, n=w - 10: s if len(s) <= n else s[:n - 1] + '…'
    rows = [
      ' ' + self.BOLD + 'NextTime OS' + self.RESET + ' ' * (w - 21) + badge,
      rule,
      f' Tab     {cut(str(f["tab"]))}',
      f' Status  {cut(str(f["status"]))}',
      f' Next    {next_color}{f["next"]}{self.RESET}',
      f' Clicks  {f["clicks"]}',
      f' Delay   {a.min_delay:g}–{a.max_delay:g} s · lesson dwell {a.dwell_min:g}–{a.dwell_max:g} s'
      f' · breaks {a.break_chance * 100:g}%',
      rule,
    ]
    rows += [' ' + self.DIM + cut(l, w - 1) + self.RESET for l in self.lines]
    rows += [''] * (self.lines.maxlen - len(self.lines))
    rows += [rule, ' ' + self.DIM + 'Space' + self.RESET + ' pause/resume   '
             + self.DIM + 'T' + self.RESET + ' test click   '
             + self.DIM + 'Esc' + self.RESET + ' quit']
    sys.stdout.write('\x1b[H' + '\n'.join(r + '\x1b[K' for r in rows) + '\x1b[J')
    sys.stdout.flush()


# -------------------------------------------------------------------- loop

def uniform(lo, hi):
  return random.uniform(min(lo, hi), max(lo, hi))


async def click_once(page, ui, snap):
  """Scroll + click the Next button; returns the URL before the click, or None."""
  href_before = await page.url()
  await page.scroll_into_view(snap['btn'])
  snap = await page.snapshot()  # scrolling can re-render; re-resolve the node
  if snap['btn'] is None or not await page.click(snap['btn']):
    return None
  return href_before


async def drive(page, ui, args):
  """Runs on one tab until its timer has been gone for LOST_TIMER_S."""
  await page.cdp.send('DOM.enable')
  page.dom_enabled = True
  # Other windows get the focus while the user works; some players pause
  # on blur, so the page is told it still has it.
  await page.cdp.send('Emulation.setFocusEmulationEnabled', enabled=True)

  zero_ticks, saw_countdown = 0, False
  stalled, clicks = 0, 0
  disabled_since, timer_lost_since = None, None
  # A person spends a while on every lesson, even one already at 00:00.
  lesson_start, dwell = time.time(), uniform(args.dwell_min, args.dwell_max)

  while True:
    await asyncio.sleep(TICK_S)
    now = time.time()
    snap = await page.snapshot()
    ui.set(next='not found' if snap['btn'] is None else 'disabled' if snap['disabled']
           else 'finish button ready' if snap['finish'] else 'ready')

    if ui.test_requested:
      ui.test_requested = False
      if snap['btn'] is None:
        ui.log('Test click: Next button not found')
      elif await click_once(page, ui, snap) is None:
        ui.log('Test click: button could not be clicked')
      else:
        ui.log('Test click sent' + (' (dry run - no click)' if args.dry_run else ''))
      continue

    if ui.paused:
      zero_ticks = 0
      ui.status('Paused - press Space to resume')
      continue

    usable = snap['btn'] is not None and not snap['disabled']
    no_countdown = snap['secs'] is None
    if no_countdown and usable:
      # No countdown on screen (some players swap it for a "you may finish" /
      # "lesson done" note): a usable button is then the go-ahead.
      snap['secs'] = 0
    if snap['secs'] is None:
      zero_ticks = 0
      if snap['timer_found']:
        # Countdown note without digits and nothing to press: a quiz is open,
        # or this was the last lesson. Stay attached and wait.
        timer_lost_since = None
        ui.status('No countdown, nothing to click (quiz open or course finished?)')
        continue
      timer_lost_since = timer_lost_since or now
      if now - timer_lost_since > LOST_TIMER_S:
        return
      ui.status('Waiting for timer...')
      continue
    timer_lost_since = None

    if stalled >= MAX_STALLED_CLICKS:
      # Stay quiet, but recover by itself once the timer runs again.
      if snap['secs'] > 0:
        stalled, saw_countdown = 0, True
        ui.log('Timer running again - resuming')
      else:
        ui.status('Stopped - page did not change')
      continue

    if snap['secs'] > 0:
      saw_countdown, zero_ticks, disabled_since = True, 0, None
      m, s = divmod(snap['secs'], 60)
      ui.status(f'Counting: {m:02d}:{s:02d}')
      continue

    if args.require_countdown and not saw_countdown and not no_countdown:
      ui.status('At 00:00 - waiting to see a real countdown first')
      continue

    zero_ticks += 1
    if zero_ticks < ZERO_CONFIRM_TICKS:
      continue

    if snap['btn'] is None:
      ui.status('Next button not found')
      continue
    if snap['disabled']:
      disabled_since = disabled_since or now
      ui.status('Timer done - waiting for Next')
      if now - disabled_since < DISABLED_WAIT_S:
        continue
      # Still disabled after the grace window - try anyway.

    fire_at = max(now + uniform(args.min_delay, args.max_delay), lesson_start + dwell)
    if random.random() < args.break_chance:
      pause = uniform(args.break_min, args.break_max)
      fire_at += pause
      ui.log(f'Taking a {pause:.0f}s break')
    aborted = False
    while time.time() < fire_at:
      if ui.paused or ui.test_requested:
        aborted = True
        break
      what = 'the finish button' if snap['finish'] else 'Next'
      ui.status(f'Clicking {what} in {math.ceil(fire_at - time.time())}s')
      await asyncio.sleep(0.2)
    if aborted:
      zero_ticks = 0
      continue

    snap = await page.snapshot()
    if snap['btn'] is None or (snap['secs'] or 0) > 0:
      zero_ticks = 0  # button went away or a countdown started while we waited
      continue
    was_finish = snap['finish']
    href_before = await click_once(page, ui, snap)
    if href_before is None:
      zero_ticks = 0
      continue
    clicks += 1
    ui.set(clicks=clicks)
    deadline = time.time() + POST_CLICK_WAIT_S

    if args.dry_run:
      ui.log(f'Dry run - pointer on {"the finish button" if was_finish else "Next"}, no click ({clicks})')
      advanced = True
    else:
      advanced = False
      while not advanced and time.time() < deadline:
        await asyncio.sleep(0.25)
        advanced = await page.lesson_advanced(href_before, was_finish)
      ui.log(f'Clicked {"finish button" if was_finish else "Next"} ({clicks}) - '
             + ('lesson advanced' if advanced else 'no change'))

    stalled = 0 if advanced else stalled + 1
    if stalled >= MAX_STALLED_CLICKS:
      ui.log(f'{MAX_STALLED_CLICKS} clicks changed nothing - stopping until the timer runs again')
    # Always sit out the full grace period, like the extension's cooldown:
    # without it, lessons that open already at 00:00 go by every 3-4 s.
    await asyncio.sleep(max(0, deadline - time.time()))
    if advanced:
      lesson_start, dwell = time.time(), uniform(args.dwell_min, args.dwell_max)
    zero_ticks, saw_countdown, disabled_since = 0, False, None


async def find_course_tab(ui, args):
  """First open tab whose page contains the timer."""
  while True:
    try:
      targets = http_json(args.port, '/json/list')
    except OSError:
      raise RuntimeError('Lost the connection to Chrome (was the NextTime window closed?)')
    for t in targets:
      if t.get('type') != 'page' or not t.get('webSocketDebuggerUrl'):
        continue
      if args.match and args.match not in t.get('url', ''):
        continue
      try:
        cdp = await Cdp.connect(t['webSocketDebuggerUrl'])
      except (OSError, websockets.InvalidHandshake, asyncio.TimeoutError):
        continue
      page = Page(cdp, args)
      try:
        snap = await page.snapshot()
        if snap['timer_found'] or snap['btn'] is not None:
          return page, t.get('title') or t.get('url')
      except (CdpError, ConnectionError, asyncio.TimeoutError):
        pass
      await cdp.close()
    ui.set(tab='-', next='-')
    ui.status('Open the course in the NextTime Chrome window...')
    await asyncio.sleep(2)


async def work(ui, args):
  while True:
    page, title = await find_course_tab(ui, args)
    ui.set(tab=title)
    ui.log(f'Attached to: {title}')
    try:
      await drive(page, ui, args)
      ui.log('Timer gone - looking for the course again')
    except (ConnectionError, CdpError, asyncio.TimeoutError) as err:
      ui.log(f'Tab lost ({err}) - looking for the course again')
    finally:
      await page.cdp.close()


async def main(args):
  ensure_chrome(args)
  ui, keys = Ui(args), Keys()
  if not ui.tty:
    print(f'NextTime OS - Chrome debug port {args.port}, profile: {profile_dir()}', flush=True)
  ui.log('Log in to the course in the NextTime Chrome window')
  ui.open()
  worker = asyncio.create_task(work(ui, args))
  try:
    while not worker.done():
      key = keys.read()
      if key == 'esc':
        break
      if key == 'space':
        ui.paused = not ui.paused
        ui.log('Paused' if ui.paused else 'Resumed')
      if key == 'test':
        ui.test_requested = True
      if ui.dirty:
        ui.render()
      await asyncio.sleep(0.05)
  finally:
    worker.cancel()
    with contextlib.suppress(asyncio.CancelledError):
      await worker
    keys.restore()
    ui.close()
  if worker.cancelled():
    return 0
  err = worker.exception()
  if err:
    print(f'NextTime stopped: {err}')
    return 1
  return 0


def parse_args():
  p = argparse.ArgumentParser(description='Clicks Next when the course timer reaches 00:00, via Chrome DevTools Protocol.')
  p.add_argument('--url', help='page to open when Chrome is started')
  p.add_argument('--match', help='only use tabs whose URL contains this text')
  p.add_argument('--min-delay', type=float, default=3.0, help='seconds after 00:00, lower bound (default 3)')
  p.add_argument('--max-delay', type=float, default=6.0, help='seconds after 00:00, upper bound (default 6)')
  p.add_argument('--dwell-min', type=float, default=8.0, help='least time spent on a lesson, lower bound (default 8)')
  p.add_argument('--dwell-max', type=float, default=20.0, help='least time spent on a lesson, upper bound (default 20)')
  p.add_argument('--break-chance', type=float, default=0.15, help='chance of an extra break before a click, 0-1 (default 0.15)')
  p.add_argument('--break-min', type=float, default=10.0, help='break length, lower bound in seconds (default 10)')
  p.add_argument('--break-max', type=float, default=30.0, help='break length, upper bound in seconds (default 30)')
  p.add_argument('--timer', default=DEFAULT_TIMER, help='timer selector(s), comma-separated')
  p.add_argument('--next', default=DEFAULT_NEXT, help='Next button selector(s), comma-separated')
  p.add_argument('--finish-text', default=DEFAULT_FINISH,
                 help='text of the finish-lesson button(s), comma-separated; "" turns it off')
  p.add_argument('--require-countdown', action='store_true', help='only fire after seeing the timer above 00:00')
  p.add_argument('--dry-run', action='store_true', help='do everything except the actual click')
  p.add_argument('--port', type=int, default=9333, help='DevTools port (default 9333)')
  p.add_argument('--chrome', help='path to the Chrome executable')
  return p.parse_args()


if __name__ == '__main__':
  if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
  try:
    sys.exit(asyncio.run(main(parse_args())))
  except KeyboardInterrupt:
    print('\nNextTime stopped.')
