#!/usr/bin/env python3
"""Install the dedicated NUC setup as the customer's desktop user."""
from pathlib import Path
from urllib.request import Request, urlopen
import argparse
import json
import os
import platform
import pwd
import re
import shutil
import subprocess
import sys
import tempfile
import time

BASE = 'https://axelman8.github.io/180-hitters/apt/'
FINGERPRINT = '8DB37E731BD263FAB214B31B6391D9835B3A1B4A'
RELEASE = 'https://releases.autodarts.com/headless/downloads/latest.stable.json'
OFFICIAL = 'https://autodarts.sh/sh/install.sh'


def get(url, maximum=2_000_000):
    with urlopen(Request(url, headers={'User-Agent': '180-Hitters-NUC-setup'}), timeout=30) as reply:
        value = reply.read(maximum + 1)
    if len(value) > maximum:
        raise RuntimeError('Het downloadbestand is onverwacht groot.')
    return value


def local(path, port=3180):
    try:
        with urlopen(f'http://127.0.0.1:{port}{path}', timeout=3) as reply:
            value = json.load(reply)
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def version(text):
    found = re.search(r'(?<![\d.])(\d+\.\d+\.\d+)(?![\d.])', text)
    return found[1] if found else ''


def linked(state, config):
    # apiKey can legitimately be empty with OAuth. Never read or print tokens,
    # infer sign-in from an empty apiKey, or replace the customer's credentials.
    auth = config.get('auth') or {}
    return state.get('connected') is True and bool(auth.get('boardId'))


def owns_port(pid, proc=Path('/proc')):
    sockets = set()
    try:
        for name in ('tcp', 'tcp6'):
            for line in (proc / 'net' / name).read_text().splitlines()[1:]:
                fields = line.split()
                if fields[3] == '0A' and int(fields[1].rsplit(':', 1)[1], 16) == 3180:
                    sockets.add(fields[9])
        for fd in (proc / str(pid) / 'fd').iterdir():
            try:
                target = os.readlink(fd)
                if target.startswith('socket:[') and target[8:-1] in sockets:
                    return True
            except OSError:
                pass
    except (OSError, ValueError, IndexError):
        pass
    return False


def command(args, *, check=True, capture=False, timeout=600):
    result = subprocess.run(args, check=False, text=True, capture_output=capture,
                            timeout=timeout, env={**os.environ, 'LC_ALL': 'C',
                                                 'DEBIAN_FRONTEND': 'noninteractive'})
    if check and result.returncode:
        detail = (result.stdout or '') + (result.stderr or '') if capture else ''
        raise RuntimeError('Opdracht mislukt: ' + args[0] + ('\n' + detail[-2500:] if detail else ''))
    return result


def installed_app():
    result = command(['dpkg-query', '-W', '-f=${Version}', 'dartsapp'], capture=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else ''


def check_idle():
    state, camera = local('/api/state', 8765), local('/api/autoscoring', 8765)
    if state.get('draft') or state.get('cameraDraft') or camera.get('pending'):
        raise RuntimeError('Rond eerst de lopende worp af en haal de darts uit het bord. Start deze opdracht daarna opnieuw.')
    if (camera.get('calibration') or {}).get('stage') in ('starting', 'calibrating', 'testing'):
        raise RuntimeError('Rond eerst de camerakalibratie af. Start deze opdracht daarna opnieuw.')


class Setup:
    def __init__(self, home=None):
        self.home = Path.home() if home is None else Path(home)
        self.account = pwd.getpwuid(os.getuid())
        self.cli = self.home / '.local/bin/autodarts'
        self.work = self.home / '.local/state/180-hitters/setup'
        self.backup = None

    def snapshot(self):
        if self.backup is not None:
            return self.backup
        self.work.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.work.chmod(0o700)
        self.backup = Path(tempfile.mkdtemp(prefix='backup-', dir=self.work))
        for folder in ('.config/autodarts', '.config/autodarts-desktop', '.config/Autodarts Desktop'):
            source = self.home / folder
            if source.is_symlink():
                raise RuntimeError('Controleer eerst de gekoppelde AutoDarts-configuratiemap.')
            if source.is_dir():
                shutil.copytree(source, self.backup / folder)
        for name in ('autodarts.service',):
            source = self.home / '.config/systemd/user' / name
            if source.is_file():
                shutil.copy2(source, self.backup / name)
        print('Bestaande AutoDarts-instellingen bewaard in:', self.backup, flush=True)
        return self.backup

    def versions(self):
        doc = json.loads(get(RELEASE))
        entry = doc.get('platforms', {}).get('linux-amd64', {})
        latest = entry.get('version', '')
        name = f'autodarts_{latest}_linux-amd64.tar.gz'
        if doc.get('track') != 'stable' or not re.fullmatch(r'\d+\.\d+\.\d+', latest) or not any(
                f.get('name') == name and f.get('url') == 'https://releases.autodarts.com/headless/downloads/' + name
                for f in entry.get('files', [])):
            raise RuntimeError('De officiële AutoDarts-versie-informatie is niet geldig.')
        current = ''
        if self.cli.is_file():
            result = command([str(self.cli), '--version'], check=False, capture=True, timeout=10)
            if result.returncode == 0:
                current = version(result.stdout)
        return current, latest

    def install_app(self):
        print('\n1/5  180 Hitters installeren of bijwerken via de ondertekende pakketbron.', flush=True)
        command(['sudo', '-v'])
        audit = command(['dpkg', '--audit'], capture=True, check=False)
        if audit.stdout.strip():
            print('Een onderbroken Linux-installatie afronden...', flush=True)
            if command(['sudo', 'dpkg', '--configure', '-a'], check=False).returncode:
                command(['sudo', 'apt-get', '-o', 'DPkg::Lock::Timeout=120', '-y', '-f', 'install'])
                command(['sudo', 'dpkg', '--configure', '-a'])
        command(['sudo', 'apt-get', '-o', 'DPkg::Lock::Timeout=120', 'update'])
        command(['sudo', 'apt-get', '-o', 'DPkg::Lock::Timeout=120', '-y', 'install',
                 'curl', 'ca-certificates', 'gnupg', 'python3', 'dbus-user-session', 'xdg-utils'])
        with tempfile.TemporaryDirectory(prefix='hitters-source-') as name:
            folder = Path(name);key = folder / 'archive.gpg';key.write_bytes(get(BASE + '180-hitters-archive-keyring.gpg'))
            result = command(['gpg', '--batch', '--with-colons', '--show-keys', str(key)], capture=True)
            fingerprints = [row.split(':')[9] for row in result.stdout.splitlines() if row.startswith('fpr:')]
            if not fingerprints or fingerprints[0] != FINGERPRINT:
                raise RuntimeError('De softwarebron heeft niet de verwachte uitgeverssleutel.')
            source = folder / '180-hitters.sources'
            source.write_text('Types: deb\nURIs: ' + BASE + '\nSuites: ./\nArchitectures: amd64\n'
                              'Signed-By: /usr/share/keyrings/180-hitters-archive-keyring.gpg\n', encoding='utf-8')
            for target in ('/usr/share/keyrings/180-hitters-archive-keyring.gpg', '/etc/apt/sources.list.d/180-hitters.sources'):
                if command(['sudo', 'test', '-L', target], check=False).returncode == 0:
                    raise RuntimeError('Onverwachte bestandskoppeling in de softwarebron. Controleer deze eerst: ' + target)
            command(['sudo', 'install', '-m', '0644', str(key), '/usr/share/keyrings/180-hitters-archive-keyring.gpg'])
            command(['sudo', 'install', '-m', '0644', str(source), '/etc/apt/sources.list.d/180-hitters.sources'])
        command(['sudo', 'apt-get', '-o', 'APT::Update::Error-Mode=any', 'update'])
        # APT verifies InRelease, the package index, and downloaded package bytes.
        command(['sudo', 'apt-get', '-o', 'DPkg::Lock::Timeout=120', '-y', 'install', 'dartsapp'])
        command(['sudo', 'systemctl', 'enable', '--now', 'dartsapp.service', 'dartsapp-update.path'])
        installed = installed_app()
        if not installed:
            raise RuntimeError('Linux bevestigt geen geïnstalleerde 180 Hitters-versie.')
        if (local('/api/desktop-installation', 8765).get('runningVersion')) != installed:
            command(['sudo', 'systemctl', 'restart', 'dartsapp.service'])
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            status = local('/api/desktop-installation', 8765)
            if (status.get('runningVersion') or status.get('version')) == installed:
                print('180 Hitters ' + installed + ' draait.', flush=True)
                return installed
            time.sleep(1)
        raise RuntimeError('180 Hitters is geïnstalleerd, maar de actieve versie wijkt af. Controleer dartsapp.service.')

    def user_bus(self):
        command(['sudo', 'loginctl', 'enable-linger', self.account.pw_name])
        runtime = Path('/run/user') / str(self.account.pw_uid)
        if not (runtime / 'bus').exists():
            command(['sudo', 'systemctl', 'start', f'user@{self.account.pw_uid}.service'])
        os.environ['XDG_RUNTIME_DIR'] = str(runtime)
        os.environ['DBUS_SESSION_BUS_ADDRESS'] = 'unix:path=' + str(runtime / 'bus')

    def install_detector(self):
        print('\n2/5  Officiële AutoDarts headless controleren.', flush=True)
        current, latest = self.versions()
        print('Geïnstalleerd:', current or 'niet aanwezig', '| stabiel beschikbaar:', latest, flush=True)
        canonical = self.home / '.local/share/autodarts/autodarts'
        legacy = self.cli.is_file() and self.cli.resolve() != canonical
        old_system = command(['systemctl', 'show', 'autodarts.service', '-p', 'LoadState', '--value'], capture=True).stdout.strip() == 'loaded'
        if not current or legacy or old_system or tuple(map(int, current.split('.'))) < tuple(map(int, latest.split('.'))):
            self.snapshot()
            # The official publisher handles its own v1 migration and keeps the
            # customer's account/calibration. Never run this script as root.
            with tempfile.TemporaryDirectory(prefix='hitters-autodarts-') as name:
                script = Path(name) / 'install.sh';script.write_bytes(get(OFFICIAL))
                if not script.read_bytes().startswith(b'#!/bin/bash'):
                    raise RuntimeError('De officiële AutoDarts-installer is geen geldig shellscript.')
                command(['bash', str(script), '--headless', '--version', latest], timeout=900)
            actual, _ = self.versions()
            if actual != latest or self.cli.resolve() != canonical:
                raise RuntimeError('AutoDarts gebruikt niet de verwachte headless-versie. De update is niet bevestigd.')
            current = actual
        self.user_bus()
        unit = self.home / '.config/systemd/user/autodarts.service'
        unit.parent.mkdir(parents=True, exist_ok=True)
        if not unit.exists():
            unit.write_text('[Unit]\nDescription=AutoDarts headless board for 180 Hitters\n'
                            'After=network-online.target\nWants=network-online.target\n\n[Service]\n'
                            'Type=simple\nExecStart=%h/.local/bin/autodarts run\nRestart=on-failure\n'
                            'RestartSec=5\n\n[Install]\nWantedBy=default.target\n', encoding='utf-8')
        else:
            content = unit.read_text(encoding='utf-8')
            if not re.search(r'^ExecStart=(?:"?' + re.escape(str(self.cli)) + r'"?|%h/\.local/bin/autodarts) run\s*$', content, re.M):
                raise RuntimeError('De bestaande AutoDarts-gebruikersservice start een ander programma. Instellingen zijn behouden; laat deze service controleren.')
        command(['systemctl', '--user', 'daemon-reload'])
        command(['systemctl', '--user', 'enable', '--now', 'autodarts.service'])
        deadline = time.monotonic() + 50
        while time.monotonic() < deadline:
            if type(local('/api/state').get('running')) is bool:
                # Verify which executable actually owns the running service.
                pid = command(['systemctl', '--user', 'show', 'autodarts.service', '-p', 'MainPID', '--value'], capture=True).stdout.strip()
                try:
                    if int(pid) > 0 and os.path.samefile(Path('/proc') / pid / 'exe', canonical) and owns_port(pid):
                        preference = self.home / '.config/180-hitters/prefer-headless'
                        preference.parent.mkdir(parents=True, exist_ok=True)
                        preference.write_text('AutoDarts headless is de actieve NUC-installatie.\n', encoding='utf-8')
                        print('AutoDarts headless ' + current + ' is actief als gebruikersservice.', flush=True)
                        return current
                except (ValueError, OSError):
                    pass
            time.sleep(1)
        raise RuntimeError('AutoDarts is niet actief op poort 3180. Sluit een eventueel tweede AutoDarts Desktop-programma en voer deze opdracht opnieuw uit.')

    def desktop(self):
        print('\n3/5  Automatische NUC-start, Bluetooth en camera-hulpmiddelen instellen.', flush=True)
        command(['sudo', 'systemctl', 'enable', 'dartsapp-bluetooth.service', '180-hitters-camera-50hz.service'])
        command(['sudo', 'systemctl', 'start', '--no-block', 'dartsapp-bluetooth.service'])
        # Video permissions are needed when the service starts before login.
        import grp
        video = grp.getgrnam('video')
        if self.account.pw_name not in video.gr_mem and self.account.pw_gid != video.gr_gid:
            command(['sudo', 'usermod', '-aG', 'video', self.account.pw_name])
            print('Cameragroep toegevoegd. Herstart de NUC na de eerste installatie.', flush=True)
        if local('/api/state').get('running') is False:
            command(['sudo', 'systemctl', 'start', '180-hitters-camera-50hz.service'])
        autostart = self.home / '.config/autostart';autostart.mkdir(parents=True, exist_ok=True)
        # Prevent the old play.autodarts kiosk from competing with 180 Hitters.
        for name in ('autodarts-browser.desktop', 'autodarts-desktop.desktop'):
            old = autostart / name
            if old.exists() and 'Hidden=true' not in old.read_text(encoding='utf-8'):
                self.snapshot();shutil.copy2(old, self.backup / old.name)
                old.write_text('[Desktop Entry]\nType=Application\nName=AutoDarts Browser\nHidden=true\n', encoding='utf-8')
        start = autostart / '180-hitters.desktop'
        if not start.exists():
            binary = self.home / '.local/bin/180-hitters-kiosk';binary.parent.mkdir(parents=True, exist_ok=True)
            state = Path('/var/lib/dartsapp') / ('kiosk-' + str(self.account.pw_uid))
            command(['sudo', 'install', '-d', '-o', str(self.account.pw_uid), '-g', str(self.account.pw_gid), '-m', '0755', str(state)])
            binary.write_text('#!/bin/sh\nexport DARTS_KIOSK_STATE=' + str(state) + '\nexec /usr/bin/python3 /usr/lib/dartsapp/kiosk-control.py launch\n', encoding='utf-8');binary.chmod(0o755)
            start.write_text('[Desktop Entry]\nType=Application\nName=180 Hitters\nExec="' + str(binary).replace('%', '%%') + '"\nIcon=dartsapp\nTerminal=false\nX-GNOME-Autostart-enabled=true\n', encoding='utf-8')
        if shutil.which('gsettings') and os.environ.get('DISPLAY'):
            for schema, key, value in [
                ('org.gnome.desktop.session', 'idle-delay', '0'),
                ('org.gnome.desktop.screensaver', 'lock-enabled', 'false'),
                ('org.gnome.settings-daemon.plugins.power', 'sleep-inactive-ac-type', 'nothing'),
                ('org.gnome.settings-daemon.plugins.power', 'idle-dim', 'false')]:
                command(['gsettings', 'set', schema, key, value], check=False)
        if Path('/etc/gdm3/custom.conf').is_file():
            # Dedicated appliance session, matching the owner's X11 kiosk.
            # Keep all other GDM options and save the original file once.
            code = '''import configparser,pwd,sys,shutil,tempfile,os
from pathlib import Path
user=sys.argv[1];assert pwd.getpwnam(user).pw_uid>=1000
p=Path('/etc/gdm3/custom.conf');assert not p.is_symlink()
c=configparser.ConfigParser();c.optionxform=str;c.read(p)
if not c.has_section('daemon'):c.add_section('daemon')
wanted={'AutomaticLoginEnable':'true','AutomaticLogin':user,'WaylandEnable':'false'}
if any(c.get('daemon',k,fallback='').lower()!=v.lower() for k,v in wanted.items()):
 backup=p.with_name('custom.conf.before-180-hitters')
 if not backup.exists():shutil.copy2(p,backup)
 for k,v in wanted.items():c.set('daemon',k,v)
 with tempfile.NamedTemporaryFile(mode='w',dir=p.parent,delete=False) as f:
  temporary=Path(f.name);c.write(f);f.flush();os.fsync(f.fileno())
 try:
  shutil.copystat(p,temporary);os.replace(temporary,p)
 finally:
  temporary.unlink(missing_ok=True)
 print('Automatisch aanmelden en X11 ingesteld. Herstart de NUC na de installatie.')
'''
            command(['sudo', 'python3', '-c', code, self.account.pw_name])
        # Existing location, artwork, networks, orientation and browser profiles
        # are deliberately not copied from the developer's NUC or overwritten.
        for source in ('dartsapp.desktop', 'dartsapp-camera-calibrate.desktop'):
            result = command(['xdg-user-dir', 'DESKTOP'], capture=True, check=False)
            desktop = Path(result.stdout.strip()) if result.stdout.strip() else None
            if desktop and desktop.is_absolute() and desktop != self.home:
                desktop.mkdir(exist_ok=True, parents=True);target = desktop / source
                if not target.exists():
                    shutil.copy2('/usr/share/applications/' + source, target);target.chmod(0o755)
                    command(['gio', 'set', str(target), 'metadata::trusted', 'true'], check=False)

    def pair(self, no_browser=False, timeout=600):
        print('\n4/5  AutoDarts-account en bordkoppeling controleren.', flush=True)
        if linked(local('/api/state'), local('/api/config')):
            print('Deze NUC is al gekoppeld. De bestaande account- en bordkoppeling blijven behouden.', flush=True)
            return True
        print('Open http://127.0.0.1:3180 op de NUC en kies Sign in.\n'
              'Vergelijk de getoonde code op https://auth.autodarts.com/link en kies Link device.\n'
              'Kies daarna je eigen bord en camera’s. Er worden geen accountgegevens van Axel gekopieerd.', flush=True)
        if not no_browser and (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
            subprocess.Popen(['xdg-open', 'http://127.0.0.1:3180'], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif not no_browser:
            # The publisher's own terminal screen supports the same sign-in,
            # code approval and board setup without inventing auth API calls.
            with open('/dev/tty', 'r+') as terminal:
                subprocess.run([str(self.cli)], stdin=terminal, stdout=terminal, stderr=terminal, check=False)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if linked(local('/api/state'), local('/api/config')):
                print('Account en bord zijn gekoppeld.', flush=True)
                return True
            time.sleep(3)
        print('Software geïnstalleerd. De persoonlijke AutoDarts-koppeling is nog niet afgerond.\n'
              'Rond deze af in AutoDarts; je kunt dezelfde installatieopdracht later opnieuw uitvoeren.', flush=True)
        return False

    def open_game(self):
        if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
            return
        windows = command(['wmctrl', '-l'], capture=True, check=False)
        if '180 hitters' in windows.stdout.lower():
            return
        launcher = self.home / '.local/bin/180-hitters-kiosk'
        args = [str(launcher)] if launcher.is_file() else ['xdg-open', 'http://127.0.0.1:8765']
        subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description='180 Hitters + officiële AutoDarts headless voor Ubuntu/Debian NUCs.')
    parser.add_argument('--check', action='store_true', help='alleen bestaande versies, service en koppeling controleren')
    parser.add_argument('--no-browser', action='store_true', help='de koppelpagina niet automatisch openen')
    parser.add_argument('--link-timeout', type=int, default=600, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if platform.system() != 'Linux' or platform.machine() not in ('x86_64', 'amd64'):
        raise RuntimeError('Deze gezamenlijke installer is voor een Intel/AMD 64-bit Ubuntu/Debian-NUC.')
    if os.geteuid() == 0:
        raise RuntimeError('Start de opdracht als de gewone desktopgebruiker, zonder sudo vóór bash. Linux vraagt zelf het beheerderswachtwoord.')
    if not shutil.which('apt-get') or sys.version_info < (3, 10):
        raise RuntimeError('Gebruik Ubuntu 22.04 of nieuwer, of Debian 12 of nieuwer, met Python 3.10+.')
    setup = Setup()
    if args.check:
        current, latest = setup.versions()
        print(json.dumps({'180HittersInstalled': installed_app(), '180HittersRunning': local('/api/desktop-installation', 8765).get('runningVersion'),
                          'autodartsInstalled': current, 'autodartsStable': latest,
                          'accountAndBoardConnected': linked(local('/api/state'), local('/api/config')),
                          'userServiceActive': command(['systemctl', '--user', 'is-active', 'autodarts.service'], check=False, capture=True).returncode == 0}, indent=2))
        return 0
    check_idle()
    app = setup.install_app()
    detector = setup.install_detector()
    setup.desktop()
    paired = setup.pair(args.no_browser, max(0, min(args.link_timeout, 1800)))
    if paired:
        setup.open_game()
    print('\n5/5  ' + ('Gereed: ' if paired else 'Software geïnstalleerd, accountkoppeling nog open: ')
          + '180 Hitters ' + app + ' + AutoDarts headless ' + detector + '.', flush=True)
    print('180 Hitters: http://127.0.0.1:8765\nAutoDarts bordbeheer: http://127.0.0.1:3180\n'
          'Controleer bij nieuwe camera’s de kalibratie en kies daarna Camera aan in 180 Hitters.\n'
          'Dezelfde terminalopdracht controleert bij een volgend gebruik opnieuw op updates.', flush=True)
    return 0 if paired else 2


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as error:
        print('\nInstallatie niet voltooid: ' + str(error), file=sys.stderr)
        raise SystemExit(1)
