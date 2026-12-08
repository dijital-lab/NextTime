# NextTime

A Chrome extension (Manifest V3) that watches a countdown timer on a page and, a few
random seconds after it reaches `00:00`, scrolls the Next button into view and clicks it.

Built for Angular + DevExtreme course players, but the selectors are configurable so it
works anywhere the same pattern appears.

## Install

No build step, no dependencies. Load it unpacked:

1. Open `chrome://extensions`
2. Turn on **Developer mode** (top right)
3. **Load unpacked** → select this folder
4. Reload any already-open tab (content scripts are not injected retroactively)

Same steps on Windows, macOS and Linux. The folder can be copied and zipped as-is.

## Use

Click the toolbar icon:

| Setting | Default | Notes |
| --- | --- | --- |
| Auto-click enabled | off | Master switch. Nothing runs until this is on. |
| Delay after 00:00 | 2–3 s | Uniform random between min and max. |
| Scroll the button into view first | on | Smooth-scrolls and waits for the scroll to settle. |
| Show status badge on the page | off | Debug aid. See *Footprint* below. |
| Only fire after seeing a real countdown | off | Turn on if a page legitimately sits at `00:00`. |
| Selectors | see below | Comma-separated; each fragment is tried in order. |

**Test click now** fires one click immediately, to confirm the Next selector matches.

### Default selectors

```
timer: in-timer h5, in-timer .dx-item h5, #ders-sayac
next:  dx-button[aria-label="İleri"], dx-button[aria-label="Ileri"], [aria-label="İleri"][role="button"], #ders-sonraki a[href]
finish button text: Dersi Tamamla
```

Two kinds of player are covered by these defaults:

- **Timer + Next** — an `mm:ss` timer that sits at `00:00`, then a Next button.
- **Countdown badge + finish + next-lesson link** — a badge reads `Kalan süre: mm:ss`, is
  replaced by a "you may finish" note when the time is up, the finish button completes the
  lesson and only then a "Sonraki ders" link appears. With no digits left on screen, a
  usable button is the go-ahead. If finishing opens a quiz, nothing is clickable and the
  watcher waits for a person.

On a lesson's last page there is no Next; the page offers a finish button instead
("Dersi Tamamla"). When Next is missing or disabled, the watcher looks for a button-like
element (`dx-button`, `button`, `[role="button"]`, `a`, `input`) whose text or `aria-label`
is the finish text (case-insensitive, Turkish-aware) and clicks that. Several texts can be
given comma-separated; an empty value turns this off.

The timer text is parsed as `mm:ss` or `hh:mm:ss`, anywhere inside the element.

## Safety behaviour

- **Zero-confirm** — the timer must read `00:00` for two consecutive polls before arming.
- **Disabled button** — if the Next button carries `dx-state-disabled` / `aria-disabled`,
  it waits up to 15 s for it to become active.
- **Stall guard** — after a click the page is fingerprinted (`location.href` + body text
  length). Three consecutive clicks that change nothing stop the watcher, so it never
  hammers a dead button at the end of a course. It resumes on its own once the timer runs
  again.
- **One click per lesson** — the pointer/mouse chain is dispatched once; there is no
  `.click()` fallback on the success path, which would otherwise fire handlers twice.

## Footprint

Everything is local. The extension makes no network requests of any kind, and reads
nothing off the page beyond the timer text and the button state.

Verified against the mock page in `test/`:

- No DOM mutations while the badge is off — the only mutations a site observes are its own.
- No stylesheet is injected, so nothing appears in `document.styleSheets`.
- With the badge on, it lives in a **closed** shadow root on an anonymous, class-less
  `<div>`: `host.shadowRoot` is `null` to page scripts, `.pill` is not findable, and its
  text does not appear in `document.body.textContent`.
- Content script variables live in Chrome's isolated world and are invisible to page JS.
- Click coordinates are randomised within the middle third of the button.

**The one thing that remains detectable:** synthetic events carry `isTrusted: false`.
A page that checks `event.isTrusted` in its click handler can tell the click was not
made by a human. There is no way around this from a content script — only the
`chrome.debugger` API can produce trusted input, and that shows a permanent
"extension is debugging this browser" banner, which is far more conspicuous. Most
course players do not check it, but it is not a guarantee.

The popup shows, per site, whether it does: after each click the extension watches for
the lesson to advance (new URL, timer running again, Next button gone or disabled).

| Popup line | Meaning |
| --- | --- |
| `isTrusted check: unknown` | No click judged on this site yet — use **Test click now** once the timer is at `00:00`. |
| `isTrusted check: none` | A synthetic click advanced the lesson; the site acts on `isTrusted: false`. |
| `isTrusted check: likely` | An enabled Next button was clicked and nothing advanced. |

"None" means the site does not *reject* synthetic clicks; it cannot see whether a site
silently records `isTrusted` and reports it. One "none" outweighs later dead clicks,
so the end of a course does not flip the verdict. Clicks on a disabled button are not
counted.

## Testing

`test/mock-page.html` reproduces the real page structure (an `<in-timer><h5>` counting
down, a `dx-button[aria-label="İleri"]` below the fold) and stubs the `chrome.*` APIs so
`content.js` can be loaded as a plain script. Open it directly in a browser:

```
file:///C:/Projects/NextTime/test/mock-page.html      # badge off
file:///C:/Projects/NextTime/test/mock-page.html?hud=1 # badge on
file:///C:/Projects/NextTime/test/mock-page.html?finish=3            # finish button after lesson 3
file:///C:/Projects/NextTime/test/mock-finish-page.html?last=3       # badge + finish + next-lesson link
```

The on-page log records each click, the lesson it advanced to, and the scroll position.
Add `?strict=1` to make the mock reject `isTrusted: false` clicks, which should drive the
verdict to "likely"; `await __mockStatus()` in the console returns the popup's payload.

## Files

```
manifest.json   MV3 manifest
config.js       default settings, shared by the popup and the content script
content.js      timer polling, click scheduling, event dispatch, stall guard
popup.html/css/js  settings UI (EN/TR)
icons/          generated PNGs
test/           mock course page
os/             NextTime OS: the same watcher in Python over the DevTools Protocol,
                with trusted clicks (see os/README.md)
```

---

Note: auto-advancing a timed course bypasses a seat-time requirement the provider set
deliberately, which is usually a terms-of-service matter. The exposure is account-level,
not legal.
