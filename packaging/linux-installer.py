#!/usr/bin/env python3
"""Administrator-approved Linux installation/repair, with a non-root GUI."""
from pathlib import Path
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
KEY = '180-hitters-archive-keyring.gpg'
SOURCES = '180-hitters.sources'


def emit(message, **values):
    print(json.dumps({'message': message, **values}, ensure_ascii=False), flush=True)


def installed_version():
    result = subprocess.run(['dpkg-query', '-W', '-f=${Version}', 'dartsapp'],
                            capture_output=True, text=True, timeout=8)
    return result.stdout.strip() if result.returncode == 0 else ''


def running_version():
    try:
        with urlopen('http://127.0.0.1:8765/api/desktop-installation', timeout=2) as response:
            value = json.load(response)
        return value.get('runningVersion') or value.get('version') or ''
    except (OSError, ValueError):
        return ''


def atomic_file(target, data):
    if target.is_symlink():
        raise RuntimeError('Onverwachte koppeling in de softwarebron; laat de installatie controleren.')
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(data); handle.flush(); os.fsync(handle.fileno())
    try:
        temporary.chmod(0o644); temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def register_source(base=Path('/'), key_folder=HERE / 'linux-signing'):
    """Fixed publisher key and source; no arbitrary package, URL or root command."""
    key = base / 'usr/share/keyrings' / KEY
    source = base / 'etc/apt/sources.list.d' / SOURCES
    backup = base / 'var/lib/dartsapp-installation/source-backups'
    for target, data in [(key, (key_folder / KEY).read_bytes()),
                         (source, (key_folder / SOURCES).read_bytes())]:
        if target.is_symlink():
            raise RuntimeError('Onverwachte koppeling in de softwarebron; laat de installatie controleren.')
        if target.exists() and target.read_bytes() != data:
            backup.mkdir(parents=True, exist_ok=True, mode=0o700)
            shutil.copy2(target, backup / (target.name + '.' + str(time.time_ns())))
        atomic_file(target, data)
    return source


def checked(command, timeout=180):
    result = subprocess.run(command, capture_output=True, text=True, timeout=timeout,
                            env={**os.environ, 'DEBIAN_FRONTEND': 'noninteractive', 'LC_ALL': 'C'})
    if result.returncode:
        detail = (result.stdout + '\n' + result.stderr).strip()
        if 'lock' in detail.lower() and any(word in detail.lower() for word in ('held', 'locked', 'could not get')):
            raise RuntimeError('Pakketbeheer is nog bezig. Sluit App Center, wacht even en probeer opnieuw.\n' + detail[-5000:])
        raise RuntimeError(detail[-7000:] or 'Het Linux-installatieprogramma gaf geen verdere uitleg.')
    return result.stdout


def install():
    if os.geteuid() != 0:
        raise RuntimeError('Bevestig de installatie via het normale Linux-beheerdersvenster.')
    emit('1/4  Ondertekende 180 Hitters-softwarebron voorbereiden.')
    source = register_source()
    # An older repair run may have removed distribution package lists during
    # its single-source refresh. Refill them so new dependencies can resolve.
    emit('2/4  Ubuntu/Debian-pakketlijsten en de ondertekende softwarebron controleren.')
    checked(['apt-get', '--no-list-cleanup', 'update'])
    checked(['apt-get', '-o', 'Dir::Etc::sourcelist=' + str(source), '-o', 'Dir::Etc::sourceparts=-',
             '-o', 'APT::Update::Error-Mode=any', '--no-list-cleanup', 'update'])
    emit('3/4  180 Hitters installeren of herstellen. Spelers en partijen blijven bewaard.')
    checked(['apt-get', '-y', '--reinstall', 'install', 'dartsapp'], timeout=600)
    version = installed_version()
    if not version:
        raise RuntimeError('Linux bevestigt nog geen geïnstalleerde 180 Hitters-versie.')
    emit('4/4  Controleren of de nieuwe versie ook echt draait.')
    deadline = time.monotonic() + 35
    while time.monotonic() < deadline:
        if running_version() == version:
            emit('Gereed: 180 Hitters ' + version + ' is geïnstalleerd en gestart.', complete=True, version=version)
            return
        time.sleep(.5)
    raise RuntimeError('Versie ' + version + ' is geïnstalleerd, maar de actieve app is nog niet bijgewerkt. '
                       'Herstart de NUC en open 180 Hitters opnieuw. Je partijen blijven bewaard.')


def gui():
    if os.geteuid() == 0:
        raise RuntimeError('Open de installer vanuit het toepassingenmenu, zonder sudo.')
    import tkinter as tk
    window = tk.Tk(); window.title('180 Hitters installeren en herstellen')
    window.geometry('760x620'); window.minsize(540, 440); window.configure(bg='#10232b')
    heading = tk.Label(window, text='180 Hitters installeren / herstellen', font=('Sans', 22, 'bold'),
                       fg='white', bg='#10232b', wraplength=680, justify='left')
    heading.pack(anchor='w', padx=24, pady=(22, 12))
    tk.Label(window, text='Gebruik deze knop ook als App Center alleen “Installed” toont. '
             'Linux vraagt om je beheerderswachtwoord. Spelers, partijen en camerakalibratie blijven bewaard.',
             font=('Sans', 12), fg='white', bg='#10232b', wraplength=680, justify='left').pack(anchor='w', padx=24)
    status = tk.StringVar(value='Geïnstalleerd: ' + (installed_version() or 'nog niet geïnstalleerd') +
                         '  ·  Actief: ' + (running_version() or 'app niet gestart'))
    tk.Label(window, textvariable=status, font=('Sans', 13), fg='#cfef73', bg='#10232b',
             wraplength=680, justify='left').pack(anchor='w', padx=24, pady=16)
    log = tk.Text(window, height=10, wrap='word', bg='#0b171d', fg='white', font=('Sans', 11))
    log.pack(fill='both', expand=True, padx=24, pady=8)
    events = queue.Queue(); busy = False
    def append(text):
        log.insert('end', text + '\n'); log.see('end')
    def begin():
        nonlocal busy
        if busy: return
        busy = True; start.configure(state='disabled'); status.set('Wacht op de Linux-goedkeuring…')
        append('Installatie gestart. Bevestig het Linux-beheerdersvenster.')
        def worker():
            try:
                process = subprocess.Popen(['pkexec', str(HERE / 'linux-install-system')], stdout=subprocess.PIPE,
                                           stderr=subprocess.PIPE, text=True)
                for line in process.stdout:
                    try: events.put(('message', json.loads(line).get('message', line.strip())))
                    except ValueError: events.put(('message', line.strip()))
                error = process.stderr.read().strip(); code = process.wait()
                if code in (126, 127): events.put(('message', 'Geen Linux-goedkeuring ontvangen. Je kunt opnieuw proberen.'))
                elif code: events.put(('message', error or 'Installatie niet voltooid; kopieer de diagnose hieronder.'))
            except Exception as error: events.put(('message', str(error)))
            finally: events.put(('finished', None))
        threading.Thread(target=worker, daemon=True).start()
    start = tk.Button(window, text='Installeren / bijwerken / herstellen', command=begin, bg='#cfef73',
                      fg='#10232b', font=('Sans', 14, 'bold'), pady=12)
    start.pack(fill='x', padx=24, pady=10)
    footer = tk.Frame(window, bg='#10232b'); footer.pack(fill='x', padx=24, pady=(0, 20))
    def copy():
        window.clipboard_clear(); window.clipboard_append(log.get('1.0', 'end').strip())
    tk.Button(footer, text='Diagnose kopiëren', command=copy, font=('Sans', 12), pady=8).pack(side='left')
    def open_game(): subprocess.Popen(['xdg-open', 'http://127.0.0.1:8765'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tk.Button(footer, text='180 Hitters openen', command=open_game, font=('Sans', 12), pady=8).pack(side='right')
    def poll():
        nonlocal busy
        try:
            while True:
                kind, text = events.get_nowait()
                if kind == 'finished': busy = False; start.configure(state='normal')
                else: status.set(text); append(text)
        except queue.Empty: pass
        window.after(100, poll)
    poll(); window.mainloop()


if __name__ == '__main__':
    try:
        if sys.argv[1:] == ['--install']: install()
        elif not sys.argv[1:]: gui()
        else: raise RuntimeError('Onbekende installatieoptie.')
    except Exception as error:
        if sys.argv[1:] == ['--install']: emit('Installatie niet voltooid: ' + str(error), error=True)
        else: print(str(error), file=sys.stderr)
        raise SystemExit(1)
