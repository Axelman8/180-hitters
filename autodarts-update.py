#!/usr/bin/env python3
"""Update the desktop user's AutoDarts from its official stable publisher.

Launched by the fixed NUC broker as the desktop user, never as root. No sudo
password, account credentials or caller-supplied commands/URLs are accepted.
"""
from pathlib import Path
from urllib.request import urlopen
import argparse
import errno
try:import fcntl
except ImportError:fcntl=None
import json
import os
import platform
import re
import shutil
import shlex
import socket
import subprocess
import tempfile
import time
import uuid

STATUS = Path('/var/lib/dartsapp/autodarts-update.json')
INSTALLER = 'https://autodarts.sh/sh/install.sh'
RELEASES = 'https://releases.autodarts.com'
BUSY = {'starting', 'checking', 'backup', 'installing', 'verifying', 'recovering'}


def version(value):
    match = re.search(r'(?<![\d.])(\d+\.\d+\.\d+)(?![\d.])', value)
    return match.group(1) if match else ''


def parts(value):
    return tuple(map(int, value.split('.')))


def latest_release(document, mode, architecture):
    entry = document.get('platforms', {}).get('linux-' + architecture, {})
    latest = entry.get('version', '')
    suffix = '.tar.gz' if mode == 'headless' else '.AppImage'
    product = 'autodarts' if mode == 'headless' else 'autodarts-desktop'
    expected = f'{product}_{latest}_linux-{architecture}{suffix}'
    if document.get('track') != 'stable' or not re.fullmatch(r'\d+\.\d+\.\d+', latest):
        raise ValueError('De officiële versie-informatie is niet geldig.')
    files = [item for item in entry.get('files', []) if item.get('name') == expected
             and item.get('url') == f'{RELEASES}/{mode}/downloads/{expected}'
             and type(item.get('size')) is int and item['size'] > 0]
    if len(files) != 1:
        raise ValueError('Geen officiële stabiele AutoDarts-download voor deze NUC.')
    return latest


def write_status(path, **values):
    data = json.dumps({'time': int(time.time()), **values}).encode()
    # Broker creates this regular, non-symlink file for the desktop user. Its
    # root-owned parent is deliberately not writable by the worker.
    fd = os.open(path, os.O_WRONLY | os.O_NOFOLLOW)
    try:
        os.pwrite(fd, data, 0); os.ftruncate(fd, len(data)); os.fsync(fd)
    finally:
        os.close(fd)


def download(url, target):
    subprocess.run(['curl', '--fail', '--silent', '--show-error', '--location',
                    '--proto', '=https', '--proto-redir', '=https', '--tlsv1.2',
                    '--connect-timeout', '15', '--max-time', '90', '--max-filesize', '2000000',
                    url, '--output', str(target)], check=True, timeout=100,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def user_service(action, check=True):
    return subprocess.run(['systemctl', '--user', action, 'autodarts.service'],
                          check=check, timeout=25, capture_output=True)


def wait_local_port(port=3180, timeout=75):
    # Older boards leave connections on this port in TIME_WAIT. The new
    # listener only tries once and can otherwise start with no usable API.
    deadline=time.monotonic()+timeout
    while True:
        with socket.socket() as probe:
            try:probe.bind(('0.0.0.0',port));return
            except OSError as error:
                if error.errno != errno.EADDRINUSE:raise
        if time.monotonic()>=deadline:
            raise ValueError('De lokale AutoDarts-poort is nog bezet. Sluit een tweede AutoDarts-instantie en probeer opnieuw.')
        time.sleep(1)


def desktop_version(image):
    # AppImage metadata can be extracted without opening a GUI or the cameras.
    if not image.is_file():return ''
    with tempfile.TemporaryDirectory(prefix='hitters-desktop-version-') as name:
        try:
            subprocess.run([str(image),'--appimage-extract','*.desktop'],cwd=name,
                           check=True,timeout=20,stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            entries=list((Path(name)/'squashfs-root').glob('*.desktop'))
            for entry in entries:
                for line in entry.read_text(encoding='utf-8').splitlines():
                    if line.startswith('X-AppImage-Version='):
                        value=line.partition('=')[2].strip()
                        if re.fullmatch(r'\d+\.\d+\.\d+',value):return value
        except (OSError,ValueError,subprocess.SubprocessError):pass
    return ''


def identify(home, installation='auto'):
    cli = home / '.local/bin/autodarts'
    image = home / '.local/bin/autodarts-desktop.AppImage'
    bundle = home / '.local/share/autodarts'
    prefer_headless = (home / '.config/180-hitters/prefer-headless').is_file() and cli.is_file()
    if installation=='desktop' or (installation=='auto' and image.is_file() and not prefer_headless):
        if image.is_symlink(): raise ValueError('De AutoDarts AppImage is een koppeling; controleer de installatie.')
        return 'desktop', desktop_version(image), image
    if cli.is_file():
        if cli.resolve() != (bundle / 'autodarts').resolve() or bundle.is_symlink():
            raise ValueError('Deze oudere AutoDarts-installatielocatie moet eerst worden gemigreerd.')
        result = subprocess.run([str(cli), '--version'], check=True, capture_output=True, text=True, timeout=10)
        return 'headless', version(result.stdout), bundle
    return 'headless', '', bundle


def process_owns_listener(pid, port=3180):
    sockets=set()
    for table in ('tcp','tcp6'):
        for line in (Path('/proc/net')/table).read_text().splitlines()[1:]:
            fields=line.split()
            if fields[3]=='0A' and int(fields[1].rsplit(':',1)[1],16)==port:sockets.add(fields[9])
    for fd in (Path('/proc')/str(pid)/'fd').iterdir():
        try:
            target=os.readlink(fd)
            if target.startswith('socket:[') and target[8:-1] in sockets:return True
        except OSError:pass
    return False


def verify_headless_runtime(target):
    result=subprocess.run(['systemctl','--user','show','autodarts.service','-p','MainPID','--value'],
                          check=True,capture_output=True,text=True,timeout=10)
    try:
        pid=int(result.stdout.strip())
        if pid<=0 or not os.path.samefile(Path('/proc')/str(pid)/'exe',target/'autodarts'):
            raise ValueError()
        if not process_owns_listener(pid):raise ValueError()
    except (OSError,ValueError):
        raise ValueError('De actieve camera-engine gebruikt een ander bestand of bezit de lokale API-poort niet. De actieve update is niet bevestigd.')


def verify_desktop_launcher(home,target):
    entry=home/'.local/share/applications/autodarts-desktop.desktop'
    if entry.is_symlink():raise ValueError('De AutoDarts Desktop-menukoppeling is een bestandskoppeling; controleer die eerst.')
    if not entry.is_file():raise ValueError('De nieuwe AutoDarts Desktop-menukoppeling ontbreekt.')
    # The official installer writes the canonical AppImage path as one quoted
    # desktop-entry argument. Do not execute or reinterpret arbitrary Exec text.
    text=entry.read_text(encoding='utf-8');valid=False
    for line in text.splitlines():
        if not line.startswith('Exec='):continue
        try:
            arguments=shlex.split(line[5:])
            valid=bool(arguments) and arguments[0].replace('%%','%')==str(target) and arguments[1:] in ([],['%u'],['%U'])
        except ValueError:pass
    if not valid:
        raise ValueError('De AutoDarts Desktop-menukoppeling verwijst nog niet naar het bijgewerkte programma.')


def restore_tree(saved, target, failed):
    if target.exists(): target.rename(failed)
    if saved.is_dir(): shutil.copytree(saved, target)
    elif saved.is_file(): shutil.copy2(saved, target)


def perform(status=STATUS, check_only=False, installation='auto'):
    if os.geteuid() == 0:
        raise RuntimeError('AutoDarts moet worden bijgewerkt als de aangemelde NUC-gebruiker.')
    if installation not in ('auto','headless','desktop'):raise ValueError('Ongeldig AutoDarts-onderdeel.')
    home = Path.home()
    work = home / '.local/state/180-hitters/autodarts-updater'
    work.mkdir(parents=True, exist_ok=True, mode=0o700);work.chmod(0o700)
    with (work / 'update.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        info = {'selection':installation}; backup = None; target = None; was_running = False; attempted = False; created_unit = None
        def state(stage, message, **extra):
            write_status(status, state=stage, busy=stage in BUSY, message=message, **info, **extra)
        try:
            state('checking', 'Geïnstalleerde AutoDarts en de officiële stabiele versie controleren...')
            mode, current, target = identify(home,installation)
            info.update(mode=mode,installedVersion=current,runningVerified=False)
            # Never introduce another engine alongside an old system installation.
            old = subprocess.run(['systemctl', 'show', 'autodarts.service', '-p', 'LoadState', '--value'], capture_output=True, text=True, timeout=5)
            if mode=='headless' and old.stdout.strip() == 'loaded':
                raise ValueError('Er is een oude AutoDarts-systeemservice. Migreer die eerst via de officiële AutoDarts-installatiehulp.')
            if mode=='headless' and current and user_service('is-active',check=False).returncode==0:
                verify_headless_runtime(target);info.update(runningVerified=True,activeVersion=current)
            arch = {'x86_64':'amd64', 'aarch64':'arm64', 'arm64':'arm64'}.get(platform.machine())
            if not arch: raise ValueError('Deze Linux-processor wordt niet door deze updater ondersteund.')
            with tempfile.TemporaryDirectory(prefix='hitters-autodarts-') as temporary:
                directory = Path(temporary)
                index = directory / 'latest.json'
                download(f'{RELEASES}/{mode}/downloads/latest.stable.json', index)
                latest = latest_release(json.loads(index.read_text()), mode, arch)
                repair=False
                if mode=='desktop':
                    try:verify_desktop_launcher(home,target)
                    except ValueError:repair=True
                update_available = not current or parts(latest) > parts(current) or repair
                info.update(installedVersion=current, latestVersion=latest, mode=mode, updateAvailable=update_available,repairRequired=repair)
                if not update_available:
                    message=(f'AutoDarts Desktop-bestand is actueel ({current}). Ziet het oude venster er anders uit? Sluit AutoDarts volledig af en open Autodarts Desktop via het Ubuntu-appmenu.' if mode=='desktop'
                             else f'AutoDarts camera-engine is actueel ({current}).')
                    state('current', message);return
                if check_only:
                    state('checked', 'De AutoDarts Desktop-menukoppeling moet worden hersteld.' if repair and current==latest else f'AutoDarts {latest} is beschikbaar.');return
                script = directory / 'install.sh'
                download(INSTALLER, script)
                if not script.read_bytes().startswith(b'#!/bin/bash'):
                    raise ValueError('De officiële installer is niet als installatiescript herkend.')
                state('backup', 'Bordinstellingen, kalibratie en de bestaande installatie bewaren...')
                backup = work / ('backup-' + time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:8])
                backup.mkdir(mode=0o700)
                config = home / '.config/autodarts'
                if config.is_symlink(): raise ValueError('De AutoDarts-configuratiemap is een koppeling.')
                if config.exists(): shutil.copytree(config, backup / 'config')
                if mode=='desktop':
                    desktop_config=home/'.config/autodarts-desktop'
                    if desktop_config.is_symlink():raise ValueError('De Desktop-configuratiemap is een koppeling.')
                    if desktop_config.exists():shutil.copytree(desktop_config,backup/'desktop-config')
                    launcher=home/'.local/share/applications/autodarts-desktop.desktop'
                    if launcher.is_symlink():raise ValueError('Controleer eerst de AutoDarts Desktop-menukoppeling; dit is een bestandskoppeling.')
                    if launcher.is_file():shutil.copy2(launcher,backup/'desktop-launcher')
                if target.is_dir(): shutil.copytree(target, backup / 'program')
                elif target.is_file(): shutil.copy2(target, backup / 'program')
                if mode == 'headless':
                    was_running = user_service('is-active', check=False).returncode == 0
                    user_service('stop', check=was_running)
                    info['runningVerified']=False;info.pop('activeVersion',None)
                    state('backup', 'Wachten tot de vorige AutoDarts-verbindingen zijn afgesloten...')
                    wait_local_port()
                state('installing', f'Officiële AutoDarts {latest} installeren. Laat de NUC aan...')
                attempted = True
                with (work / 'installer.log').open('w') as log:
                    subprocess.run(['bash', str(script), '--' + mode, '--version', latest],
                                   check=True, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, timeout=600)
                state('verifying', 'Geïnstalleerde AutoDarts controleren...')
                if mode == 'headless':
                    _, installed, _ = identify(home,'headless')
                    if installed != latest: raise ValueError('De geïnstalleerde AutoDarts-versie klopt niet.')
                    unit = home / '.config/systemd/user/autodarts.service'
                    if not unit.exists():
                        unit.parent.mkdir(parents=True, exist_ok=True)
                        unit.write_text('[Unit]\nDescription=AutoDarts board\n[Service]\nExecStart=' + str(home / '.local/bin/autodarts') + ' run\nRestart=on-failure\n[Install]\nWantedBy=default.target\n')
                        subprocess.run(['systemctl','--user','daemon-reload'],check=True,timeout=10,capture_output=True)
                        created_unit=unit
                    if was_running or created_unit:
                        user_service('start')
                        deadline=time.monotonic()+40
                        while True:
                            try:
                                with urlopen('http://127.0.0.1:3180/api/state',timeout=2) as response:value=json.load(response)
                                if type(value.get('running')) is bool and isinstance(value.get('throws'),list):break
                            except (OSError,ValueError):pass
                            if time.monotonic()>deadline:raise ValueError('AutoDarts antwoordt niet met een ondersteunde camerastatus.')
                            time.sleep(1)
                        verify_headless_runtime(target);info.update(runningVerified=True,activeVersion=installed)
                    if created_unit:user_service('enable')
                else:
                    installed=desktop_version(target)
                    if installed!=latest:raise ValueError('Het geinstalleerde AutoDarts Desktop-bestand heeft niet de gevraagde versie. Bijwerken is niet bevestigd.')
                    verify_desktop_launcher(home,target)
                info['installedVersion']=latest;info['updateAvailable']=False;info['repairRequired']=False
                if mode=='desktop':
                    state('restart-required',f'AutoDarts Desktop {latest} is geinstalleerd en het programmabestand is gecontroleerd. Sluit het oude AutoDarts-venster volledig af (ook het systeemvak) en open Autodarts Desktop via het Ubuntu-appmenu. De versie van het geopende venster is nog niet gecontroleerd.',backupAvailable=True,restartRequired=True)
                else:
                    state('updated', f'AutoDarts {latest} is geïnstalleerd. Controleer AutoDarts en zet daarna Camera aan in 180 Hitters.', backupAvailable=True)
        except Exception as error:
            recovered=False
            if attempted and backup is not None:
                state('recovering', 'Bijwerken is niet gelukt; vorige installatie herstellen...')
                try:
                    if info.get('mode')=='headless':user_service('stop',check=False)
                    restore_tree(backup/'program',target,backup/'failed-program')
                    config=home/'.config/autodarts'
                    restore_tree(backup/'config',config,backup/'failed-config')
                    if info.get('mode')=='desktop':
                        restore_tree(backup/'desktop-config',home/'.config/autodarts-desktop',backup/'failed-desktop-config')
                        launcher=home/'.local/share/applications/autodarts-desktop.desktop'
                        restore_tree(backup/'desktop-launcher',launcher,backup/'failed-desktop-launcher')
                    if created_unit:
                        user_service('disable',check=False);created_unit.unlink()
                        subprocess.run(['systemctl','--user','daemon-reload'],check=True,timeout=10,capture_output=True)
                    if was_running:user_service('start')
                    recovered=True
                except Exception:pass
            elif was_running:
                try:user_service('start')
                except Exception:pass
            message='AutoDarts bijwerken is mislukt. '+(str(error) if isinstance(error,ValueError) else 'Controleer internet, vrije opslag en de installatie op de NUC.')
            if recovered:message+=' De vorige installatie is teruggezet.'
            state('error',message,recovered=recovered)
            raise


if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--check',action='store_true');parser.add_argument('--installation',choices=('auto','headless','desktop'),default='auto');args=parser.parse_args()
    try:perform(check_only=args.check,installation=args.installation)
    except Exception:raise SystemExit(1)
