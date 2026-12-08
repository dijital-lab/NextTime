#!/usr/bin/env python3
"""
Builds the per-OS folders and zips in ../dist from the shared sources here:

  dist/NextTimeWin32/              needs Python on the machine
  dist/NextTimeOsx/                needs Python on the machine
  dist/NextTimeWin32-WithPython/   bundles Python 3.13 + websockets
  dist/NextTimeOsx-WithPython/     bundles Python 3.13 + websockets (Apple Silicon + Intel)

each with a matching .zip. Edit the files in os/, then run:  python os/build.py

Downloads are cached in os/.cache and checked against the SHA256 values pinned
below (taken from python.org, python-build-standalone's SHA256SUMS and PyPI);
a mismatch stops the build.
"""
import hashlib
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

SRC = Path(__file__).resolve().parent
DIST = SRC.parent / 'dist'
CACHE = SRC / '.cache'

WIN_PYTHON = (
  'https://www.python.org/ftp/python/3.13.16/python-3.13.16-embed-amd64.zip',
  '97dae5274cc54867065e8d5a3226e48c35017ed332a0fdb0e27d5b5821961297')
WIN_WEBSOCKETS = (
  'https://files.pythonhosted.org/packages/13/eb/960411c0c574535d629c16e96a2b4e5353dbe4109df8ecea859e1b5245ee/'
  'websockets-17.2-cp313-cp313-win_amd64.whl',
  '27c7a59b5352a8f741b422820adfe89dfe47c8f2d84fb32111e76111edaa0e83')
# Keyed by `uname -m`, which NextTime.command uses to pick the interpreter.
MAC_BUILDS = {
  'arm64': (
    ('https://github.com/astral-sh/python-build-standalone/releases/download/20261009/'
     'cpython-3.13.16%2B20261009-aarch64-apple-darwin-install_only_stripped.tar.gz',
     '11785155d0f70e634178219c20925d8f20be00a3da4684fc4f5019dd15602ef7'),
    ('https://files.pythonhosted.org/packages/ca/1e/621bb93f35ab7d337be98f1958294437527e2a1797089b5e734ddc5eec5f/'
     'websockets-17.2-cp313-cp313-macosx_11_0_arm64.whl',
     'cf8811d285acc91216368df7fb55cc8c9bf6fcd90eea42429c7186c7385a12b9'),
  ),
  'x86_64': (
    ('https://github.com/astral-sh/python-build-standalone/releases/download/20261009/'
     'cpython-3.13.16%2B20261009-x86_64-apple-darwin-install_only_stripped.tar.gz',
     'bd085c51e960f00ee33b630e2b13ac90fe90cdc3da25a0f0bc0719b1294920bf'),
    ('https://files.pythonhosted.org/packages/cd/95/cb8881851abe2662730e6c61cc521b4c96513fdf9103a44f169afce2eba8/'
     'websockets-17.2-cp313-cp313-macosx_10_13_x86_64.whl',
     '8a829db795e3f87053904493d184b185c8eb1f497c852f434168ec856aa6f997'),
  ),
}

# Parts of the macOS build nothing here uses: headers, Tcl/Tk, IDLE, pip, tests,
# and libpython (bin/python3.13 is statically linked; the dylib is for embedding).
MAC_DROP = [
  'include', 'share', 'lib/pkgconfig', 'lib/libpython3*.dylib', 'lib/itcl*', 'lib/tcl*', 'lib/tk*', 'lib/thread*',
  'lib/libtcl*', 'lib/libtk*', 'bin/pip*', 'bin/idle*', 'bin/pydoc*', 'bin/*-config',
  'lib/python3.13/test', 'lib/python3.13/idlelib', 'lib/python3.13/tkinter',
  'lib/python3.13/turtledemo', 'lib/python3.13/ensurepip', 'lib/python3.13/lib2to3',
  'lib/python3.13/config-3.13-darwin', 'lib/python3.13/site-packages/pip*',
  'lib/python3.13/lib-dynload/_tkinter*',
]

COMMON = ['nexttime_cdp.py', 'requirements.txt', 'README.md', 'KURULUM.md']
WIN_FILES = COMMON + ['NextTime.bat', 'nexttime.ico']
MAC_FILES = COMMON + ['NextTime.command']
TARGETS = [
  # (folder, files, bundled python)
  ('NextTimeWin32', WIN_FILES, None),
  ('NextTimeOsx', MAC_FILES, None),
  ('NextTimeWin32-WithPython', WIN_FILES, 'win'),
  ('NextTimeOsx-WithPython', MAC_FILES, 'mac'),
]
EXECUTABLE = {'NextTime.command', 'nexttime_cdp.py'}


def fetch(url, sha256):
  CACHE.mkdir(exist_ok=True)
  path = CACHE / urllib.parse.unquote(url.rsplit('/', 1)[1])
  if not path.exists():
    print(f'  downloading {path.name}')
    part = path.with_name(path.name + '.part')
    with urllib.request.urlopen(url, timeout=60) as r, open(part, 'wb') as out:
      shutil.copyfileobj(r, out)
    part.replace(path)
  digest = hashlib.sha256(path.read_bytes()).hexdigest()
  if digest != sha256:
    path.unlink()
    sys.exit(f'SHA256 mismatch for {path.name}: got {digest}, pinned {sha256}')
  return path


def remove(path):
  if path.is_dir():
    shutil.rmtree(path)
  elif path.exists():
    path.unlink()


def bundle_win(folder):
  py = folder / 'python'
  with zipfile.ZipFile(fetch(*WIN_PYTHON)) as z:
    z.extractall(py)
  with zipfile.ZipFile(fetch(*WIN_WEBSOCKETS)) as z:
    z.extractall(py / 'packages')
  # The embeddable build ignores site-packages; its ._pth file is the whole
  # import path, so the wheel's folder is added there.
  pth = next(py.glob('python3*._pth'))
  pth.write_text(pth.read_text().rstrip('\n') + '\npackages\n')


def bundle_mac(folder):
  for arch, (python, wheel) in MAC_BUILDS.items():
    staging = folder / '_staging'
    with tarfile.open(fetch(*python)) as t:
      # Symlinks cannot be recreated portably from Windows; the launcher calls
      # bin/python3.13 directly, so none of them are needed.
      members = [m for m in t.getmembers() if m.isfile() or m.isdir()]
      t.extractall(staging, members=members, filter='data')
    py = folder / 'python' / arch
    py.parent.mkdir(exist_ok=True)
    (staging / 'python').rename(py)
    staging.rmdir()
    for pattern in MAC_DROP:
      for p in py.glob(pattern):
        remove(p)
    with zipfile.ZipFile(fetch(*wheel)) as z:
      z.extractall(py / 'lib/python3.13/site-packages')
    for cache in list(py.rglob('__pycache__')):
      remove(cache)


def make_shortcut(folder):
  # A .lnk holds absolute paths, so it is created for this folder's location.
  ps = (
    "$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{d}\\NextTime.lnk');"
    "$s.TargetPath = '{d}\\NextTime.bat'; $s.WorkingDirectory = '{d}';"
    "$s.IconLocation = '{d}\\nexttime.ico,0';"
    "$s.Description = 'NextTime - auto Next for course timers'; $s.Save()"
  ).format(d=str(folder))
  subprocess.run(['powershell', '-NoProfile', '-Command', ps], check=True)


def zip_folder(folder):
  out = folder.with_suffix('.zip')
  with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
    for f in sorted(folder.rglob('*')):
      if f.is_dir() or f.suffix == '.lnk':
        continue  # a .lnk holds absolute paths - useless once unzipped elsewhere
      rel = f.relative_to(folder).as_posix()
      info = zipfile.ZipInfo(f'{folder.name}/{rel}', time.localtime(f.stat().st_mtime)[:6])
      info.compress_type = zipfile.ZIP_DEFLATED
      # Unix mode bits, so macOS keeps the launcher and interpreter executable.
      # They are ignored unless the entry claims to come from a Unix system.
      executable = f.name in EXECUTABLE or (rel.startswith('python/') and '/bin/' in rel)
      info.create_system = 3
      info.external_attr = (0o100755 if executable else 0o100644) << 16
      z.writestr(info, f.read_bytes())
  return out


def size_mb(path):
  if path.is_file():
    return path.stat().st_size / 1e6
  return sum(f.stat().st_size for f in path.rglob('*') if f.is_file()) / 1e6


def main():
  for name, files, python in TARGETS:
    folder = DIST / name
    remove(folder)
    folder.mkdir(parents=True)
    for f in files:
      shutil.copy2(SRC / f, folder / f)
    if python == 'win':
      bundle_win(folder)
    elif python == 'mac':
      bundle_mac(folder)
    if name.startswith('NextTimeWin32') and sys.platform == 'win32':
      make_shortcut(folder)
    archive = zip_folder(folder)
    print(f'{name:26} {size_mb(folder):6.1f} MB   {archive.name} {size_mb(archive):5.1f} MB')


if __name__ == '__main__':
  main()
