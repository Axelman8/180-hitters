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


def identify(home):
    cli = home / '.local/bin/autodarts'
    image = home / '.local/bin/autodarts-desktop.AppImage'
    bundle = home / '.local/share/autodarts'
    if cli.is_file():
        if cli.resolve() != (bundle / 'autodarts').resolve() or bundle.is_symlink():
            raise ValueError('Deze oudere AutoDarts-installatielocatie moet eerst worden gemigreerd.')
        result = subprocess.run([str(cli), '--version'], check=True, capture_output=True, text=True, timeout=10)
        return 'headless', version(result.stdout), bundle
    if image.is_file():
        if image.is_symlink(): raise ValueError('De AutoDarts AppImage is een koppeling; controleer de installatie.')
        return 'desktop', '', image
    return 'headless', '', bundle


def restore_tree(saved, target, failed):
    if target.exists(): target.rename(failed)
    if saved.is_dir(): shutil.copytree(saved, target)
    elif saved.is_file(): shutil.copy2(saved, target)


def perform(status=STATUS, check_only=False):
    if os.geteuid() == 0:
        raise RuntimeError('AutoDarts moet worden bijgewerkt als de aangemelde NUC-gebruiker.')
    home = Path.home()
    work = home / '.local/state/180-hitters/autodarts-updater'
    work.mkdir(parents=True, exist_ok=True, mode=0o700);work.chmod(0o700)
    with (work / 'update.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        info = {}; backup = None; target = None; was_running = False; attempted = False; created_unit = None
        def state(stage, message, **extra):
            write_status(status, state=stage, busy=stage in BUSY, message=message, **info, **extra)
        try:
            state('checking', 'Geïnstalleerde AutoDarts en de officiële stabiele versie controleren...')
            # Never introduce another owner alongside an old system installation.
            old = subprocess.run(['systemctl', 'show', 'autodarts.service', '-p', 'LoadState', '--value'], capture_output=True, text=True, timeout=5)
            if old.stdout.strip() == 'loaded':
                raise ValueError('Er is een oude AutoDarts-systeemservice. Migreer die eerst via de officiële AutoDarts-installatiehulp.')
            mode, current, target = identify(home)
            arch = {'x86_64':'amd64', 'aarch64':'arm64', 'arm64':'arm64'}.get(platform.machine())
            if not arch: raise ValueError('Deze Linux-processor wordt niet door deze updater ondersteund.')
            with tempfile.TemporaryDirectory(prefix='hitters-autodarts-') as temporary:
                directory = Path(temporary)
                index = directory / 'latest.json'
                download(f'{RELEASES}/{mode}/downloads/latest.stable.json', index)
                latest = latest_release(json.loads(index.read_text()), mode, arch)
                update_available = not current or parts(latest) > parts(current)
                info.update(installedVersion=current, latestVersion=latest, mode=mode, updateAvailable=update_available)
                if not update_available:
                    state('current', f'AutoDarts is actueel ({current}).');return
                if check_only:
                    state('checked', f'AutoDarts {latest} is beschikbaar.');return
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
                if target.is_dir(): shutil.copytree(target, backup / 'program')
                elif target.is_file(): shutil.copy2(target, backup / 'program')
                if mode == 'headless':
                    was_running = user_service('is-active', check=False).returncode == 0
                    user_service('stop', check=was_running)
                    state('backup', 'Wachten tot de vorige AutoDarts-verbindingen zijn afgesloten...')
                    wait_local_port()
                state('installing', f'Officiële AutoDarts {latest} installeren. Laat de NUC aan...')
                attempted = True
                with (work / 'installer.log').open('w') as log:
                    subprocess.run(['bash', str(script), '--' + mode, '--version', latest],
                                   check=True, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, timeout=600)
                state('verifying', 'Geïnstalleerde AutoDarts controleren...')
                if mode == 'headless':
                    _, installed, _ = identify(home)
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
                    if created_unit:user_service('enable')
                info['installedVersion']=latest;info['updateAvailable']=False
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
    parser=argparse.ArgumentParser();parser.add_argument('--check',action='store_true');args=parser.parse_args()
    try:perform(check_only=args.check)
    except Exception:raise SystemExit(1)
