# NextTime OS

The OS-level sibling of the extension. Same job — when the course timer sits at `00:00`,
wait a random 2–3 s, scroll to **Next** and click it — but driven from Python through the
Chrome DevTools Protocol instead of a content script.

| | Extension | NextTime OS |
| --- | --- | --- |
| Click | `dispatchEvent`, `isTrusted: false` | `Input.dispatchMouseEvent`, `isTrusted: true` |
| Your mouse / keyboard | untouched | untouched |
| Chrome profile | your normal one | a separate one (`NextTime\profile`) |
| Runs behind other windows | yes | yes |

## Run

Requires Python 3.9+ and Google Chrome.

- **Windows:** double-click the `NextTime` shortcut (or `NextTime.bat` itself). The
  shortcut stores absolute paths — if the folder moves, recreate it or use the `.bat`.
- **macOS:** double-click `NextTime.command` (first time: right-click → Open, or
  `chmod +x NextTime.command`)

The first run creates a `.venv` here and installs `websockets` (the only dependency —
the standard library has no WebSocket client). It then opens a **separate Chrome window**
with its own profile. Log in to the course there once; the login is kept for next time.
Open a lesson and leave the window anywhere on screen — the script finds the tab with the
timer by itself.

The console shows a popup-style panel — tab, status, Next button state, click count,
timing settings and the last events:

| Key | Action |
| --- | --- |
| `Space` | pause / resume |
| `T` | test click on Next now |
| `Esc` | stop and close the console (the Chrome window stays open) |

Do not install the NextTime extension in this profile, or both will click.

## Options

```
--min-delay 3 --max-delay 6   delay after 00:00, in seconds
--dwell-min 8 --dwell-max 20  least time spent on each lesson, even one that opens at 00:00
--break-chance 0.15           chance of an extra break before a click
--break-min 10 --break-max 30 break length, in seconds
--require-countdown           only fire after seeing the timer above 00:00
--dry-run                     move the pointer onto Next but do not click
--match <text>                only use tabs whose URL contains <text>
--url <url>                   page to open when Chrome is started
--timer / --next <selectors>  same defaults as the extension
--finish-text "Dersi Tamamla" text of the finish button shown instead of Next on a
                              lesson's last page; comma-separated, "" turns it off
--port 9333                   DevTools port
--chrome <path>               Chrome executable, if not in the default location
```

## How it behaves

Pacing is slower and less regular than the extension: a 3–6 s delay after `00:00`, at
least 8–20 s on every lesson (so lessons that open already at `00:00` are not flicked
through every few seconds), a 15% chance of a 10–30 s break before a click, and the
extension's 3.5 s cooldown after every click.

Same safety rules as the extension: two consecutive `00:00` reads before arming, up to
15 s of waiting for a disabled button, and a stall guard that stops after three clicks
that do not advance the lesson (it resumes once the timer runs again). "Advanced" means
a new URL, the timer running again, or the Next button gone or disabled.

The pointer travels along a short eased, slightly bowed path; the page is scrolled with
mouse-wheel events (which also scroll inner containers), falling back to
`scrollIntoViewIfNeeded`; clicks land in the middle third of the button.

The page is told it still has focus (`Emulation.setFocusEmulationEnabled`) while you work
in other windows, and Chrome is started with background throttling and occlusion
detection off, so a covered window keeps the page visible and its timers at full speed.

## Footprint

- The `Runtime` domain is never enabled — that is the best-known way pages detect an
  attached CDP client. Only `DOM`, `Input`, `Page` and `Emulation` are used.
- The debug port listens on `127.0.0.1` only, but any program on this machine can attach
  to it while Chrome runs. That is why it uses a separate profile holding nothing but the
  course login; Chrome 136+ also refuses remote debugging on the default profile.
- Close the NextTime Chrome window when you are done to close the port.

## Per-OS folders

`python os/build.py` builds four folders in `dist/`, each with a matching zip:

| Folder | Python | Size (zip) |
| --- | --- | --- |
| `NextTimeWin32/` | must be installed | < 0.1 MB |
| `NextTimeOsx/` | must be installed | < 0.1 MB |
| `NextTimeWin32-WithPython/` | bundled: python.org embeddable 3.13.16 + websockets 17.2 | ~12 MB |
| `NextTimeOsx-WithPython/` | bundled: python-build-standalone 3.13.16 for Apple Silicon and Intel, trimmed | ~21 MB |

The launchers prefer a bundled `python/` and fall back to a local venv. On macOS,
`NextTime.command` picks `python/arm64/` or `python/x86_64/` from `uname -m`. Downloads are
cached in `os/.cache/` and verified against SHA256 values pinned in `build.py`; a
mismatch stops the build.

On macOS the bundled interpreter is only ad-hoc signed, so Gatekeeper rejects it while
it carries the quarantine flag a downloaded zip leaves behind. `NextTime.command` clears
that flag on its own folder before starting Python, so the only prompt left is the usual
first-run "right-click → Open" for the `.command` itself.

Edit files here in `os/`, never in `dist/` — the build wipes and recreates those
folders. The Windows shortcut is created for the folder's location and left out of the
zips; the macOS zips keep the launcher and interpreter executable.

## Testing

```
cd ..            # project root
python -m http.server 8765 --bind 127.0.0.1
# second console:
NextTime.bat --url "http://127.0.0.1:8765/test/mock-page.html?noext=1&strict=1"
```

`noext=1` turns off the mock's built-in copy of the extension; `strict=1` makes the mock
reject `isTrusted: false` clicks. Every click should log `lesson advanced`, and the page
log should show no `IGNORED` lines.
