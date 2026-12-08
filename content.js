/**
 * NextTime — content script.
 *
 * Polls a countdown timer element. When it reads 00:00 and stays there,
 * waits a random delay, scrolls the Next button (or, on a lesson's last page,
 * the finish button) into view and clicks it
 * with a full pointer/mouse event chain (DevExtreme ignores bare .click()
 * on the host element).
 */
(() => {
  if (window.__nextTimeInjected) return;
  window.__nextTimeInjected = true;

  const DEFAULTS = NEXTTIME_DEFAULTS; // from config.js, loaded first

  const TICK_MS = 400;
  const ZERO_CONFIRM_TICKS = 2;   // timer must read 00:00 this many ticks in a row
  const POST_CLICK_WAIT_MS = 3500; // grace period before we look at the page again
  const MAX_STALLED_CLICKS = 3;    // give up after this many clicks that change nothing
  const DISABLED_WAIT_MS = 15000;  // how long to wait for a disabled Next button

  const STRINGS = {
    en: {
      off: 'Off',
      searching: 'Waiting for timer…',
      counting: t => `Counting: ${t}`,
      waitingBtn: 'Timer done — waiting for Next',
      firing: s => `Clicking Next in ${s}s`,
      clicked: n => `Clicked (${n})`,
      stalled: 'Stopped — page did not change',
      noButton: 'Next button not found'
    },
    tr: {
      off: 'Kapalı',
      searching: 'Sayaç aranıyor…',
      counting: t => `Sayaç: ${t}`,
      waitingBtn: 'Süre bitti — İleri bekleniyor',
      firing: s => `${s} sn sonra İleri`,
      clicked: n => `Tıklandı (${n})`,
      stalled: 'Durdu — sayfa değişmedi',
      noButton: 'İleri butonu bulunamadı'
    }
  };

  let cfg = { ...DEFAULTS };
  let hudHost = null;   // anonymous <div> in the page, carries a closed shadow root
  let hudEl = null;     // the pill, lives inside the shadow root
  let timerId = null;

  // Runtime state
  let phase = 'idle';        // idle | armed | pending | cooldown | stalled
  let zeroTicks = 0;
  let sawCountdown = false;  // timer was observed above zero at least once
  let pendingTimeout = null;
  let fireAt = 0;
  let clickCount = 0;
  let stalledClicks = 0;
  let cooldownUntil = 0;
  let disabledSince = 0;
  let fingerprintBefore = '';
  // Whether this site acts on synthetic (isTrusted: false) clicks, judged from
  // what the page did after one of our clicks: unknown | accepted | ignored.
  let trustVerdict = 'unknown';

  /* ---------------------------------------------------------------- utils */

  const s = () => STRINGS[cfg.lang] || STRINGS.en;

  function log(...args) {
    if (window.__nextTimeDebug) console.log('[NextTime]', ...args);
  }

  function parseSeconds(text) {
    if (!text) return null;
    const m = String(text).match(/(\d{1,2}):(\d{2})(?::(\d{2}))?/);
    if (!m) return null;
    return m[3] !== undefined
      ? Number(m[1]) * 3600 + Number(m[2]) * 60 + Number(m[3])
      : Number(m[1]) * 60 + Number(m[2]);
  }

  function queryFirst(selector) {
    if (!selector) return null;
    for (const part of selector.split(',')) {
      const sel = part.trim();
      if (!sel) continue;
      try {
        const el = document.querySelector(sel);
        if (el) return el;
      } catch (_) { /* invalid selector fragment — skip */ }
    }
    return null;
  }

  const BUTTONISH = 'dx-button, button, [role="button"], a, input[type="button"], input[type="submit"]';

  // Turkish-aware fold: "DERSİ TAMAMLA", "Dersi tamamla" and "DERSI TAMAMLA" all compare equal.
  function fold(text) {
    return String(text || '').replace(/\s+/g, ' ').trim().toLocaleLowerCase('tr').replace(/ı/g, 'i');
  }

  /**
   * Button-like element whose label is one of the comma-separated texts. The
   * length cap keeps "Dersi tamamlayabilirsiniz" (the hint next to the button)
   * from matching "Dersi Tamamla".
   */
  function findByText(labels) {
    const wanted = String(labels || '').split(',').map(fold).filter(Boolean);
    if (!wanted.length) return null;
    for (const el of document.querySelectorAll(BUTTONISH)) {
      const texts = [el.textContent, el.getAttribute('aria-label'), el.value, el.title].map(fold);
      const hit = texts.some(t => t && wanted.some(w => t.includes(w) && t.length <= w.length + 5));
      if (hit && isVisible(el)) return el;
    }
    return null;
  }

  /** Next while it is usable; otherwise the lesson's finish button, if it is there. */
  function findActionButton() {
    const next = queryFirst(cfg.nextSelector);
    if (next && isVisible(next) && !isDisabled(next)) return next;
    const finish = findByText(cfg.finishText);
    if (finish && !isDisabled(finish)) return finish;
    return next;
  }

  function isVisible(el) {
    if (!el) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  }

  function isDisabled(el) {
    if (!el) return true;
    if (el.disabled) return true;
    if (el.getAttribute('aria-disabled') === 'true') return true;
    if (el.classList.contains('dx-state-disabled')) return true;
    return !!el.closest('.dx-state-disabled');
  }

  /**
   * Cheap "did the page actually change?" signal, used to stop runaway clicking
   * on a dead Next button. The HUD text is not counted here because it lives in a
   * shadow root and textContent does not cross shadow boundaries.
   */
  function fingerprint() {
    return location.href + '|' + (document.body ? document.body.textContent.length : 0);
  }

  function randomDelay() {
    const lo = Math.min(cfg.minDelayMs, cfg.maxDelayMs);
    const hi = Math.max(cfg.minDelayMs, cfg.maxDelayMs);
    return lo + Math.random() * (hi - lo);
  }

  /* ---------------------------------------------------------------- click */

  function dispatchRealClick(el) {
    // DevExtreme listens on the inner content wrapper via pointer events.
    const target = el.querySelector('.dx-button-content') || el;
    const r = target.getBoundingClientRect();
    // Land somewhere in the middle third rather than the exact centre pixel.
    const x = Math.round(r.left + r.width * (0.35 + Math.random() * 0.3));
    const y = Math.round(r.top + r.height * (0.35 + Math.random() * 0.3));
    const base = {
      bubbles: true, cancelable: true, composed: true, view: window,
      clientX: x, clientY: y, screenX: x, screenY: y, detail: 1, button: 0
    };
    const pointer = { ...base, pointerId: 1, pointerType: 'mouse', isPrimary: true, width: 1, height: 1 };

    try {
      target.dispatchEvent(new PointerEvent('pointerover', { ...pointer, buttons: 0 }));
      target.dispatchEvent(new PointerEvent('pointerenter', { ...pointer, buttons: 0 }));
      target.dispatchEvent(new MouseEvent('mouseover', { ...base, buttons: 0 }));
      target.dispatchEvent(new MouseEvent('mousemove', { ...base, buttons: 0 }));
      target.dispatchEvent(new PointerEvent('pointerdown', { ...pointer, buttons: 1 }));
      target.dispatchEvent(new MouseEvent('mousedown', { ...base, buttons: 1 }));
      if (typeof el.focus === 'function') el.focus({ preventScroll: true });
      target.dispatchEvent(new PointerEvent('pointerup', { ...pointer, buttons: 0 }));
      target.dispatchEvent(new MouseEvent('mouseup', { ...base, buttons: 0 }));
      target.dispatchEvent(new MouseEvent('click', { ...base, buttons: 0 }));
    } catch (err) {
      // Only fall back to a native activation if the chain could not be sent —
      // calling it unconditionally would fire the handler a second time.
      log('event chain failed, falling back to .click()', err);
      if (typeof target.click === 'function') target.click();
    }
  }

  /** Smooth-scroll to the element and wait until the scrolling actually settles. */
  async function scrollIntoViewAndSettle(el, maxWaitMs = 1500) {
    el.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'smooth' });
    const deadline = Date.now() + maxWaitMs;
    let last = null;
    let stable = 0;
    while (Date.now() < deadline) {
      await new Promise(r => setTimeout(r, 80));
      const y = Math.round(el.getBoundingClientRect().top);
      stable = y === last ? stable + 1 : 0;
      last = y;
      if (stable >= 2) break;
    }
  }

  /**
   * Did the click move the course on? Body text length is too noisy for this
   * (a page that logs "click rejected" changes it too), so only count signals
   * of a new lesson: new URL, timer running again, Next button gone or locked.
   */
  function lessonAdvanced(hrefBefore, btn) {
    if (location.href !== hrefBefore) return true;
    const timerEl = queryFirst(cfg.timerSelector);
    const secs = timerEl ? parseSeconds(timerEl.textContent) : null;
    if (secs !== null && secs > 0) return true;
    return !btn.isConnected || !isVisible(btn) || isDisabled(btn);
  }

  /**
   * An advance after our click proves the site accepts isTrusted: false.
   * No advance on an enabled button suggests it filters them out; a disabled
   * button proves nothing, and one "accepted" outweighs later dead clicks
   * (e.g. the last lesson of a course).
   */
  function judgeTrust(advanced, wasDisabled) {
    let next = trustVerdict;
    if (advanced) next = 'accepted';
    else if (!wasDisabled && trustVerdict !== 'accepted') next = 'ignored';
    if (next === trustVerdict) return;
    trustVerdict = next;
    chrome.storage.local.get({ trustByHost: {} }, v => {
      v.trustByHost[location.hostname] = trustVerdict;
      chrome.storage.local.set({ trustByHost: v.trustByHost });
    });
  }

  async function clickNext(btn) {
    if (cfg.autoScroll) await scrollIntoViewAndSettle(btn);
    fingerprintBefore = fingerprint();
    const hrefBefore = location.href;
    const wasDisabled = isDisabled(btn);
    dispatchRealClick(btn);
    // Sample through the grace period: a short next lesson can already be back
    // at 00:00 by the end of it, so one late look would miss the advance.
    const deadline = Date.now() + POST_CLICK_WAIT_MS;
    const watch = setInterval(() => {
      const advanced = lessonAdvanced(hrefBefore, btn);
      if (!advanced && Date.now() < deadline) return;
      clearInterval(watch);
      judgeTrust(advanced, wasDisabled);
    }, 250);
    clickCount += 1;
    chrome.storage.local.set({ clickCount });
    setHud(s().clicked(clickCount), 'ok');
    log('clicked next', clickCount);
  }

  /* ------------------------------------------------------------------ hud */

  // Styles live here rather than in an injected stylesheet: a manifest CSS file
  // shows up in the page's document.styleSheets, which is an obvious footprint.
  const HUD_CSS = `
    .pill {
      position: fixed; right: 12px; bottom: 12px; max-width: 260px;
      padding: 6px 12px; border-radius: 999px;
      font: 500 12px/1.4 system-ui, -apple-system, "Segoe UI", sans-serif;
      color: #fff; background: rgba(24,24,27,.88);
      border: 1px solid rgba(255,255,255,.14);
      box-shadow: 0 4px 14px rgba(0,0,0,.28);
      cursor: pointer; user-select: none;
    }
    .pill[data-state="off"]  { background: rgba(82,82,91,.85); }
    .pill[data-state="run"]  { background: rgba(22,101,52,.9); }
    .pill[data-state="fire"] { background: rgba(180,83,9,.92); }
    .pill[data-state="ok"]   { background: rgba(21,128,61,.94); }
    .pill[data-state="warn"] { background: rgba(153,27,27,.92); }
  `;

  function ensureHud() {
    if (!cfg.showHud) { removeHud(); return; }
    if (hudEl && hudHost && hudHost.isConnected) return;
    if (window.top !== window.self) return; // only the top frame paints a HUD

    // Anonymous host with no class or id, and a *closed* shadow root: page
    // scripts cannot reach into it via .shadowRoot and have no stable selector.
    hudHost = document.createElement('div');
    hudHost.style.cssText = 'all:initial;position:fixed;z-index:2147483647;';
    const root = hudHost.attachShadow({ mode: 'closed' });
    const style = document.createElement('style');
    style.textContent = HUD_CSS;
    hudEl = document.createElement('div');
    hudEl.className = 'pill';
    hudEl.addEventListener('click', removeHud);
    root.append(style, hudEl);
    (document.body || document.documentElement).appendChild(hudHost);
  }

  function removeHud() {
    if (hudHost) hudHost.remove();
    hudHost = null;
    hudEl = null;
  }

  function setHud(text, state) {
    if (!cfg.showHud) return;
    ensureHud();
    if (!hudEl) return;
    hudEl.textContent = 'NextTime · ' + text;
    hudEl.dataset.state = state || 'idle';
  }

  /* ----------------------------------------------------------------- loop */

  function reset(nextPhase) {
    phase = nextPhase || 'idle';
    zeroTicks = 0;
    if (pendingTimeout) { clearTimeout(pendingTimeout); pendingTimeout = null; }
  }

  function tick() {
    if (!cfg.enabled) {
      if (window.top === window.self) setHud(s().off, 'off');
      return;
    }
    const now = Date.now();

    // Stalled: stay quiet, but recover by itself once the timer runs again.
    if (phase === 'stalled') {
      const el = queryFirst(cfg.timerSelector);
      const secs = el ? parseSeconds(el.textContent) : null;
      if (secs !== null && secs > 0) {
        stalledClicks = 0;
        sawCountdown = true;
        reset('idle');
      }
      return;
    }

    // Waiting out the grace period after a click.
    if (phase === 'cooldown') {
      if (now < cooldownUntil) return;
      const changed = fingerprint() !== fingerprintBefore;
      stalledClicks = changed ? 0 : stalledClicks + 1;
      if (stalledClicks >= MAX_STALLED_CLICKS) {
        phase = 'stalled';
        setHud(s().stalled, 'warn');
        log('stalled — giving up');
        return;
      }
      reset('idle');
      sawCountdown = false;
      return;
    }

    if (phase === 'pending') {
      const left = Math.max(0, Math.ceil((fireAt - now) / 1000));
      setHud(s().firing(left), 'fire');
      return;
    }

    const timerEl = queryFirst(cfg.timerSelector);
    let seconds = timerEl ? parseSeconds(timerEl.textContent) : null;
    const noCountdown = seconds === null;
    if (noCountdown) {
      // No countdown on screen (some players swap it for a "you may finish" /
      // "lesson done" note): a usable button is then the go-ahead.
      const ready = findActionButton();
      if (!ready || !isVisible(ready) || isDisabled(ready)) {
        if (window.top === window.self) setHud(s().searching, 'idle');
        return;
      }
      seconds = 0;
    }

    if (seconds > 0) {
      sawCountdown = true;
      zeroTicks = 0;
      disabledSince = 0;
      setHud(s().counting(timerEl.textContent.trim()), 'run');
      return;
    }

    // seconds === 0
    if (cfg.requireCountdown && !sawCountdown && !noCountdown) {
      setHud(s().counting('00:00'), 'run');
      return;
    }

    zeroTicks += 1;
    if (zeroTicks < ZERO_CONFIRM_TICKS) return;

    const btn = findActionButton();
    if (!btn || !isVisible(btn)) {
      setHud(s().noButton, 'warn');
      return;
    }
    if (isDisabled(btn)) {
      if (!disabledSince) disabledSince = now;
      setHud(s().waitingBtn, 'warn');
      if (now - disabledSince < DISABLED_WAIT_MS) return;
      // Still disabled after the grace window — fall through and try anyway.
    }

    // Arm the delayed click.
    const delay = randomDelay();
    fireAt = now + delay;
    phase = 'pending';
    setHud(s().firing(Math.ceil(delay / 1000)), 'fire');
    pendingTimeout = setTimeout(async () => {
      pendingTimeout = null;
      const target = findActionButton();
      if (!target || !isVisible(target)) {
        reset('idle');
        setHud(s().noButton, 'warn');
        return;
      }
      const lateTimer = queryFirst(cfg.timerSelector);
      if (lateTimer && parseSeconds(lateTimer.textContent) > 0) {
        reset('idle'); // a countdown started while we were waiting
        return;
      }
      await clickNext(target);
      sawCountdown = false;
      zeroTicks = 0;
      cooldownUntil = Date.now() + POST_CLICK_WAIT_MS;
      phase = 'cooldown';
    }, delay);
  }

  /* ------------------------------------------------------------- lifecycle */

  function start() {
    if (timerId) clearInterval(timerId);
    timerId = setInterval(tick, TICK_MS);
    tick();
  }

  function applyConfig(next) {
    const wasEnabled = cfg.enabled;
    cfg = nextTimeMigrate({ ...DEFAULTS, ...next });
    if (!cfg.enabled) {
      reset('idle');
      sawCountdown = false;
      stalledClicks = 0;
      if (window.top === window.self) setHud(s().off, 'off');
    } else if (!wasEnabled) {
      reset('idle');
      stalledClicks = 0;
    }
    if (!cfg.showHud) removeHud();
  }

  chrome.storage.sync.get(DEFAULTS, stored => {
    applyConfig(stored);
    chrome.storage.local.get({ clickCount: 0, trustByHost: {} }, v => {
      clickCount = v.clickCount;
      trustVerdict = v.trustByHost[location.hostname] || 'unknown';
    });
    start();
  });

  chrome.storage.onChanged.addListener((changes, area) => {
    if (area !== 'sync') return;
    chrome.storage.sync.get(DEFAULTS, applyConfig);
  });

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.type === 'nexttime:status') {
      const timerEl = queryFirst(cfg.timerSelector);
      const btn = findActionButton();
      sendResponse({
        frameIsTop: window.top === window.self,
        phase,
        timerFound: !!timerEl,
        timerText: timerEl ? timerEl.textContent.trim() : null,
        buttonFound: !!btn,
        buttonDisabled: btn ? isDisabled(btn) : null,
        clickCount,
        trustVerdict
      });
      return true;
    }
    if (msg?.type === 'nexttime:testClick') {
      const btn = findActionButton();
      if (!btn) { sendResponse({ ok: false, reason: 'not-found' }); return true; }
      clickNext(btn).then(() => sendResponse({ ok: true }));
      return true;
    }
    return false;
  });
})();
