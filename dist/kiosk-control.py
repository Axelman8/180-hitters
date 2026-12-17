#!/usr/bin/env python3
"""Relaunch the dedicated browser in kiosk or mouse-friendly windowed mode."""
from pathlib import Path
import fcntl
import os
import shutil
import signal
import subprocess
import sys
import time


SCRIPT = Path(__file__).resolve()
DEFAULT_ROOT = SCRIPT.parent.parent if SCRIPT.parent.name == 'dist' else SCRIPT.parent
ROOT = Path(os.environ.get('DARTS_KIOSK_STATE', DEFAULT_ROOT))
MARKER = ROOT / '.windowed-mode'
LOCK = ROOT / '.kiosk-switch.lock'
LAUNCHER = ROOT / 'start-kiosk.sh'


def browser():
    for name in ('google-chrome', 'chromium', 'chromium-browser', 'firefox'):
        found = shutil.which(name)
        if found: return found
    raise RuntimeError('Geen geschikte browser gevonden.')


def profile(executable):
    if 'chromium' in executable and (executable.startswith('/snap/') or shutil.which('snap')):
        common = Path.home() / 'snap/chromium/common'
        existing = common / '180-hitters-profile'
        return existing if existing.is_dir() else common / 'oche-profile'
    return ROOT / 'browser-profile'


def disable_desktop_keyboard():
    """Keep the dedicated NUC screen free of the GNOME popup keyboard."""
    executable = shutil.which('gsettings')
    if not executable:
        return
    subprocess.run([executable, 'set', 'org.gnome.desktop.a11y.applications',
                    'screen-keyboard-enabled', 'false'], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)


def browser_processes():
    profile_markers = (str(ROOT / 'browser-profile'), 'oche-darts/browser-profile',
                       'snap/chromium/common/oche-profile',
                       'snap/chromium/common/180-hitters-profile')
    for process in Path('/proc').glob('[0-9]*'):
        try:
            command = (process / 'cmdline').read_bytes().decode().replace('\0', ' ')
            owner = getattr(os, 'getuid', lambda: None)()
            if owner is not None and process.stat().st_uid != owner:
                continue
        except (OSError, UnicodeError):
            continue
        if '--type=' in command or not any(marker in command for marker in profile_markers):
            continue
        if 'chrome' in command or 'chromium' in command or 'firefox' in command:
            yield int(process.name)


def install_launcher():
    helper = ROOT / 'kiosk-control.py'
    if not helper.is_file(): helper = SCRIPT
    content = ('#!/usr/bin/env bash\nexport DARTS_KIOSK_STATE=' + repr(str(ROOT)) +
               '\nexec /usr/bin/python3 ' + repr(str(helper)) + ' launch\n')
    temporary = LAUNCHER.with_suffix('.next')
    temporary.write_text(content, encoding='utf-8')
    temporary.chmod(0o755)
    temporary.replace(LAUNCHER)


def enforce_window_mode():
    """Apply EWMH fullscreen to the dedicated browser, not just its launch flag."""
    executable = shutil.which('wmctrl')
    if not executable:
        raise RuntimeError('Vensterbediening ontbreekt. Installeer de nieuwste NUC-installatie.')
    for _ in range(80):
        processes = set(browser_processes())
        result = subprocess.run([executable, '-lp'], capture_output=True, text=True, timeout=3, check=True)
        for line in result.stdout.splitlines():
            fields = line.split(None, 4)
            if len(fields) < 5 or not fields[2].isdigit() or int(fields[2]) not in processes or '180 Hitters' not in fields[4]:
                continue
            window = fields[0]
            kiosk = not MARKER.exists()
            subprocess.run([executable, '-i', '-r', window, '-b', 'add,fullscreen' if kiosk else 'remove,fullscreen'], check=True, timeout=3)
            if not kiosk:
                subprocess.run([executable, '-i', '-r', window, '-b', 'add,maximized_vert,maximized_horz'], check=True, timeout=3)
            subprocess.run([executable, '-i', '-a', window], check=True, timeout=3)
            return
        time.sleep(.25)
    raise RuntimeError('Het 180 Hitters-venster is niet geopend. Probeer de kioskbediening opnieuw.')


def launch():
    executable = browser()
    disable_desktop_keyboard()
    for _ in range(30):
        try:
            from urllib.request import urlopen
            urlopen('http://127.0.0.1:8765', timeout=1).close()
            break
        except OSError:
            time.sleep(1)
    if 'firefox' in executable:
        arguments = [executable, '--new-window' if MARKER.exists() else '--kiosk',
                     'http://127.0.0.1:8765']
    else:
        browser_profile = profile(executable)
        browser_profile.mkdir(parents=True, exist_ok=True)
        arguments = [executable, '--start-maximized' if MARKER.exists() else '--kiosk',
                     '--no-first-run', '--no-default-browser-check', '--disable-features=Translate',
                     '--disable-virtual-keyboard',
                     '--lang=nl', '--password-store=basic',
                     '--user-data-dir=' + str(browser_profile), 'http://127.0.0.1:8765']
    # Snap Chromium can ignore --kiosk/--start-maximized when restoring a
    # profile. Apply the requested desktop state once its own window is mapped.
    with (ROOT / 'kiosk-switch.log').open('ab') as log:
        subprocess.Popen([sys.executable, str(SCRIPT), 'enforce'], stdin=subprocess.DEVNULL,
                         stdout=log, stderr=log, start_new_session=True, env=os.environ.copy())
    os.execvpe(executable, arguments, os.environ.copy())


def switch(mode):
    with LOCK.open('w') as lock:
        # Een tweede muisklik wacht kort op de lopende herstart in plaats van
        # stil te mislukken terwijl Chrome nog afsluit.
        fcntl.flock(lock, fcntl.LOCK_EX)
        if mode == 'windowed': MARKER.write_text('Bediening met muis\n', encoding='utf-8')
        else: MARKER.unlink(missing_ok=True)
        install_launcher()
        time.sleep(1.2)
        processes = list(browser_processes())
        for pid in processes:
            try: os.kill(pid, signal.SIGTERM)
            except ProcessLookupError: pass
        deadline = time.monotonic() + 5
        while any(Path('/proc', str(pid)).exists() for pid in processes) and time.monotonic() < deadline:
            time.sleep(.15)
        helper = ROOT / 'kiosk-control.py'
        if not helper.is_file(): helper = SCRIPT
        with (ROOT / 'kiosk-switch.log').open('ab') as log:
            subprocess.Popen([sys.executable, str(helper), 'launch'], stdin=subprocess.DEVNULL,
                             stdout=log, stderr=log, start_new_session=True, env=os.environ.copy())


if __name__ == '__main__':
    if len(sys.argv) != 2 or sys.argv[1] not in ('kiosk', 'windowed', 'launch', 'install', 'enforce'):
        raise SystemExit('Gebruik kiosk, windowed, launch of install.')
    if sys.argv[1] == 'install': install_launcher()
    elif sys.argv[1] == 'launch': launch()
    elif sys.argv[1] == 'enforce': enforce_window_mode()
    else: switch(sys.argv[1])
