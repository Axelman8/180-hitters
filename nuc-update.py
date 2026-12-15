#!/usr/bin/env python3
"""Install a verified 180 Hitters NUC bundle from the latest GitHub release."""
from pathlib import Path
from urllib.request import Request, urlopen
import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from urllib.error import HTTPError, URLError

REPOSITORY = 'https://api.github.com/repos/axelman8/180-hitters/releases/latest'
ROOT = Path(__file__).resolve().parent
STATUS = ROOT / 'update-status.json'
VERSION = ROOT / '.version'


def fetch(url):
    request = Request(url, headers={'Accept': 'application/vnd.github+json',
                                    'X-GitHub-Api-Version': '2022-11-28',
                                    'User-Agent': '180-Hitters-NUC'})
    with urlopen(request, timeout=30) as response:
        data = response.read(2 * 1024 * 1024 + 1)
        if len(data) > 2 * 1024 * 1024: raise ValueError('Update-informatie is te groot')
        return data


def download(url, target):
    request = Request(url, headers={'User-Agent': '180-Hitters-NUC'})
    with urlopen(request, timeout=30) as response, target.open('wb') as output:
        total = 0
        while True:
            chunk = response.read(65536)
            if not chunk: break
            total += len(chunk)
            if total > 200 * 1024 * 1024: raise ValueError('Update-download is te groot')
            if shutil.disk_usage(target.parent).free < 50 * 1024 * 1024 + len(chunk):
                raise OSError('Te weinig vrije opslag voor de update; huidige installatie blijft behouden')
            output.write(chunk)


def digest(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(65536), b''): value.update(chunk)
    return value.hexdigest()


def cleanup_stale_updates():
    # Only this updater's abandoned temporary directories, owned by this user.
    base = Path(tempfile.gettempdir()).resolve()
    for directory in base.iterdir():
        if not directory.name.startswith(('180-hitters-download-', '180-hitters-update-')) or directory.is_symlink() or not directory.is_dir(): continue
        info = directory.stat()
        if info.st_uid != os.getuid() or time.time()-info.st_mtime < 7*24*3600: continue
        if directory.resolve().parent != base: continue
        shutil.rmtree(directory)


def write_status(**values):
    data = {'time': int(time.time()), **values}
    temporary = STATUS.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    temporary.replace(STATUS)


def ensure_kiosk_browser():
    """Ask the desktop user manager to reopen the app after an update/crash."""
    launcher = ROOT / 'start-kiosk.sh'
    helper = ROOT / 'kiosk-control.py'
    if ROOT != Path.home() / '.local/share/oche-darts' or not helper.is_file():
        return
    if not launcher.is_file():
        subprocess.run([sys.executable, str(helper), 'install'], check=False, timeout=8)
    if not launcher.is_file(): return
    subprocess.run(['systemd-run', '--user', '--quiet', '--collect', '--on-active=2s',
                    '/bin/bash', str(launcher)], check=False, timeout=8)


def ensure_system_helper():
    """Install the allowlisted broker used by packaged NUC installations."""
    if ROOT != Path('/usr/lib/dartsapp') or not hasattr(os, 'geteuid') or os.geteuid() != 0:
        return False
    source = ROOT / 'dist' / 'system-control.py'
    if not source.is_file(): source = ROOT / 'system-control.py'
    if not source.is_file(): return False
    target = Path('/usr/local/sbin/darts-system')
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix('.next')
    durable_copy(source, temporary)
    temporary.chmod(0o755)
    temporary.replace(target)
    camera_source = ROOT / 'dist' / 'camera-setup.py'
    if camera_source.is_file():
        temporary_camera = ROOT / 'camera-setup.py.next'
        durable_copy(camera_source, temporary_camera)
        temporary_camera.replace(ROOT / 'camera-setup.py')
    sudoers = Path('/etc/sudoers.d/dartsapp-system')
    sudoers.parent.mkdir(parents=True, exist_ok=True)
    next_sudoers = sudoers.with_suffix('.next')
    next_sudoers.write_text('dartsapp ALL=(root) NOPASSWD: /usr/local/sbin/darts-system\n', encoding='utf-8')
    next_sudoers.chmod(0o440)
    next_sudoers.replace(sudoers)
    dropin = Path('/etc/systemd/system/dartsapp.service.d/desktop-control.conf')
    content = '[Service]\nNoNewPrivileges=false\n'
    changed = not dropin.is_file() or dropin.read_text(encoding='utf-8', errors='replace') != content
    if changed:
        dropin.parent.mkdir(parents=True, exist_ok=True)
        next_dropin = dropin.with_suffix('.next')
        next_dropin.write_text(content, encoding='utf-8')
        next_dropin.chmod(0o644)
        next_dropin.replace(dropin)
        subprocess.run(['systemctl', 'daemon-reload'], check=False, timeout=8)
    return changed


def ensure_camera_launcher():
    """Keep a clickable calibration launcher on the signed-in user's desktop."""
    script = ROOT / 'camera-calibrate-gui.py'
    if not script.is_file():
        script = ROOT / 'dist/camera-calibrate-gui.py'
    if ROOT != Path.home() / '.local/share/oche-darts' or not script.is_file():
        return
    applications = Path.home() / '.local/share/applications'
    applications.mkdir(parents=True, exist_ok=True)
    content = f'''[Desktop Entry]
Type=Application
Name=Camera's 50 Hz + kalibreren
Comment=USB-camera's detecteren en AutoDarts opnieuw kalibreren
Exec=/usr/bin/python3 "{script}"
Icon={ROOT / 'dist/avatar.jpg'}
Terminal=false
Categories=Settings;Utility;
'''
    launcher = applications / '180-hitters-camera-calibrate.desktop'
    launcher.write_text(content, encoding='utf-8')
    launcher.chmod(0o755)
    result = subprocess.run(['xdg-user-dir', 'DESKTOP'], capture_output=True, text=True,
                            check=False, timeout=5)
    desktop = Path(result.stdout.strip()) if result.returncode == 0 and result.stdout.strip() else None
    if not desktop or not desktop.is_absolute() or desktop == Path.home():
        return
    desktop.mkdir(parents=True, exist_ok=True)
    target = desktop / "Camera's 50 Hz + kalibreren.desktop"
    target.write_text(content, encoding='utf-8')
    target.chmod(0o755)
    subprocess.run(['gio', 'set', str(target), 'metadata::trusted', 'true'],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   check=False, timeout=5)


def version_parts(value):
    result = []
    for part in value.lstrip('vV').split('.'):
        digits = ''.join(c for c in part if c.isdigit())
        result.append(int(digits or 0))
    return tuple(result)


def healthy_dist(directory):
    required = ('index.html', 'app.js', 'engine.js', 'style.css')
    return all((directory / name).is_file() and (directory / name).stat().st_size > 0
               for name in required) and all(p.stat().st_size > 0 for p in directory.rglob('*') if p.is_file())


def healthy_installation():
    return healthy_dist(ROOT / 'dist') and all((ROOT / name).is_file() for name in (
        'server.py', 'online-relay.py', 'autodarts_bridge.py', 'camera_research.py',
        'bluetooth-bridge.py', 'nuc-update.py', 'kiosk-control.py', 'camera-calibrate-gui.py', 'autodarts-update.py'))


def durable_copy(source, target):
    # Verify staged data and flush it before making a new installation visible.
    source, target = Path(source), Path(target)
    with source.open('rb') as incoming, target.open('wb') as outgoing:
        shutil.copyfileobj(incoming, outgoing)
        outgoing.flush()
        os.fsync(outgoing.fileno())
    if digest(source) != digest(target):
        raise ValueError('Gekopieerd updatebestand wijkt af: ' + source.name)


def install(bundle, version):
    with tempfile.TemporaryDirectory(prefix='180-hitters-update-') as directory:
        extracted = Path(directory) / 'payload'
        extracted.mkdir()
        with tarfile.open(bundle, 'r:gz') as archive:
            size = sum(member.size for member in archive.getmembers())
            if size > 512 * 1024 * 1024: raise ValueError('Uitgepakte update is te groot')
            if any(shutil.disk_usage(place).free < size + 50 * 1024 * 1024 for place in (ROOT, extracted)):
                raise OSError('Te weinig vrije opslag voor de update; huidige installatie blijft behouden')
            for member in archive.getmembers():
                target = (extracted / member.name).resolve()
                if extracted.resolve() not in target.parents and target != extracted.resolve():
                    raise ValueError('Onveilig pad in update')
                if not (member.isfile() or member.isdir()):
                    raise ValueError('Update bevat een niet-ondersteund bestandstype')
            # Older Ubuntu Python builds do not yet expose tarfile.data_filter.
            # Paths and regular-file types are validated above in both cases.
            options = {'filter': 'data'} if hasattr(tarfile, 'data_filter') else {}
            archive.extractall(extracted, **options)
        required = ['dist', 'server.py', 'online-relay.py', 'bluetooth-bridge.py', 'nuc-update.py', 'kiosk-control.py', 'camera-calibrate-gui.py', 'autodarts-update.py']
        if any(not (extracted / item).exists() for item in required):
            raise ValueError('NUC-update is niet compleet')
        if not healthy_dist(extracted / 'dist'):
            raise ValueError('NUC-update bevat lege of ontbrekende appbestanden')
        next_dist = ROOT / 'dist.next'
        old_dist = ROOT / 'dist.previous'
        shutil.rmtree(next_dist, ignore_errors=True)
        shutil.copytree(extracted / 'dist', next_dist, copy_function=durable_copy)
        # Venue-owned data and licensed/local winner artwork are not distributed
        # through GitHub and must survive an atomic application update.
        preserved = ['club-wifi.json']
        preserved.extend(path.name for path in (ROOT / 'dist').glob('winner-stage*.jpg'))
        preserved.extend(path.name for path in (ROOT / 'dist').glob('winner-stage*.jpeg'))
        preserved.append('winner-trophy.jpg')
        for name in dict.fromkeys(preserved):
            local = ROOT / 'dist' / name
            if local.is_file() and local.stat().st_size > 0:
                durable_copy(local, next_dist / name)
        if not healthy_dist(next_dist):
            raise ValueError('Nieuwe appbestanden zijn niet compleet; huidige versie blijft behouden')
        os.sync()
        shutil.rmtree(old_dist, ignore_errors=True)
        if (ROOT / 'dist').exists(): (ROOT / 'dist').replace(old_dist)
        next_dist.replace(ROOT / 'dist')
        for name in ('autodarts_bridge.py', 'camera_research.py', 'server.py', 'online-relay.py', 'bluetooth-bridge.py', 'nuc-update.py', 'kiosk-control.py', 'camera-calibrate-gui.py', 'camera-setup.py', 'autodarts-update.py'):
            if name in ('autodarts_bridge.py', 'camera_research.py', 'camera-setup.py', 'autodarts-update.py') and not (extracted / name).exists(): continue
            temporary = ROOT / (name + '.next')
            durable_copy(extracted / name, temporary)
            temporary.replace(ROOT / name)
        VERSION.write_text(version + '\n', encoding='utf-8')
        os.sync()
        # Keep the previous installation available for recovery after a restart.


def restart_app(version):
    """Only declare success after the new server is actually answering."""
    system = ROOT == Path('/usr/lib/dartsapp') and Path('/run/systemd/system').is_dir()
    prefix = ['systemctl'] if system else ['systemctl', '--user']
    service = 'dartsapp.service' if system else 'oche-darts.service'
    bridge = 'dartsapp-bluetooth.service' if system else 'oche-darts-bluetooth.service'
    write_status(state='restarting', version=version, message=f'Versie {version} is geinstalleerd; de app herstart…')
    subprocess.run([*prefix, 'restart', service], check=True, timeout=35)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            info = json.loads(fetch('http://127.0.0.1:8765/api/desktop-installation'))
            if info.get('runningVersion') == version:
                break
        except (OSError, ValueError):
            pass
        time.sleep(.5)
    else:
        raise RuntimeError('Nieuwe versie is geinstalleerd, maar de app start niet. Gebruik het herstelpakket.')
    # A missing/busy Bluetooth adapter must never hold up the scoreboard update.
    try:
        subprocess.run([*prefix, 'restart', '--no-block', bridge], check=False, timeout=8)
    except (OSError, subprocess.SubprocessError) as error:
        print('Bluetooth restart pending: ' + str(error), flush=True)
    try: ensure_kiosk_browser()
    except (OSError, subprocess.SubprocessError) as error:
        print('Kiosk refresh pending: ' + str(error), flush=True)


def update_error(error):
    if isinstance(error, HTTPError):
        if error.code in (403, 429):
            return 'GitHub beperkt tijdelijk updateverzoeken. Probeer later opnieuw.'
        return f'Download bij GitHub mislukt (HTTP {error.code}). Probeer opnieuw.'
    if isinstance(error, (URLError, TimeoutError)):
        return 'GitHub is niet bereikbaar. Verbind de NUC met internet; Bluetooth deelt het internet van de telefoon niet.'
    return str(error)


def main():
    try:
        (Path('/var/lib/dartsapp') / 'update.request').unlink(missing_ok=True)
    except OSError:
        pass
    lock_path = ROOT / '.update.lock'
    with lock_path.open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            try: cleanup_stale_updates()
            except OSError: pass
            write_status(state='checking', message='GitHub op updates controleren…')
            release = json.loads(fetch(REPOSITORY))
            latest = release['tag_name'].lstrip('vV')
            current = VERSION.read_text(encoding='utf-8').strip() if VERSION.exists() else '0.0.0'
            if version_parts(latest) <= version_parts(current) and healthy_installation():
                write_status(state='current', version=current, message=f'NUC is actueel ({current}).')
                service_changed = ensure_system_helper()
                ensure_camera_launcher()
                if service_changed:
                    subprocess.run(['systemctl', 'restart', 'dartsapp.service'], check=False, timeout=12)
                ensure_kiosk_browser()
                return
            assets = {asset['name']: asset['browser_download_url'] for asset in release['assets']}
            write_status(state='downloading', version=latest, message=f'Versie {latest} downloaden…')
            with tempfile.TemporaryDirectory(prefix='180-hitters-download-') as directory:
                bundle = Path(directory) / '180-hitters-nuc.tar.gz'
                download(assets['180-hitters-nuc.tar.gz'], bundle)
                expected = fetch(assets['180-hitters-nuc.tar.gz.sha256']).decode().split()[0].lower()
                actual = digest(bundle)
                if actual != expected: raise ValueError('Controlesom van NUC-update klopt niet')
                write_status(state='installing', version=latest, message=f'NUC-versie {latest} installeren…')
                install(bundle, latest)
            ensure_system_helper()
            ensure_camera_launcher()
            restart_app(latest)
            write_status(state='updated', version=latest, message=f'NUC is bijgewerkt naar {latest}.')
        except Exception as error:
            write_status(state='error', message=f'NUC-update mislukt: {update_error(error)}')
            raise


if __name__ == '__main__':
    main()
