# NextTime — State (2026-12-08)

## Done
- Extension v1.1.0: popup line shows per-site isTrusted verdict (unknown / none / likely),
  judged from lesson advance (URL, timer running again, Next gone/disabled).
- `os/nexttime_cdp.py`: OS-level driver over raw CDP (no Runtime domain), trusted clicks,
  separate Chrome profile, focus emulation, wheel scrolling, eased pointer path.
  Pacing: 3–6 s delay, 8–20 s lesson dwell, 15% chance of 10–30 s break, 3.5 s cooldown.
  Terminal panel: Space pause, T test click, Esc quit.
- `os/build.py` → `dist/NextTimeWin32`, `NextTimeOsx`, `-WithPython` variants + zips.
  Bundled Python 3.13.16 (python.org embeddable / python-build-standalone arm64+x86_64),
  SHA256-pinned, cache in `os/.cache`.
- Docs: `os/README.md` (EN), `os/KURULUM.md` (TR, end-user).

- v1.2.0 (2026-12-08): finish button. When Next is missing/disabled, a button-like element
  whose text is `finishText` / `--finish-text` (default "Dersi Tamamla") is clicked instead;
  also works when the last page has no timer. Real markup of that button was never seen -
  matching is by text, so ask for an inspect screenshot if it still misses.
- Repo: github.com/dijital-lab/NextTime (public). Zips are release assets, not committed.

- v1.3.0 (2026-12-08): second player type (the one actually in use now). Countdown is a badge
  `#ders-sayac` ("Kalan süre: mm:ss"), finish button `#ders-tamamla`, then `#ders-sonraki a[href]`
  becomes a link. No digits on screen + usable button = go. Quiz on finish: button stays
  disabled, driver waits ("No countdown, nothing to click"). Old stored default selectors in the
  extension are migrated (`nextTimeMigrate` in config.js).
- Lesson time is enforced server-side on that site; the client countdown is informational.

## Verified
- `test/mock-finish-page.html`: extension and OS driver (strict) run 3 lessons end to end; quiz stops the driver.
- Real page, `--dry-run`: new driver attaches and puts the pointer on the finish button. A real click was not sent by me.
- Mock with `?finish=2`: extension and OS driver (strict) both click Next, then the finish button.
- Strict mock (`test/mock-page.html?noext=1&strict=1`): all CDP clicks accepted (Windows).
- Mac (M5): Master ran it; quarantined-zip launch works for arm64 and x86_64 (Rosetta).

## Not verified / open
- Real course site with the OS driver: start with `--dry-run`.
- Behaviour with the window behind others / unfocused on the real site.
- Real Intel Mac (only Rosetta tested).
- Turkish macOS Terminal menu names in KURULUM.md.
- Mac copy at `~/Projects/NextTime/os/` is the old layout — replace with NextTimeOsx if needed.
