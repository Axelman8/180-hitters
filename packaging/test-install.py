"""Release-runner smoke tests: install, serve, persist, upgrade, uninstall."""
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

URL = 'http://127.0.0.1:8765'


def request(path, body=None):
    req = urllib.request.Request(URL + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=3) as response:
        return response.read()


def wait():
    for _ in range(60):
        try:
            state = json.loads(request('/api/state'))
            assert 'revision' in state and 'match' in state
            assert b'Hitters Challenge' in request('/')
            return
        except Exception:
            time.sleep(.5)
    raise RuntimeError('Installed application did not become ready')


def write_and_check():
    installed = json.loads(request('/api/desktop-installation'))
    assert installed['platform'] == sys.argv[1], installed
    assert installed['version'] == os.environ['GITHUB_REF_NAME'].lstrip('v'), installed
    assert b'Update controleren' in request('/desktop-update.js')
    request('/api/players', {'action': 'add', 'name': 'Installer Test'})
    assert b'Installer Test' in request('/api/players')


if sys.argv[1] == 'windows':
    target = Path(os.environ['LOCALAPPDATA']) / 'Programs/DartsApp'
    data = Path(os.environ['LOCALAPPDATA']) / '180 Hitters/match-players.json'
    setup = str(Path('installer-output/DartsApp-Setup-Windows-x64.exe').resolve())
    args = [setup, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/SP-']
    subprocess.run(args, check=True)
    assert (target / 'DartsApp.exe').is_file()
    def start():
        return subprocess.Popen([str(target / 'DartsApp.exe'), '--server'],
                                creationflags=subprocess.CREATE_NO_WINDOW)
    process = start()
    try:
        wait()
        write_and_check()
    finally:
        process.terminate()
        process.wait(timeout=15)
    subprocess.run(args, check=True)
    process = start()
    try:
        wait()
        assert b'Installer Test' in request('/api/players')
    finally:
        process.terminate()
        process.wait(timeout=15)
    subprocess.run([str(target / 'unins000.exe'), '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'], check=True)
    assert data.is_file() and 'Installer Test' in data.read_text()
    assert not (target / 'DartsApp.exe').exists()
else:
    # Reproduce the 1.8.22 per-user layout on the disposable Linux CI runner.
    # Its live server occupies 8765 until the installer retires it.
    legacy = None
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        source = Path.home() / '.local/share/oche-darts'
        assert not source.exists(), 'CI legacy fixture must not replace existing user data'
        source.mkdir(parents=True)
        for name in ('server.py', 'autodarts_bridge.py', 'camera_research.py'):
            shutil.copy2(name, source / name)
        (source / 'dist').mkdir()
        (source / 'dist/index.html').write_text('Legacy 1.8.22')
        (source / '.version').write_text('1.8.22')
        (source / '.desktop-platform').write_text('linux')
        (source / 'match-players.json').write_text('["Legacy Installer Player"]')
        units = Path.home() / '.config/systemd/user';units.mkdir(parents=True, exist_ok=True)
        for name in ('oche-darts.service','oche-darts-update.service','oche-darts-update.timer','oche-darts-bluetooth.service'):
            (units / name).write_text('[Unit]\nDescription=Legacy installer fixture\n')
        legacy = subprocess.Popen([sys.executable,str(source / 'server.py'),'--host','127.0.0.1'], stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for attempt in range(50):
            try:
                assert json.loads(request('/api/desktop-installation'))['version']=='1.8.22';break
            except OSError:time.sleep(.1)
        else:raise AssertionError('Legacy NUC fixture did not start')
    subprocess.run(['sudo', 'apt-get', 'update', '-qq'], check=True)
    subprocess.run(['sudo', 'apt-get', 'install', '--no-install-recommends', '-y', './180-Hitters-Linux-Installer.deb'], check=True)
    assert Path('/usr/bin/180-hitters-installer').is_file()
    if legacy: assert json.loads(request('/api/desktop-installation'))['version'] == '1.8.22'
    package = './DartsApp-Ubuntu-Debian-amd64.deb'
    subprocess.run(['sudo', 'apt-get', 'install', '--no-install-recommends', '-y', package], check=True)
    key = Path('/usr/share/keyrings/180-hitters-archive-keyring.gpg')
    source = Path('/etc/apt/sources.list.d/180-hitters.sources')
    assert key.is_file() and key.stat().st_mode & 0o444 == 0o444
    assert key.read_bytes() == Path('packaging/linux-signing/180-hitters-archive-keyring.gpg').read_bytes()
    assert 'Signed-By: ' + str(key) in source.read_text()
    assert 'trusted=yes' not in source.read_text() and 'allow-insecure' not in source.read_text()
    if legacy:
        legacy.wait(timeout=10)
        assert Path('/var/lib/dartsapp/legacy-backups').is_dir()
    assert Path('/usr/local/sbin/darts-system').is_file()
    assert Path('/usr/lib/dartsapp/kiosk-control.py').is_file()
    sudoers = subprocess.run(['sudo', 'cat', '/etc/sudoers.d/dartsapp-system'],
                             capture_output=True, text=True, check=True).stdout
    assert sudoers.startswith('dartsapp ALL=')
    wait()
    write_and_check()
    if legacy: assert b'Legacy Installer Player' in request('/api/players')
    subprocess.run(['sudo', 'dpkg', '-i', package], check=True)
    wait()
    assert b'Installer Test' in request('/api/players')
    subprocess.run(['sudo', 'apt-get', 'install', '--no-install-recommends', '-y', './180-Hitters-NUC-Cameras-Ubuntu-amd64.deb'], check=True)
    # dpkg explicitly replaces an equal-version base package with camera edition.
    subprocess.run(['sudo', 'dpkg', '-i', './180-Hitters-NUC-Cameras-Ubuntu-amd64.deb'], check=True)
    wait()
    assert Path('/etc/dartsapp/camera-enabled').exists()
    assert Path('/usr/share/applications/dartsapp-camera.desktop').exists()
    assert Path('/etc/xdg/autostart/dartsapp-camera.desktop').exists()
    subprocess.run(['sudo', 'dpkg', '-i', package], check=True)
    wait()
    assert Path('/etc/dartsapp/camera-enabled').exists(), 'Camera autostart lost after normal update'
    assert b'Installer Test' in request('/api/players')
    subprocess.run(['sudo', 'apt-get', 'remove', '-y', 'dartsapp'], check=True)
    assert not source.exists() and not key.exists(), 'Uninstall must not leave an unusable package source'
    assert Path('/usr/bin/180-hitters-installer').is_file(), 'Recovery must remain available after removing the app'
    subprocess.run(['sudo', 'test', '-f', '/var/lib/dartsapp/match-players.json'], check=True)
    assert subprocess.run(['systemctl', 'is-active', '--quiet', 'dartsapp']).returncode != 0
print('Installer, server, upgrade, retained data and uninstall verified.')
