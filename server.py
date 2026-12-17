"""Offline shared scoreboard. Python standard library only."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from threading import Lock, Thread
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import uuid
import hashlib

BACKUP_COUNT = 30
BACKUP_BYTES = 100 * 1024 * 1024
STORAGE_RESERVE = 50 * 1024 * 1024
CURRENT_SCREEN_ORIENTATION = None


def repair_match_symbols(match):
    """Repair only display markers damaged by old Android ASCII decoding."""
    if not isinstance(match, dict): return False
    symbols = ('\u25cb', '\u00d7', '\u25b3', '\u25a1')
    states = [match.get('state')]
    states.extend(match.get('undo') or [])
    states.extend(item.get('state') for item in match.get('future') or [] if isinstance(item, dict))
    changed = False
    for state in states:
        if not isinstance(state, dict) or not isinstance(state.get('players'), list): continue
        for field in ('sonnySymbol', 'fourSymbol'):
            used = {p.get(field) for p in state['players'] if isinstance(p, dict) and isinstance(p.get(field), str) and p.get(field) in symbols}
            for index, player in enumerate(state['players']):
                if not isinstance(player, dict): continue
                value = player.get(field)
                if isinstance(value, str) and ('\ufffd' in value or len(value) > 8):
                    preferred = symbols[index % 4]
                    player[field] = preferred if preferred not in used else next((s for s in symbols if s not in used), preferred)
                    used.add(player[field]); changed = True
        chosen = state.get('fourSymbols')
        if isinstance(chosen, list):
            for index, value in enumerate(chosen):
                if isinstance(value, str) and ('\ufffd' in value or len(value) > 8):
                    player = state['players'][index] if index < len(state['players']) else {}
                    chosen[index] = player.get('fourSymbol', symbols[index % 4]) if isinstance(player, dict) else symbols[index % 4]
                    changed = True
    return changed


def online_import_valid(incoming, online):
    marker = incoming.get('onlineSync') or {}
    return (online['active'] and isinstance(marker, dict)
            and marker.get('code') == online['code'] and marker.get('key') == online['key']
            and type(marker.get('revision')) is int and marker['revision'] >= online['remoteRevision'])


def online_classic_write_allowed(before, after, online, imported=False):
    if not online['active'] or before.get('game') not in ('x01','cricket','tactics') or imported:
        return True
    if before == after:
        return True
    old, new = before.get('history', []), after.get('history', [])
    return (online['ready'] and before.get('phase') == 'playing' and before.get('active') == online['role']
            and before.get('startedAt') == after.get('startedAt') and len(new) == len(old)+1
            and new[:-1] == old and before.get('game') == after.get('game'))


def camera_bull_corner_choice(state, previous, hits):
    """Only resolving a detected single bull may retain later camera events."""
    before = (previous or {}).get('hits') or []
    if (state.get('game') != 'fourinarow' or state.get('phase') != 'playing'
            or len(before) != len(hits)):
        return False
    choices = [i for i, (old, new) in enumerate(zip(before, hits))
               if old.get('needsBullCorner') is True and not new.get('needsBullCorner')]
    if len(choices) != 1:
        return False
    selected = choices[0]
    for i, (old, new) in enumerate(zip(before, hits)):
        if i != selected and (any(old.get(key) != new.get(key) for key in ('number', 'mult', 'cell'))
                              or bool(old.get('needsBullCorner')) != bool(new.get('needsBullCorner'))):
            return False
    hit = hits[selected]
    cell = hit.get('cell')
    board, owners = state.get('fourBoard') or [], state.get('fourOwners') or []
    return (before[selected].get('number') == 25 and before[selected].get('mult') == 1
            and hit.get('number') == 25 and hit.get('mult') == 1 and not hit.get('needsBullCorner')
            and type(cell) is int and 0 <= cell < len(board) and cell < len(owners)
            and str(board[cell]).startswith('sb') and owners[cell] is None
            and not any(i != selected and other.get('cell') == cell for i, other in enumerate(hits)))


class MatchLibrary:
    """One durable snapshot per game; independent of rotating recovery backups."""
    def __init__(self, directory):
        self.directory = Path(directory)

    @staticmethod
    def identity(match):
        state = (match or {}).get('state') or {}
        if not state.get('players'): return None
        source = str(state.get('game', 'x01')) + ':' + str(state.get('startedAt') or json.dumps([p.get('name') for p in state['players']]))
        return hashlib.sha256(source.encode('utf-8')).hexdigest()[:32]

    def get(self, game_id):
        if not isinstance(game_id, str) or not re.fullmatch('[a-f0-9]{32}', game_id):
            raise ValueError('Ongeldige partij.')
        if self.is_deleted(game_id): raise FileNotFoundError('Partij is verwijderd.')
        value = json.loads((self.directory / (game_id + '.json')).read_text(encoding='utf-8'))
        repair_match_symbols(value.get('match'))
        return value

    def is_deleted(self, game_id):
        return bool(game_id and re.fullmatch('[a-f0-9]{32}', game_id) and
                    (self.directory / '.deleted' / game_id).is_file())

    @staticmethod
    def validate_ids(game_ids):
        if not isinstance(game_ids, list) or not 1 <= len(game_ids) <= 10000 or any(
                not isinstance(value, str) or not re.fullmatch('[a-f0-9]{32}', value) for value in game_ids):
            raise ValueError('Selecteer geldige partijen om te verwijderen.')
        return list(dict.fromkeys(game_ids))

    def delete(self, game_ids):
        game_ids = self.validate_ids(game_ids)
        markers = self.directory / '.deleted'
        deleted = []
        for game_id in game_ids:
            target = self.directory / (game_id + '.json')
            if not target.is_file() and not self.is_deleted(game_id): continue
            # Recovery-copy imports and delayed writes must not restore games
            # which the user explicitly deleted.
            markers.mkdir(parents=True, exist_ok=True)
            with (markers / game_id).open('wb') as handle:
                handle.flush(); os.fsync(handle.fileno())
            target.unlink(missing_ok=True)
            deleted.append(game_id)
        return deleted

    def record(self, match, draft=None, timestamp=None):
        game_id = self.identity(match)
        if not game_id or match.get('historyNavigation') or self.is_deleted(game_id): return game_id
        try: previous = self.get(game_id)
        except (OSError, ValueError): previous = None
        if previous and timestamp is not None and previous['time'] > timestamp: return game_id
        if previous and previous['match'] == match and previous.get('draft') == draft: return game_id
        self.directory.mkdir(parents=True, exist_ok=True)
        value = {'id': game_id, 'time': timestamp if timestamp is not None else time.time(), 'match': match, 'draft': draft}
        target = self.directory / (game_id + '.json')
        temporary = target.with_suffix('.tmp')
        with temporary.open('w', encoding='utf-8') as handle:
            json.dump(value, handle, ensure_ascii=False, allow_nan=False)
            handle.flush(); os.fsync(handle.fileno())
        temporary.replace(target)
        return game_id

    def items(self, current=None):
        result = []
        for file in self.directory.glob('*.json'):
            try:
                saved = self.get(file.stem); state = saved['match']['state']
                result.append({'id': file.stem, 'time': saved['time'], 'game': state['game'],
                               'training121': state.get('training121', False), 'startedAt': state.get('startedAt'),
                               'players': [p['name'] for p in state['players']], 'phase': state['phase'],
                               'winner': state.get('winner'), 'turns': len(state.get('history', [])),
                               'current': file.stem == self.identity(current)})
            except (OSError, ValueError, KeyError, TypeError): continue
        return sorted(result, key=lambda item: item['time'], reverse=True)


def prune_backups(directory, max_count=BACKUP_COUNT, max_bytes=BACKUP_BYTES):
    """Only our UUID-named backups; never follow links or delete the newest."""
    if directory.is_symlink() or not directory.is_dir(): return
    files = []
    for file in directory.glob('*.json'):
        if len(file.stem) != 32 or any(c not in '0123456789abcdef' for c in file.stem) or file.is_symlink() or not file.is_file(): continue
        info = file.stat()
        files.append((info.st_mtime_ns, file.name, file, info.st_size))
    files.sort(reverse=True)
    total = sum(item[3] for item in files)
    count = len(files)
    for _, _, file, size in reversed(files[1:]):
        if count <= max_count and total <= max_bytes: break
        file.unlink()
        count -= 1
        total -= size


def room_for(directory, *values):
    needed = sum(len(json.dumps(v, ensure_ascii=False, allow_nan=False).encode('utf-8')) for v in values)
    return shutil.disk_usage(directory).free >= STORAGE_RESERVE + needed

CONTROL_TOKEN = 'd7c87006c31f4da2a4348eeb05b59c8b'
DEFAULT_VENUE = {
    'venueName': '180 Hitters', 'city': '', 'playerListName': 'Clubspelers',
    'slogan': 'Samen aan de oche.', 'screensaverEnabled': True,
    'logoData': '', 'backgroundData': '', 'clubWifiName': '', 'clubWifiQr': '',
    'hotspotName': '180 Hitters wifi', 'hotspotPassword': ''
}


def clean_venue(value):
    """Return a complete, bounded venue profile or reject unsafe input."""
    if not isinstance(value, dict) or set(value) != set(DEFAULT_VENUE):
        raise ValueError('Ongeldig locatieprofiel.')
    limits = {'venueName': 60, 'city': 60, 'playerListName': 40, 'slogan': 100,
              'clubWifiName': 80, 'clubWifiQr': 500,
              'hotspotName': 80, 'hotspotPassword': 100}
    result = {}
    for key, fallback in DEFAULT_VENUE.items():
        incoming = value[key]
        if isinstance(fallback, bool):
            if type(incoming) is not bool: raise ValueError('Ongeldig locatieprofiel.')
            result[key] = incoming
        elif key in ('logoData', 'backgroundData'):
            if not isinstance(incoming, str) or len(incoming) > 2_500_000 or (incoming and not incoming.startswith(('data:image/png;base64,', 'data:image/jpeg;base64,', 'data:image/webp;base64,'))):
                raise ValueError('Gebruik een PNG-, JPG- of WebP-afbeelding van maximaal 1,8 MB.')
            result[key] = incoming
        else:
            if not isinstance(incoming, str) or len(incoming.strip()) > limits[key]:
                raise ValueError('Ongeldig locatieprofiel.')
            result[key] = incoming.strip()
    if not result['venueName'] or not result['playerListName'] or not result['hotspotName']:
        raise ValueError('Naam, spelerslijst en hotspotnaam zijn verplicht.')
    if result['clubWifiQr'] and not result['clubWifiQr'].startswith('WIFI:'):
        raise ValueError('De clubwifi-QR moet met WIFI: beginnen.')
    return result


def network_control(action, target=None, payload=None):
    helper = '/usr/local/sbin/darts-network'
    if os.name != 'posix' or not Path(helper).is_file():
        raise RuntimeError('Netwerkkeuze is nog niet ingesteld op deze NUC.')
    args = ['sudo', '-n', helper, action]
    if target is not None:
        if not isinstance(target, str) or str(uuid.UUID(target)) != target:
            raise ValueError('Kies een opgeslagen wifi-netwerk.')
        args.append(target)
    result = subprocess.run(args, input=json.dumps(payload) if payload is not None else None,
                            capture_output=True, text=True, timeout=20)
    try:
        response = json.loads(result.stdout)
    except ValueError:
        raise RuntimeError('Netwerkbeheer is tijdelijk niet beschikbaar.')
    if result.returncode or 'error' in response:
        raise RuntimeError(response.get('error', 'Netwerkbeheer is tijdelijk niet beschikbaar.'))
    return response


def wifi_qr(ssid, password):
    """Build the standard ZXing Wi-Fi QR payload used by Android and iOS."""
    def escape(value):
        return ''.join('\\' + char if char in '\\;,:' else char for char in value)
    return f'WIFI:T:WPA;S:{escape(ssid)};P:{escape(password)};H:false;;'


def system_update_busy():
    try:
        value=json.loads(Path('/var/lib/dartsapp/autodarts-update.json').read_text())
        if value.get('busy') is not True:return False
        return subprocess.run(['systemctl','is-active','180-hitters-autodarts-update.service'],capture_output=True,text=True,timeout=3).stdout.strip() in ('active','activating')
    except (OSError,ValueError,TypeError):return False


def system_control(action):
    helper = '/usr/local/sbin/darts-system'
    if os.name == 'posix' and not Path(helper).is_file() and Path(__file__).parent == Path('/usr/lib/dartsapp'):
        # An older bundle first installs the new updater itself. Trigger it once
        # more so it can provision the allowlisted desktop broker.
        try:
            (Path('/var/lib/dartsapp') / 'update.request').touch()
            deadline = time.monotonic() + 8
            while not Path(helper).is_file() and time.monotonic() < deadline:
                time.sleep(.2)
        except OSError:
            pass
    if os.name != 'posix' or not Path(helper).is_file():
        raise RuntimeError('NUC-bediening is nog niet geïnstalleerd.')
    if action not in ('status', 'bluetooth-on', 'bluetooth-off', 'wifi-on', 'wifi-off', 'restart', 'shutdown', 'kiosk', 'windowed', 'kiosk-open', 'camera-start', 'camera-setup', 'autodarts-check', 'autodarts-update', 'autodarts-status', 'autodarts-check-desktop', 'autodarts-update-desktop', 'autodarts-check-headless', 'autodarts-update-headless'):
        raise ValueError('Ongeldige NUC-actie.')
    result = subprocess.run(['sudo', '-n', helper, action], capture_output=True, text=True,
                            timeout=15 if action in ('kiosk', 'windowed', 'kiosk-open') else 8)
    try:
        response = json.loads(result.stdout)
    except ValueError:
        raise RuntimeError('NUC-bediening is tijdelijk niet beschikbaar.')
    if result.returncode or 'error' in response:
        raise RuntimeError(response.get('error', 'NUC-bediening is tijdelijk niet beschikbaar.'))
    return response


def desktop_environment():
    env = os.environ.copy()
    # A manually started server and some older Linux installations do not have
    # a reachable per-user systemd manager.  Kiosk control should still use the
    # active graphical session instead of exposing systemctl's raw error.
    try:
        result = subprocess.run(['systemctl', '--user', 'show-environment'],
                                capture_output=True, text=True, timeout=3)
        lines = result.stdout.splitlines() if result.returncode == 0 else ()
    except (OSError, subprocess.SubprocessError):
        lines = ()
    for line in lines:
        key, _, value = line.partition('=')
        if key in ('DISPLAY', 'XAUTHORITY', 'DBUS_SESSION_BUS_ADDRESS', 'XDG_RUNTIME_DIR'):
            env[key] = value

    runtime = Path('/run/user') / str(os.getuid() if hasattr(os, 'getuid') else -1)
    if runtime.is_dir():
        env.setdefault('XDG_RUNTIME_DIR', str(runtime))
        if (runtime / 'bus').exists():
            env.setdefault('DBUS_SESSION_BUS_ADDRESS', f'unix:path={runtime}/bus')
    if not env.get('DISPLAY'):
        sockets = sorted(Path('/tmp/.X11-unix').glob('X[0-9]*'))
        if sockets:
            env['DISPLAY'] = ':' + sockets[0].name[1:]

    authority = Path(env.get('XAUTHORITY', '/nonexistent'))
    if not authority.is_file():
        candidates = [runtime / 'gdm' / 'Xauthority', Path.home() / '.Xauthority']
        if runtime.is_dir():
            candidates.extend(sorted(runtime.glob('.mutter-Xwaylandauth.*')))
        authority = next((candidate for candidate in candidates if candidate.is_file()), authority)
        if authority.is_file():
            env['XAUTHORITY'] = str(authority)
    if not env.get('DISPLAY') or not authority.is_file():
        raise RuntimeError('Meld de NUC eerst aan op het bureaublad.')
    return env


def screen_orientation(orientation=None):
    """Read or persist the dedicated desktop screen rotation."""
    global CURRENT_SCREEN_ORIENTATION
    allowed = {'landscape': 'normal', 'portrait-left': 'left', 'portrait-right': 'right'}
    if orientation is not None and orientation not in allowed:
        raise ValueError('Kies landscape, portrait linksom of portrait rechtsom.')
    if os.name != 'posix' or not shutil.which('xrandr'):
        raise RuntimeError('Schermstand is alleen beschikbaar op de NUC.')
    env = desktop_environment()
    query = subprocess.run(['xrandr', '--query'], env=env, capture_output=True,
                           text=True, timeout=5, check=True)
    connected = [line for line in query.stdout.splitlines() if ' connected' in line]
    if not connected:
        raise RuntimeError('Er is geen aangesloten NUC-scherm gevonden.')
    line = next((item for item in connected if ' connected primary ' in item), connected[0])
    output = line.split()[0]
    if not output or any(char not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._' for char in output):
        raise RuntimeError('De schermnaam van de NUC is ongeldig.')
    head = line.partition('(')[0].split()
    rotation = next((value for value in ('left', 'right', 'inverted') if value in head), 'normal')
    current = next((key for key, value in allowed.items() if value == rotation), 'landscape')
    if orientation is not None:
        rotation = allowed[orientation]
        config = Path.home() / '.config' / 'oche-display.sh'
        config.parent.mkdir(parents=True, exist_ok=True)
        content = f'''#!/usr/bin/env bash
set -u
OUTPUT={output}
xrandr --output "$OUTPUT" --rotate {rotation}
if command -v xinput >/dev/null 2>&1; then
  while read -r device_id; do
    [ -z "$device_id" ] || xinput map-to-output "$device_id" "$OUTPUT" || true
  done < <(xinput list --short | sed -n 's/.*id=\\([0-9][0-9]*\\).*\\[slave  pointer.*/\\1/p')
fi
'''
        temporary = config.with_suffix('.next')
        temporary.write_text(content, encoding='utf-8')
        temporary.chmod(0o755)
        temporary.replace(config)
        result = subprocess.run(['/bin/bash', str(config)], env=env, capture_output=True,
                                text=True, timeout=10)
        if result.returncode:
            raise RuntimeError('De NUC kon de gekozen schermstand niet toepassen.')
        current = orientation
    CURRENT_SCREEN_ORIENTATION = current
    labels = {'landscape': 'Landscape', 'portrait-left': 'Portrait linksom',
              'portrait-right': 'Portrait rechtsom'}
    return {'orientation': current, 'label': labels[current], 'output': output}


def mouse_orientation():
    """Read the persisted xrandr rotation without querying xrandr for every drag event."""
    if CURRENT_SCREEN_ORIENTATION in ('landscape', 'portrait-left', 'portrait-right'):
        return CURRENT_SCREEN_ORIENTATION
    config = Path.home() / '.config' / 'oche-display.sh'
    try:
        content = config.read_text(encoding='utf-8')
    except OSError:
        return 'landscape'
    for orientation, rotation in (('portrait-left', 'left'), ('portrait-right', 'right')):
        if f'--rotate {rotation}' in content:
            return orientation
    return 'landscape'


def kiosk_status(root):
    if root == Path('/usr/lib/dartsapp'):
        state_roots = sorted(Path('/var/lib/dartsapp').glob('kiosk-*'))
        kiosk = bool(state_roots) and any(not (state / '.windowed-mode').exists() for state in state_roots)
        return {'kiosk': kiosk, 'message': 'Kioskmodus actief.' if kiosk
                else 'Muisbediening met bureaublad actief.'}
    return {'kiosk': not (root / '.windowed-mode').exists(),
            'message': 'Kioskmodus actief.' if not (root / '.windowed-mode').exists()
            else 'Muisbediening met bureaublad actief.'}


def switch_kiosk(root, kiosk):
    if root == Path('/usr/lib/dartsapp'):
        system_control('kiosk' if kiosk else 'windowed')
        return {'kiosk': kiosk, 'message': 'Kioskmodus wordt gestart.' if kiosk
                else 'Kioskmodus wordt verlaten; de browser opent opnieuw met muisbediening.'}
    helper = root / 'kiosk-control.py'
    if not helper.is_file(): helper = root / 'dist' / 'kiosk-control.py'
    if os.name != 'posix' or not helper.is_file():
        raise RuntimeError('Kioskbediening is nog niet ingesteld op deze NUC.')
    env = desktop_environment()
    subprocess.Popen([sys.executable, str(helper), 'kiosk' if kiosk else 'windowed'],
                     env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    return {'kiosk': kiosk, 'message': 'Kioskmodus wordt gestart.' if kiosk
            else 'Kioskmodus wordt verlaten; de browser opent opnieuw met muisbediening.'}


def open_kiosk(root):
    """Open only our local launcher, or raise its existing Chrome window."""
    if root == Path('/usr/lib/dartsapp'):
        system_control('kiosk-open')
        return 'De app wordt geopend op de NUC.'
    launcher = root / 'start-kiosk.sh'
    if os.name != 'posix' or not launcher.is_file():
        raise RuntimeError('Deze knop werkt alleen op de NUC.')
    env = desktop_environment()
    if not shutil.which('xdotool'):
        raise RuntimeError('Het hulpmiddel om het NUC-scherm te openen ontbreekt.')
    profile = '--user-data-dir=' + str(root / 'browser-profile')
    for proc in Path('/proc').glob('[0-9]*'):
        try:
            # Chrome may rewrite argv into one space-separated process title.
            command = ' ' + (proc / 'cmdline').read_bytes().decode().replace('\0', ' ').strip() + ' '
        except (OSError, UnicodeError):
            continue
        if ' ' + profile + ' ' not in command or ' --type=' in command:
            continue
        windows = subprocess.run(['xdotool', 'search', '--onlyvisible', '--pid', proc.name],
                                 env=env, capture_output=True, text=True, timeout=3)
        for window in windows.stdout.splitlines():
            if window.isdecimal():
                subprocess.run(['xdotool', 'windowactivate', '--sync', window],
                               env=env, capture_output=True, timeout=3, check=True)
                return 'De app staat weer op het NUC-scherm.'
    child = subprocess.Popen(['/bin/bash', str(launcher)], env=env,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
    time.sleep(.4)
    if child.poll() not in (None, 0):
        raise RuntimeError('De app kon niet starten. Controleer het NUC-scherm.')
    return 'De app wordt geopend op de NUC.'


def control_mouse(incoming):
    """Execute one bounded pointer action; never accept arbitrary keys or commands."""
    if not isinstance(incoming, dict):
        raise ValueError('Ongeldige muisopdracht.')
    action = incoming.get('action')
    executable = shutil.which('xdotool')
    if not executable:
        raise RuntimeError('Muisbediening is niet op deze NUC geïnstalleerd.')
    if action == 'move' and set(incoming) == {'action', 'dx', 'dy'}:
        dx, dy = incoming['dx'], incoming['dy']
        if type(dx) is not int or type(dy) is not int or not -240 <= dx <= 240 or not -240 <= dy <= 240:
            raise ValueError('Ongeldige muisbeweging.')
        orientation = mouse_orientation()
        if orientation == 'portrait-left':
            dx, dy = -dy, dx
        elif orientation == 'portrait-right':
            dx, dy = dy, -dx
        command = [executable, 'mousemove_relative', '--sync', '--', str(dx), str(dy)]
    elif action == 'click' and set(incoming) == {'action', 'button'}:
        button = incoming['button']
        if button not in ('left', 'double', 'right'):
            raise ValueError('Ongeldige muisknop.')
        command = [executable, 'click']
        if button == 'double': command += ['--repeat', '2', '--delay', '110']
        command += ['3' if button == 'right' else '1']
    elif action == 'scroll' and set(incoming) == {'action', 'amount'}:
        amount = incoming['amount']
        if type(amount) is not int or amount == 0 or not -8 <= amount <= 8:
            raise ValueError('Ongeldige scrollbeweging.')
        command = [executable, 'click', '--repeat', str(abs(amount)), '--delay', '35',
                   '4' if amount < 0 else '5']
    else:
        raise ValueError('Ongeldige muisopdracht.')
    subprocess.run(command, env=desktop_environment(), stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=3, check=True)
    return {'ok': True}


def serve(host='0.0.0.0', port=8765, data_file=None):
    from autodarts_bridge import AutoDartsBridge
    root = Path(__file__).parent
    version_file = root / '.version'
    running_version = version_file.read_text().strip() if version_file.exists() else ''
    if root == Path('/usr/lib/dartsapp') and not Path('/etc/systemd/system/dartsapp.service.d/desktop-control.conf').is_file():
        try: (Path('/var/lib/dartsapp') / 'update.request').touch()
        except OSError: pass
    path = Path(data_file) if data_file else root / 'match.json'
    roster_path = path.with_name(path.stem + '-players.json')
    roster = json.loads(roster_path.read_text(encoding='utf-8')) if roster_path.exists() else []
    mobile_roster_path = path.with_name(path.stem + '-mobile-players.json')
    mobile_roster = json.loads(mobile_roster_path.read_text(encoding='utf-8')) if mobile_roster_path.exists() else []
    display_path = path.with_name(path.stem + '-display.json')
    display = json.loads(display_path.read_text(encoding='utf-8')) if display_path.exists() else {'inputCollapsed': False}
    venue_path = path.with_name('venue.json')
    try:
        venue = clean_venue({**DEFAULT_VENUE, **json.loads(venue_path.read_text(encoding='utf-8'))}) if venue_path.exists() else dict(DEFAULT_VENUE)
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        venue = dict(DEFAULT_VENUE)
    lock = Lock()
    current = {'revision': 0, 'match': None}
    draft = {'value': None, 'time': 0}
    sequences = {}
    bot_lease = {'revision': -1, 'owner': '', 'until': 0}
    shared_setup = {'version': 0, 'value': None}
    control = {'owner': None, 'epoch': 0}
    online = {'status':'stopped','url':'','error':'','relay':None,'tunnel':None}
    online_local = {'active':False,'ready':False,'role':None,'code':'','base':'','key':'','remoteRevision':0}
    online_path = path.with_name(path.stem + '-online.json')
    try:
        saved_online = json.loads(online_path.read_text(encoding='utf-8'))
        if (saved_online.get('active') is True and type(saved_online.get('role')) is int and 0 <= saved_online['role'] <= 3
                and re.fullmatch(r'[A-Z2-9]{6}', saved_online.get('code', ''))
                and re.fullmatch(r'https://(?:[a-z0-9-]+\.trycloudflare\.com|180-hitters-online\.180-hitters-online\.workers\.dev)', saved_online.get('base', ''))
                and isinstance(saved_online.get('key'), str) and 20 <= len(saved_online['key']) <= 100):
            online_local.update({key: saved_online[key] for key in online_local if key in saved_online})
    except (OSError, ValueError, TypeError): pass

    storage = {'checked': 0, 'free': STORAGE_RESERVE * 2}
    backups = path.with_name(path.stem + '-backups')
    library = MatchLibrary(path.with_name(path.stem + '-games'))
    try: prune_backups(backups)
    except OSError: pass  # Cleanup failure must not prevent playing.

    def stop_online():
        for name in ('tunnel','relay'):
            process=online.get(name)
            if process and process.poll() is None:
                process.terminate()
                try: process.wait(timeout=5)
                except subprocess.TimeoutExpired: process.kill()
            online[name]=None
        online.update(status='stopped',url='',error='')

    def start_online():
        if online['status'] in ('starting','ready'): return
        online.update(status='starting',url='',error='')
        def worker():
            try:
                binary=path.parent / ('cloudflared.exe' if os.name=='nt' else 'cloudflared')
                if not binary.is_file():
                    url='https://github.com/cloudflare/cloudflared/releases/latest/download/'+('cloudflared-windows-amd64.exe' if os.name=='nt' else 'cloudflared-linux-amd64')
                    temporary=binary.with_suffix(binary.suffix+'.tmp');total=0
                    with urlopen(Request(url,headers={'User-Agent':'180-Hitters'}),timeout=30) as source, temporary.open('wb') as target:
                        while True:
                            chunk=source.read(65536)
                            if not chunk:break
                            total+=len(chunk)
                            if total>100*1024*1024:raise RuntimeError('Cloudflared-download is onverwacht groot.')
                            target.write(chunk)
                    if total<5*1024*1024:raise RuntimeError('Cloudflared-download is onvolledig.')
                    temporary.replace(binary)
                    if os.name!='nt':binary.chmod(0o755)
                online['relay']=subprocess.Popen([sys.executable,str(root/'online-relay.py'),'--host','127.0.0.1','--port','8790'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                for _ in range(30):
                    try:
                        with urlopen('http://127.0.0.1:8790/health',timeout=1):break
                    except (URLError,OSError):time.sleep(.2)
                else:raise RuntimeError('Online relay kon niet starten.')
                online['tunnel']=subprocess.Popen([str(binary),'tunnel','--no-autoupdate','--protocol','http2','--edge-ip-version','4','--url','http://127.0.0.1:8790'],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1)
                deadline=time.time()+45
                while time.time()<deadline:
                    line=online['tunnel'].stdout.readline()
                    found=re.search(r'https://[a-z0-9-]+\.trycloudflare\.com',line or '')
                    if found:
                        public_url=found.group(0)
                        # cloudflared prints the hostname before DNS is always
                        # reachable. Do not offer an invitation that still fails.
                        for _ in range(40):
                            if online['tunnel'].poll() is not None: break
                            try:
                                with urlopen(public_url+'/health',timeout=3) as response:
                                    if response.status==200:
                                        online.update(status='ready',url=public_url);return
                            except (URLError,OSError): time.sleep(.5)
                        raise RuntimeError('De uitnodigingslink werd niet bereikbaar. Controleer de internetverbinding en probeer opnieuw.')
                    if online['tunnel'].poll() is not None:break
                raise RuntimeError('Tijdelijke internettunnel gaf geen adres terug.')
            except Exception as error:
                for name in ('tunnel','relay'):
                    process=online.get(name)
                    if process and process.poll() is None:process.terminate()
                    online[name]=None
                online.update(status='error',error=str(error)[:300],url='')
        Thread(target=worker,daemon=True).start()

    def durable_json(target, value):
        temporary = target.with_suffix('.tmp')
        with temporary.open('w', encoding='utf-8') as handle:
            json.dump(value, handle, ensure_ascii=False, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(target)
        if os.name != 'nt':
            fd = os.open(str(target.parent), os.O_RDONLY)
            try: os.fsync(fd)
            finally: os.close(fd)

    def archive_match(match, pending=None):
        """Store one complete match before it is replaced; caller holds lock."""
        if not match: return None
        library.record(match, pending)
        backups.mkdir(parents=True, exist_ok=True)
        backup_id = uuid.uuid4().hex
        durable_json(backups / (backup_id + '.json'), {
            'time': time.time(), 'match': match, 'draft': pending})
        prune_backups(backups)
        return backup_id

    def transfer_match(incoming):
        match = incoming.get('match')
        if not isinstance(match, dict) or not isinstance(match.get('undo'), list):
            raise ValueError('Ongeldige partij')
        repair_match_symbols(match)
        if library.is_deleted(library.identity(match)): raise ValueError('Deze partij is verwijderd.')
        state = match.get('state')
        if not isinstance(state, dict) or state.get('version') != 2 or state.get('game') not in ('x01','cricket','tactics','gotcha','bobs27','tenlives','fourinarow','scram','killer','bull41','twentyone','seabattle','golf','shanghai','vaultcracker','lastorders'):
            raise ValueError('Ongeldig spel')
        players = state.get('players')
        if not isinstance(players, list) or not 1 <= len(players) <= 4 or any(not isinstance(p, dict) or not isinstance(p.get('name'), str) for p in players):
            raise ValueError('Ongeldige spelers')
        if not isinstance(state.get('history'), list) or not isinstance(match.get('future', []), list):
            raise ValueError('Ongeldige geschiedenis')
        pending = incoming.get('draft')
        if pending is not None:
            hits, entry = pending.get('hits', []), pending.get('entry', '')
            if not isinstance(entry, str) or len(entry) > 3 or any(c not in '0123456789' for c in entry) or not isinstance(hits, list) or len(hits) > 3 or (entry and hits):
                raise ValueError('Ongeldige invoer')
            for hit in hits:
                if type(hit.get('number')) is not int or hit['number'] not in [0,*range(1,21),25] or type(hit.get('mult')) is not int or hit['mult'] not in (1,2,3) or (hit['number']==25 and hit['mult']==3):
                    raise ValueError('Ongeldige pijl')
            pending = {'owner':'transferred-turn','hits':hits,'entry':entry}
        json.dumps(match, allow_nan=False)
        return match, pending
    kiosk_lock = Lock()
    last_kiosk = 0
    if path.exists():
        current = json.loads(path.read_text(encoding='utf-8'))
        if repair_match_symbols(current.get('match')):
            backup = path.with_name(path.stem + '-before-symbol-repair.json')
            if not backup.exists(): durable_json(backup, json.loads(path.read_text(encoding='utf-8')))
            old_revision = current['revision']; current['revision'] += 1
            if (current.get('cameraDraft') or {}).get('revision') == old_revision:
                current['cameraDraft']['revision'] = current['revision']
            durable_json(path, current)
        if current.get('cameraDraft', {}).get('revision') == current['revision']:
            draft.update(value=current['cameraDraft'], time=time.monotonic())
        restored = (current.get('match') or {}).get('editTurn') or {}
        if restored.get('hits'):
            draft.update(value={'owner': 'restored-turn', 'hits': restored['hits'], 'revision': current['revision']}, time=time.monotonic())

    # Import earlier recovery copies without replacing a newer library entry.
    for file in backups.glob('*.json'):
        try:
            saved = json.loads(file.read_text(encoding='utf-8'))
            library.record(saved['match'], saved.get('draft'), saved['time'])
        except (OSError, ValueError, KeyError, TypeError): pass
    if current.get('match'):
        try:
            saved = library.get(library.identity(current['match']))
            if saved['match'] == current['match'] and saved.get('draft'):
                draft.update(value={**saved['draft'], 'revision': current['revision']}, time=time.monotonic())
            else: library.record(current['match'], draft['value'])
        except (OSError, ValueError, TypeError): library.record(current['match'], draft['value'])

    camera = AutoDartsBridge(lock, path.with_name('camera-observations'),
                            os.environ.get('DARTS_AUTODARTS_URL', 'http://127.0.0.1:3180'))
    camera_settings = path.with_name('camera-settings.json')
    try:
        saved_camera = json.loads(camera_settings.read_text())
        camera.recording = saved_camera.get('recording') is True
        camera.enabled = saved_camera.get('enabled') is True
    except (OSError, ValueError): pass
    def camera_context(allow_draft=False):
        match = current.get('match') or {}
        value = draft['value'] or {}
        reason = ''
        same_visit = False
        if shared_setup['value'] is not None:
            reason = 'Camera aan; wacht op het starten van de partij.'
        elif online_local['active'] and not online_local['ready']:
            reason = 'Online dartbaan: wacht tot alle spelers aanwezig zijn.'
        elif online_local['active'] and match.get('state', {}).get('active') != online_local['role']:
            reason = 'Online dartbaan: wacht op de beurt van de tegenstander.'
        elif match.get('state', {}).get('phase') != 'playing':
            reason = 'Camera aan; wacht op de volgende leg of partij.'
        elif match.get('state', {}).get('players', [{}])[match.get('state', {}).get('active', 0)].get('bot'):
            reason = 'Camera aan; de BOT gooit. Detectie hervat bij de volgende speler.'
        elif match.get('future') or match.get('editTurn') or match.get('pendingTurns'):
            reason = 'Camera aan; rond de correctie af en ga naar de laatste stand.'
        elif value.get('entry') or value.get('hits'):
            latest = camera.latest or {}
            same_visit = bool(allow_draft and not value.get('entry') and value.get('hits')
                              and latest.get('numThrows') == len(value['hits'])
                              and latest.get('numThrows') == len(latest.get('throws', [])))
            if not same_visit:
                reason = 'Camera aan; bevestig of wis de handmatige beurtinvoer.'
        return reason, same_visit

    def follow_camera(allow_draft=False):
        reason, same_visit = camera_context(allow_draft)
        camera.follow(current['revision'], reason, continue_visit=same_visit)

    camera.resume_blocker = lambda: camera_context()[0]

    follow_camera()
    camera.start()

    class Handler(SimpleHTTPRequestHandler):
        extensions_map = {**SimpleHTTPRequestHandler.extensions_map,
                          '.apk': 'application/vnd.android.package-archive'}
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(root / 'dist'), **kwargs)

        def end_headers(self):
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            super().end_headers()

        def log_request(self, code='-', size='-'):
            # Polls happen several times each second on every connected phone.
            # Successful polls and expected conflicts do not need journal entries.
            if isinstance(code, int) and code >= 500:
                super().log_request(code, size)

        def reply(self, status, value):
            body = json.dumps(value, allow_nan=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def may_edit(self, incoming):
            # Called under the same lock as the mutation: takeover invalidates
            # queued requests, even if they were sent before the handover.
            ticket = incoming.get('_controller')
            if ticket is None and self.client_address[0] in ('127.0.0.1', '::1') and self.headers.get('X-Darts-Transport') != 'bluetooth':
                return True  # The physical NUC screen remains usable.
            if isinstance(ticket, dict) and control['owner'] is not None and ticket.get('id') == control['owner'] and ticket.get('epoch') == control['epoch']:
                return True
            self.reply(423, {'error': 'Deze telefoon kijkt mee. Kies Bediening overnemen.', 'control': dict(control)})
            return False

        def bot_ticket_valid(self, incoming):
            owner = incoming.get('_bot')
            if owner is None: return True
            if bot_lease['revision'] == current['revision'] and bot_lease['owner'] == owner and bot_lease['until'] > time.monotonic():
                return True
            self.reply(409, current)
            return False

        def do_GET(self):
            route = urlsplit(self.path).path
            if route == '/api/autodarts/update/status':
                try:return self.reply(200, system_control('autodarts-status'))
                except (RuntimeError,OSError,subprocess.SubprocessError) as error:
                    return self.reply(503, {'available':False,'error':str(error)})
            if route == '/api/autoscoring':
                with lock:
                    return self.reply(200, camera.status())
            if route == '/api/autoscoring/calibration':
                try:
                    return self.reply(200, camera.read_calibration())
                except (OSError, ValueError, URLError) as error:
                    return self.reply(503, {'error': 'Bordkalibratie kon niet worden gelezen: ' + str(error)})
            if route in ('/api/camera/status', '/api/camera/frame/0', '/api/camera/frame/2', '/api/camera/frame/4'):
                return self.camera_proxy(route.removeprefix('/api/camera'))
            if route == '/api/desktop-installation':
                marker = root / '.desktop-platform'
                platform = marker.read_text().strip() if marker.exists() else ''
                version_file = root / '.version'
                return self.reply(200, {'platform': platform if platform in ('windows', 'linux') else None,
                                       'version': running_version,
                                       'runningVersion': running_version,
                                       'installedVersion': version_file.read_text().strip() if version_file.exists() else '',
                                       'nativeUpdate': (root / 'nuc-update.py').is_file() and (
                                           (root == Path('/usr/lib/dartsapp') and Path('/lib/systemd/system/dartsapp-update.path').is_file()) or
                                           (root == Path.home() / '.local/share/oche-darts' and (Path.home() / '.config/systemd/user/oche-darts-update.service').is_file()))})
            if route == '/api/network/control':
                try:
                    self.reply(200, network_control('status'))
                except (RuntimeError, OSError, subprocess.SubprocessError) as error:
                    message = str(error) if isinstance(error, RuntimeError) else 'Netwerkbeheer is tijdelijk niet beschikbaar.'
                    self.reply(503, {'error': message})
            elif route == '/api/system/status':
                if self.client_address[0] not in ('127.0.0.1', '::1') and self.headers.get('X-Darts-Control') != CONTROL_TOKEN:
                    self.reply(403, {'error': 'Alleen beschikbaar vanuit de Android-app.'})
                else:
                    try:
                        self.reply(200, system_control('status'))
                    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
                        self.reply(503, {'error': str(error)})
            elif route == '/api/kiosk/status':
                if self.client_address[0] not in ('127.0.0.1', '::1') and self.headers.get('X-Darts-Control') != CONTROL_TOKEN:
                    self.reply(403, {'error': 'Alleen beschikbaar op de NUC of vanuit de gekoppelde app.'})
                else:
                    self.reply(200, kiosk_status(root))
            elif route == '/api/display/orientation':
                if self.client_address[0] not in ('127.0.0.1', '::1') and self.headers.get('X-Darts-Control') != CONTROL_TOKEN:
                    self.reply(403, {'error': 'Schermstand kan alleen op de NUC worden ingesteld.'})
                else:
                    try:
                        self.reply(200, screen_orientation())
                    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
                        self.reply(503, {'error': str(error)})
            elif route == '/api/update/status':
                if self.client_address[0] not in ('127.0.0.1', '::1') and self.headers.get('X-Darts-Control') != CONTROL_TOKEN:
                    self.reply(403, {'error': 'Alleen beschikbaar op de NUC of vanuit de gekoppelde app.'})
                else:
                    status_path = root / 'update-status.json'
                    value = json.loads(status_path.read_text(encoding='utf-8')) if status_path.exists() else {
                        'state': 'idle', 'version': (root / '.version').read_text().strip() if (root / '.version').exists() else 'onbekend',
                        'message': 'Nog niet op updates gecontroleerd.'}
                    self.reply(200, value)
            elif route == '/api/display':
                with lock:
                    self.reply(200, display)
            elif route == '/api/venue':
                with lock:
                    value = dict(venue)
                    # Large background photos are unnecessary on the phone over
                    # Bluetooth; the small logo and all textual branding still sync.
                    if self.headers.get('X-Darts-Transport') == 'bluetooth':
                        value.update(backgroundData='')
                    self.reply(200, value)
            elif route == '/api/setup':
                with lock:
                    self.reply(200, {**shared_setup, 'revision': current['revision']})
            elif route == '/api/matches':
                with lock:
                    self.reply(200, {'matches': library.items(current.get('match')), 'canDelete': True, 'revision': current['revision']})
            elif route.startswith('/api/matches/'):
                with lock:
                    try: self.reply(200, library.get(route.rsplit('/', 1)[-1]))
                    except FileNotFoundError: self.reply(404, {'error': 'Partij niet gevonden.'})
                    except (OSError, ValueError): self.reply(400, {'error': 'Deze partij kan niet worden geopend.'})
            elif route == '/api/match-backups':
                with lock:
                    items = []
                    for file in sorted(backups.glob('*.json'), reverse=True):
                        try:
                            saved = json.loads(file.read_text(encoding='utf-8'))
                            state = saved['match']['state']
                            if library.is_deleted(library.identity(saved['match'])): continue
                            items.append({'id': file.stem, 'time': saved['time'], 'game': state.get('game'),
                                          'players': [p['name'] for p in state['players']], 'leg': state.get('leg')})
                        except (OSError, ValueError, KeyError, TypeError): continue
                    self.reply(200, {'backups': items})
            elif route.startswith('/api/match-backups/'):
                backup_id = route.rsplit('/', 1)[-1]
                if len(backup_id) != 32 or any(c not in '0123456789abcdef' for c in backup_id):
                    self.reply(400, {'error': 'Ongeldige opgeslagen partij.'})
                else:
                    with lock:
                        backup_file = backups / (backup_id + '.json')
                        if not backup_file.is_file():
                            self.reply(404, {'error': 'Opgeslagen partij niet gevonden.'})
                        else:
                            try:
                                saved = json.loads(backup_file.read_text(encoding='utf-8'))
                                match, _ = transfer_match(saved)
                                self.reply(200, {'time': saved['time'], 'match': match})
                            except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
                                self.reply(400, {'error': 'Opgeslagen partij is beschadigd.'})
            elif route == '/api/players':
                with lock:
                    combined = list(roster)
                    combined.extend(name for name in mobile_roster
                                    if not any(existing.casefold() == name.casefold() for existing in combined))
                    self.reply(200, {'players': combined, 'venuePlayers': roster,
                                     'mobilePlayers': mobile_roster})
            elif route == '/api/state':
                with lock:
                    if time.monotonic()-storage['checked'] > 60:
                        storage.update(checked=time.monotonic(), free=shutil.disk_usage(path.parent).free)
                    value = {'revision': current['revision']} if self.headers.get('X-Darts-Revision') == str(current['revision']) else current
                    if storage['free'] < STORAGE_RESERVE * 2:
                        value = {**value, 'storageWarning': 'Weinig vrije opslag op de NUC; maak ruimte vrij.'}
                    self.reply(200, {**value, 'control': dict(control), 'draft': draft['value'] if (draft['value'] or {}).get('owner') == 'camera' or time.monotonic()-draft['time'] < 180 else None})
            elif route == '/api/network':
                addresses = set()
                try:
                    result = subprocess.run(['hostname', '-I'], capture_output=True, text=True, timeout=2)
                    addresses.update(a for a in result.stdout.split() if ':' not in a and not a.startswith('127.'))
                except (OSError, subprocess.SubprocessError):
                    try:
                        addresses.update(socket.gethostbyname_ex(socket.gethostname())[2])
                    except OSError:
                        pass
                self.reply(200, {'urls': [f'http://{a}:{port}' for a in sorted(addresses)]})
            elif route == '/api/online/tunnel':
                self.reply(200, {key:online[key] for key in ('status','url','error')})
            elif route == '/api/online/local':
                self.reply(200, dict(online_local))
            elif route.startswith('/api/'):
                self.reply(404, {'error': 'Onbekend verzoek'})
            else:
                super().do_GET()

        def camera_proxy(self, route, method='GET'):
            try:
                request = Request('http://127.0.0.1:8766'+route, method=method)
                with urlopen(request, timeout=3) as response:
                    body = response.read(2_000_000)
                    self.send_response(200)
                    self.send_header('Content-Type', response.headers.get('Content-Type', 'application/json'))
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
            except HTTPError as error:
                self.reply(error.code, {'error': 'Camera-test is nog bezig. Stop eerst de lopende test.'})
            except (URLError, TimeoutError, OSError):
                self.reply(503, {'error': 'Camera-test is niet beschikbaar op deze machine.'})

        def do_POST(self):
            nonlocal last_kiosk
            if self.path in ('/api/camera/start', '/api/camera/stop', '/api/camera/retry') + tuple(f'/api/camera/{kind}/{i}' for kind in ('miss', 'undo-miss') for i in (1, 2, 3)):
                origin = self.headers.get('Origin')
                if origin and urlsplit(origin).netloc != self.headers.get('Host'):
                    return self.reply(403, {'error': 'Ongeldige herkomst'})
                if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                    return self.reply(415, {'error': 'JSON nodig'})
                try: length = int(self.headers.get('Content-Length', '0'))
                except ValueError: return self.reply(400, {'error':'Ongeldige lengte'})
                if not 0 <= length <= 256: return self.reply(413, {'error':'Verzoek te groot'})
                self.rfile.read(length)
                return self.camera_proxy(self.path.removeprefix('/api/camera'), 'POST')
            if self.path not in ('/api/autodarts/update', '/api/bot/claim', '/api/autoscoring', '/api/autoscoring/reset', '/api/autoscoring/calibrate', '/api/autoscoring/apply', '/api/match-transfer', '/api/match-restore', '/api/match/discard', '/api/matches/delete', '/api/matches/resume', '/api/controller', '/api/setup', '/api/display', '/api/display/orientation', '/api/venue', '/api/state', '/api/draft', '/api/players', '/api/mobile-players', '/api/kiosk/open', '/api/kiosk/mode', '/api/mouse', '/api/network/switch', '/api/network/add', '/api/system/action', '/api/update/check', '/api/online/tunnel', '/api/online/local', '/api/online/relay'):
                return self.reply(404, {'error': 'Onbekend verzoek'})
            origin = self.headers.get('Origin')
            if origin and urlsplit(origin).netloc != self.headers.get('Host'):
                return self.reply(403, {'error': 'Ongeldige herkomst'})
            if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                return self.reply(415, {'error': 'JSON nodig'})
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 10000000:
                    return self.reply(413, {'error': 'Partij te groot'})
                incoming = json.loads(self.rfile.read(length))
                if self.path == '/api/online/relay':
                    # Paired Bluetooth controllers use the NUC's internet. This
                    # forwards only the fixed 180 Hitters relay, never arbitrary URLs.
                    if self.client_address[0] not in ('127.0.0.1','::1') and self.headers.get('X-Darts-Control') != CONTROL_TOKEN:
                        return self.reply(403, {'error':'Koppel eerst met de NUC.'})
                    relay_path, method = incoming.get('path',''), incoming.get('method','GET')
                    if not re.fullmatch(r'/(?:lobby|rooms(?:/[A-Z2-9]{6}(?:/(?:join|leave|starter|draft|state|close|reveal|rematch|next-leg|finish))?)?)(?:\?key=[A-Za-z0-9_%.-]+)?', relay_path) or method not in ('GET','POST'):
                        raise ValueError()
                    body = incoming.get('body')
                    if method == 'POST' and not isinstance(body,dict): raise ValueError()
                    request = Request('https://180-hitters-online.180-hitters-online.workers.dev'+relay_path,
                                      data=json.dumps(body).encode() if method == 'POST' else None,
                                      headers={'Content-Type':'application/json','X-Club-Token':str(incoming.get('token',''))},method=method)
                    try:
                        with urlopen(request,timeout=8) as response:
                            return self.reply(response.status,json.loads(response.read(2000001)))
                    except HTTPError as error:
                        return self.reply(error.code,json.loads(error.read(2000001)))
                    except (URLError,TimeoutError):
                        return self.reply(502,{'error':'De NUC kan de online dartbaan niet bereiken. Controleer de internetverbinding van de NUC.'})
                if self.path == '/api/online/tunnel':
                    if self.client_address[0] not in ('127.0.0.1','::1') and self.headers.get('X-Darts-Control') != CONTROL_TOKEN:
                        return self.reply(403, {'error':'Online hosten kan alleen vanaf de NUC of gekoppelde app.'})
                    action=incoming.get('action')
                    if action=='start':start_online()
                    elif action=='stop':stop_online()
                    else:raise ValueError()
                    return self.reply(202 if action=='start' else 200,{key:online[key] for key in ('status','url','error')})
                if self.path == '/api/online/local':
                    active=incoming.get('active');ready=incoming.get('ready',False);role=incoming.get('role');code=incoming.get('code','');base=incoming.get('base','');key=incoming.get('key','');remote_revision=incoming.get('remoteRevision',0)
                    if type(active) is not bool or type(ready) is not bool or (active and (type(role) is not int or not 0<=role<=3)) or not isinstance(code,str) or len(code)>12 or not isinstance(key,str) or len(key)>100 or type(remote_revision) is not int:raise ValueError()
                    allowed_base = re.fullmatch(r'https://(?:[a-z0-9-]+\.trycloudflare\.com|180-hitters-online\.180-hitters-online\.workers\.dev)', base)
                    if active and (not allowed_base or not re.fullmatch(r'[A-Z2-9]{6}',code) or len(key)<20):raise ValueError()
                    with lock:
                        online_local.update(active=active,ready=ready if active else False,role=role if active else None,code=code if active else '',base=base if active else '',key=key if active else '',remoteRevision=remote_revision if active else 0)
                        durable_json(online_path, dict(online_local))
                        follow_camera()
                    return self.reply(200,dict(online_local))
                if self.path == '/api/matches/delete':
                    with lock:
                        if not self.may_edit(incoming): return
                        game_ids = library.validate_ids(incoming.get('ids'))
                        clears_current = library.identity(current.get('match')) in game_ids
                        if clears_current:
                            if incoming.get('revision') != current['revision']:
                                return self.reply(409, {'error': 'De huidige partij is gewijzigd. Vernieuw de lijst en bevestig opnieuw.'})
                            if online_local['active']:
                                return self.reply(409, {'error': 'Verlaat eerst de online dartbaan voordat je de huidige partij verwijdert.'})
                            updated = {**current, 'revision': current['revision'] + 1, 'match': None, 'cameraDraft': {}}
                            durable_json(path, updated); current.update(updated)
                            draft.update(value=None, time=time.monotonic()); sequences.clear()
                            shared_setup.update(version=shared_setup['version'] + 1, value=None)
                            follow_camera()
                        deleted = library.delete(game_ids)
                        for file in backups.glob('*.json'):
                            if not re.fullmatch('[a-f0-9]{32}', file.stem) or file.is_symlink(): continue
                            try:
                                saved = json.loads(file.read_text(encoding='utf-8'))
                                if library.identity(saved.get('match')) in game_ids: file.unlink()
                            except (OSError, ValueError, TypeError): pass
                        result = {'deleted': deleted, 'matches': library.items(current.get('match')),
                                  'canDelete': True, 'revision': current['revision'], 'clearedCurrent': clears_current}
                        if clears_current: result['state'] = {**current, 'draft': None, 'control': dict(control)}
                        return self.reply(200, result)
                if self.path == '/api/match/discard':
                    with lock:
                        if not self.may_edit(incoming): return
                        library.record(current.get('match'), draft['value'])
                        updated = {**current, 'revision': current['revision'] + 1, 'match': None, 'cameraDraft': {}}
                        durable_json(path, updated); current.update(updated)
                        draft.update(value=None, time=time.monotonic()); sequences.clear()
                        shared_setup.update(version=shared_setup['version']+1, value=None)
                        follow_camera()
                        return self.reply(200, current)
                if self.path == '/api/matches/resume':
                    with lock:
                        if not self.may_edit(incoming): return
                        if incoming.get('revision') != current['revision']:
                            return self.reply(409, {'error': 'De partij is gewijzigd. Open de lijst opnieuw.'})
                        try: source = library.get(incoming.get('id'))
                        except FileNotFoundError: return self.reply(404, {'error': 'Partij niet gevonden.'})
                        match, pending = transfer_match(source)
                        if match['state'].get('phase') == 'won':
                            return self.reply(400, {'error': 'Deze partij is afgerond. Je kunt het rapport bekijken.'})
                        if match['state'].get('seaFog') and not online_local['active']:
                            return self.reply(409, {'error': 'Deze Zeeslag-partij hoort bij een online dartbaan. Open de actieve dartbaan om verder te spelen; het rapport blijft beschikbaar.'})
                        same_game = library.identity(current.get('match')) == incoming.get('id')
                        if online_local['active'] and not same_game:
                            return self.reply(409, {'error': 'Verlaat eerst de online dartbaan om een andere partij te openen.'})
                        if same_game:
                            return self.reply(200, {**current, 'draft': draft['value']})
                        library.record(current.get('match'), draft['value'])
                        updated = {**current, 'revision': current['revision'] + 1, 'match': match, 'cameraDraft': {}}
                        pending = {**pending, 'revision': updated['revision']} if pending else None
                        library.record(match, pending)
                        durable_json(path, updated); current.update(updated)
                        draft.update(value=pending, time=time.monotonic()); sequences.clear()
                        shared_setup.update(version=shared_setup['version'] + 1, value=None)
                        follow_camera()
                        return self.reply(200, {**current, 'draft': pending})
                if self.path == '/api/autoscoring/calibrate':
                    with lock:
                        if not self.may_edit(incoming): return
                        if incoming.get('emptyBoardConfirmed') is not True:
                            return self.reply(400, {'error': 'Bevestig eerst dat het bord leeg is en de verlichting aan staat.'})
                        if incoming.get('revision') != current['revision']:
                            return self.reply(409, {'error': 'De partij is gewijzigd. Controleer de huidige beurt en probeer opnieuw.'})
                        match = current.get('match') or {}
                        value = draft['value'] or {}
                        if value.get('hits') or value.get('entry') or match.get('editTurn') or match.get('future') or match.get('pendingTurns'):
                            return self.reply(409, {'error': 'Rond eerst de huidige invoer of correctie af. De partij blijft bewaard.'})
                        try:
                            camera.start_calibration(lambda: durable_json(camera_settings, {'recording':camera.recording, 'enabled':False}))
                            return self.reply(202, camera.status())
                        except ValueError as error:
                            return self.reply(409, {'error':str(error)})
                if self.path == '/api/autodarts/update':
                    with lock:
                        if not self.may_edit(incoming):return
                        if incoming.get('mode') not in ('check','install'):raise ValueError()
                        installation=incoming.get('installation','auto')
                        if installation not in ('auto','desktop','headless'):raise ValueError()
                        if incoming['mode']=='install':
                            if incoming.get('revision') != current['revision']:
                                return self.reply(409, {'error':'De partij is gewijzigd. Controleer opnieuw.'})
                            if incoming.get('emptyBoardConfirmed') is not True:
                                return self.reply(409, {'error':'Bevestig eerst dat het bord leeg is.'})
                            if camera.calibration['stage'] in ('starting','calibrating','testing') or camera.startup['stage']=='starting':
                                return self.reply(409, {'error':'Rond eerst de camerastart of kalibratiecontrole af.'})
                            value=draft['value'] or {}
                            if value.get('hits') or value.get('entry') or camera.pending or (camera.latest or {}).get('numThrows',0):
                                return self.reply(409, {'error':'Maak het bord leeg en verwerk eerst de huidige worp.'})
                        try:
                            action='autodarts-check' if incoming['mode']=='check' else 'autodarts-update'
                            if installation!='auto':action+='-'+installation
                            result=system_control(action)
                            if incoming['mode']=='install':
                                camera.configure(False,camera.recording,current['revision'])
                                durable_json(camera_settings, {'recording':camera.recording,'enabled':False})
                                camera.message="AutoDarts wordt bijgewerkt. Controleer daarna de camera's en kies Camera aan."
                            return self.reply(202,result)
                        except (RuntimeError,OSError,subprocess.SubprocessError) as error:
                            return self.reply(503, {'error':str(error)})
                if self.path == '/api/autoscoring/reset':
                    with lock:
                        if not self.may_edit(incoming): return
                        try:
                            camera.reset_detector()
                            return self.reply(200, camera.status())
                        except (OSError, TimeoutError, URLError) as error:
                            return self.reply(503, {'error': 'AutoDarts-reset mislukt: ' + str(error)})
                        except ValueError as error:
                            return self.reply(409, {'error': str(error)})
                if self.path == '/api/mouse':
                    if self.client_address[0] not in ('127.0.0.1', '::1') and self.headers.get('X-Darts-Control') != CONTROL_TOKEN:
                        return self.reply(403, {'error': 'Muisbediening is alleen beschikbaar vanuit de gekoppelde app.'})
                    try:
                        return self.reply(200, control_mouse(incoming))
                    except ValueError as error:
                        return self.reply(400, {'error': str(error)})
                    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
                        return self.reply(503, {'error': str(error) or 'Muisbediening is tijdelijk niet beschikbaar.'})
                if self.path == '/api/autoscoring':
                    with lock:
                        if not self.may_edit(incoming): return
                        enabled, recording = incoming.get('enabled'), incoming.get('recording')
                        if type(enabled) is not bool or type(recording) is not bool: raise ValueError()
                        try:
                            if enabled and system_update_busy():
                                return self.reply(409, {'error':'Wacht tot de AutoDarts-updater klaar is.'})
                            if incoming.get('recover') is True:
                                camera.pause(incoming.get('reason') or 'Camera aan; wacht op een leeg bord.')
                            else:
                                if enabled:
                                    def start_camera_software():
                                        if camera.base != 'http://127.0.0.1:3180':
                                            raise RuntimeError('Geen verbinding met de ingestelde AutoDarts-server.')
                                        system_control('camera-start')
                                    camera.activate(recording, current['revision'], start_camera_software)
                                else:
                                    camera.configure(False, recording, current['revision'])
                            follow_camera(allow_draft=incoming.get('recover') is not True)
                        except (OSError, URLError):
                            return self.reply(503, {'error': 'AutoDarts kon niet uit stand-by starten. Probeer opnieuw.'})
                        except ValueError as error:
                            return self.reply(409, {'error': str(error)})
                        durable_json(camera_settings, {'recording': camera.recording, 'enabled': camera.enabled})
                        reason = incoming.get('reason')
                        if not enabled and isinstance(reason,str): camera.message = reason[:200]
                        return self.reply(200, camera.status())
                if self.path == '/api/autoscoring/apply':
                    with lock:
                        if not self.may_edit(incoming): return
                        token = incoming.get('event')
                        if current.get('cameraReceipt') == token:
                            return self.reply(200, {**current, 'draft': draft['value']})
                        if not camera.enabled or not camera.pending or camera.pending[0]['id'] != token or incoming.get('revision') != current['revision'] or camera.expected_revision != current['revision']:
                            return self.reply(409, {**current, 'draft': draft['value']})
                        match = incoming.get('match')
                        hits = incoming.get('hits')
                        closed = incoming.get('closed')
                        if type(closed) is not bool or not isinstance(match, dict) or not isinstance(match.get('undo'), list) or match.get('state', {}).get('version') != 2: raise ValueError()
                        if not isinstance(hits, list) or len(hits) > 3: raise ValueError()
                        for hit in hits:
                            if type(hit.get('number')) is not int or hit['number'] not in [0,*range(1,21),25] or type(hit.get('mult')) is not int or hit['mult'] not in (1,2,3) or (hit['number']==25 and hit['mult']==3): raise ValueError()
                        updated = {**current, 'revision': current['revision']+1, 'match': match, 'cameraReceipt': token}
                        pending_draft = {'owner':'camera','hits':hits,'entry':'','revision':updated['revision']} if hits else {}
                        updated['cameraDraft'] = pending_draft
                        # State and receipt share one durable write: retry after a lost
                        # response can never apply the same physical dart twice.
                        durable_json(path, updated)
                        current.update(updated)
                        library.record(current.get('match'), pending_draft or None)
                        draft['value'] = pending_draft or None
                        draft['time'] = time.monotonic()
                        sequences.clear()
                        camera.acknowledge(token, current['revision'], closed)
                        return self.reply(200, {**current, 'draft':draft['value']})
                if self.path in ('/api/match-transfer', '/api/match-restore'):
                    request_id = incoming.get('requestId')
                    if not isinstance(request_id, str) or not 16 <= len(request_id) <= 80:
                        raise ValueError()
                    with lock:
                        if not self.may_edit(incoming): return
                        # Persist receipts with the match so a lost response/retry
                        # cannot replace a match twice, including after restart.
                        receipts = current.get('transfers', {})
                        if request_id in receipts:
                            return self.reply(200, {'ok': True, 'backup': receipts[request_id], 'repeated': True})
                        if incoming.get('revision') != current['revision']:
                            return self.reply(409, {'error': 'De NUC-partij is veranderd. Controleer opnieuw voordat je overzet.'})
                        source = incoming
                        if self.path == '/api/match-restore':
                            backup_id = incoming.get('backup')
                            if not isinstance(backup_id, str) or len(backup_id) != 32 or any(c not in '0123456789abcdef' for c in backup_id):
                                raise ValueError()
                            backup_file = backups / (backup_id + '.json')
                            if not backup_file.is_file():
                                return self.reply(404, {'error': 'Herstelkopie niet gevonden.'})
                            source = json.loads(backup_file.read_text(encoding='utf-8'))
                        match, pending = transfer_match(source)
                        if not room_for(path.parent, current, match):
                            return self.reply(507, {'error': 'Te weinig vrije opslag op de NUC. De huidige partij blijft behouden; maak ruimte vrij en probeer opnieuw.'})
                        backup_id = None
                        if current.get('match'):
                            backup_id = archive_match(current['match'], draft['value'] if time.monotonic()-draft['time'] < 180 else None)
                        recent = dict(list(receipts.items())[-99:])
                        updated = {**current, 'revision': current['revision']+1, 'match': match,
                                   'transfers': {**recent, request_id: backup_id}}
                        durable_json(path, updated)
                        current.update(updated)
                        draft.update(value={**pending,'revision':current['revision']} if pending else None,time=time.monotonic())
                        library.record(current.get('match'), draft['value'])
                        sequences.clear()
                        shared_setup.update(version=shared_setup['version']+1, value=None)
                        follow_camera()
                        try: prune_backups(backups)
                        except OSError: pass
                        return self.reply(200, {'ok': True, 'backup': backup_id})
                if self.path == '/api/controller':
                    client = incoming.get('id')
                    force = incoming.get('takeover', False)
                    if not isinstance(client, str) or not 16 <= len(client) <= 80 or type(force) is not bool:
                        raise ValueError()
                    with lock:
                        if control['owner'] is None or (force and control['owner'] != client):
                            control.update(owner=client, epoch=control['epoch']+1)
                        return self.reply(200, {'control': dict(control)})
                if self.path == '/api/venue':
                    if self.client_address[0] not in ('127.0.0.1', '::1') and self.headers.get('X-Darts-Control') != CONTROL_TOKEN:
                        return self.reply(403, {'error': 'Locatie-instellingen kunnen alleen op de NUC of in de Android-app worden gewijzigd.'})
                    updated = clean_venue(incoming)
                    with lock:
                        temporary = venue_path.with_suffix('.tmp')
                        temporary.write_text(json.dumps(updated, ensure_ascii=False), encoding='utf-8')
                        temporary.replace(venue_path)
                        venue.clear(); venue.update(updated)
                        return self.reply(200, venue)
                if self.path == '/api/update/check':
                    if self.client_address[0] not in ('127.0.0.1', '::1') and self.headers.get('X-Darts-Control') != CONTROL_TOKEN:
                        return self.reply(403, {'error': 'Alleen beschikbaar op de NUC of vanuit de gekoppelde app.'})
                    if incoming != {}:
                        return self.reply(400, {'error': 'Ongeldig updateverzoek.'})
                    if root == Path('/usr/lib/dartsapp') and Path('/run/systemd/system').is_dir():
                        # The Debian/NUC install runs as the restricted dartsapp
                        # account. A systemd path unit safely elevates only the
                        # signed updater instead of granting general sudo access.
                        request = path.parent / 'update.request'
                        request.write_text(str(int(time.time())) + '\n', encoding='utf-8')
                    else:
                        result = subprocess.run(['systemctl', '--user', 'start', '--no-block', 'oche-darts-update.service'],
                                                capture_output=True, text=True, timeout=4)
                        if result.returncode:
                            return self.reply(503, {'error': 'NUC-update kon niet worden gestart.'})
                    return self.reply(202, {'message': 'NUC controleert GitHub op updates.', 'requestedAt': int(time.time())})
                if self.path == '/api/system/action':
                    if self.client_address[0] not in ('127.0.0.1', '::1') and self.headers.get('X-Darts-Control') != CONTROL_TOKEN:
                        return self.reply(403, {'error': 'Alleen beschikbaar vanuit de Android-app.'})
                    if not isinstance(incoming, dict) or set(incoming) != {'action'}:
                        return self.reply(400, {'error': 'Ongeldige NUC-actie.'})
                    if incoming['action'].startswith('autodarts-'):
                        return self.reply(400, {'error':'Gebruik het menu AutoDarts updater.'})
                    try:
                        return self.reply(202, system_control(incoming['action']))
                    except ValueError as error:
                        return self.reply(400, {'error': str(error)})
                    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
                        return self.reply(503, {'error': str(error)})
                if self.path == '/api/setup':
                    value = incoming.get('value')
                    if value is not None:
                        if not isinstance(value, dict) or value.get('selected') not in ('x01','cricket','tactics','121','gotcha','bobs27','tenlives','fourinarow','scram','killer','bull41','twentyone','seabattle','golf','shanghai','vaultcracker','lastorders') or type(value.get('step')) is not int or not 0 <= value['step'] <= 2:
                            raise ValueError()
                        if not isinstance(value.get('names'), list) or not 1 <= len(value['names']) <= 4 or any(not isinstance(n, str) or len(n) > 24 for n in value['names']):
                            raise ValueError()
                        if not isinstance(value.get('values'), dict) or len(value['values']) > 20 or any(not isinstance(v, str) or len(v) > 80 for v in value['values'].values()):
                            raise ValueError()
                    with lock:
                        if not self.may_edit(incoming): return
                        if incoming.get('revision') != current['revision']:
                            return self.reply(409, {'revision': current['revision']})
                        was_setup = shared_setup['value'] is not None
                        shared_setup.update(version=shared_setup['version']+1, value=value)
                        if was_setup or value is not None: follow_camera()
                        self.reply(200, shared_setup)
                    return
                if self.path == '/api/display':
                    settings = {k:v for k,v in incoming.items() if k != '_controller'}
                    if not settings or not set(settings) <= {'inputCollapsed', 'screensaverActive'} or any(type(value) is not bool for value in settings.values()):
                        return self.reply(400, {'error': 'Ongeldige scherminstelling'})
                    with lock:
                        if not self.may_edit(incoming): return
                        temporary = display_path.with_suffix('.tmp')
                        temporary.write_text(json.dumps({**display, **settings}), encoding='utf-8')
                        temporary.replace(display_path)
                        display.update(settings)
                        self.reply(200, display)
                    return
                if self.path == '/api/network/switch':
                    if not isinstance(incoming, dict) or set(incoming) != {'uuid'}:
                        return self.reply(400, {'error': 'Kies een opgeslagen wifi-netwerk.'})
                    try:
                        result = network_control('switch', incoming['uuid'])
                    except ValueError:
                        return self.reply(400, {'error': 'Kies een opgeslagen wifi-netwerk.'})
                    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
                        message = str(error) if isinstance(error, RuntimeError) else 'Omschakelen kon niet worden gestart.'
                        return self.reply(503, {'error': message})
                    return self.reply(202, result)
                if self.path == '/api/network/add':
                    if self.client_address[0] not in ('127.0.0.1', '::1') and self.headers.get('X-Darts-Control') != CONTROL_TOKEN:
                        return self.reply(403, {'error': 'Voeg een netwerk toe vanuit de Android-app.'})
                    if not isinstance(incoming, dict) or set(incoming) != {'ssid', 'password'}:
                        return self.reply(400, {'error': 'Vul een netwerknaam en wachtwoord in.'})
                    try:
                        result = network_control('add-wifi', payload=incoming)
                        with lock:
                            updated = {**venue, 'clubWifiName': result['name'],
                                       'clubWifiQr': wifi_qr(result['name'], incoming['password'])}
                            temporary = venue_path.with_suffix('.tmp')
                            temporary.write_text(json.dumps(updated, ensure_ascii=False), encoding='utf-8')
                            temporary.replace(venue_path)
                            venue.clear(); venue.update(updated)
                    except ValueError as error:
                        return self.reply(400, {'error': str(error)})
                    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
                        return self.reply(503, {'error': str(error)})
                    return self.reply(201, result)
                if self.path == '/api/kiosk/open':
                    if incoming != {}:
                        return self.reply(400, {'error': 'Ongeldig startverzoek'})
                    with kiosk_lock:
                        if time.monotonic() - last_kiosk < 5:
                            return self.reply(429, {'error': 'Wacht enkele seconden en probeer opnieuw.'})
                        last_kiosk = time.monotonic()
                        try:
                            message = open_kiosk(root)
                        except (RuntimeError, OSError, subprocess.SubprocessError) as error:
                            message = str(error) if isinstance(error, RuntimeError) else 'De app kon niet worden geopend op de NUC.'
                            return self.reply(503, {'error': message})
                        return self.reply(200, {'message': message})
                if self.path == '/api/kiosk/mode':
                    if self.client_address[0] not in ('127.0.0.1', '::1') and self.headers.get('X-Darts-Control') != CONTROL_TOKEN:
                        return self.reply(403, {'error': 'Alleen beschikbaar op de NUC of vanuit de gekoppelde app.'})
                    if not isinstance(incoming, dict) or set(incoming) != {'kiosk'} or type(incoming['kiosk']) is not bool:
                        return self.reply(400, {'error': 'Ongeldige kioskstand.'})
                    try:
                        return self.reply(202, switch_kiosk(root, incoming['kiosk']))
                    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
                        return self.reply(503, {'error': str(error)})
                if self.path == '/api/display/orientation':
                    if self.client_address[0] not in ('127.0.0.1', '::1') and self.headers.get('X-Darts-Control') != CONTROL_TOKEN:
                        return self.reply(403, {'error': 'Schermstand kan alleen op de NUC worden ingesteld.'})
                    if not isinstance(incoming, dict) or set(incoming) != {'orientation'}:
                        raise ValueError()
                    try:
                        return self.reply(200, screen_orientation(incoming['orientation']))
                    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
                        return self.reply(503, {'error': str(error)})
                if self.path == '/api/players':
                    if self.client_address[0] not in ('127.0.0.1', '::1'):
                        return self.reply(403, {'error': f"De {venue['playerListName']}-lijst kan alleen op de NUC worden gewijzigd."})
                    name = incoming['name']
                    action = incoming['action']
                    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 24 or action not in ('add', 'remove'):
                        raise ValueError()
                    name = name.strip()
                    with lock:
                        updated = list(roster)
                        if action == 'add':
                            if not any(n.casefold() == name.casefold() for n in updated):
                                updated.append(name)
                        else:
                            updated = [n for n in updated if n.casefold() != name.casefold()]
                        updated.sort(key=str.casefold)
                        temporary = roster_path.with_suffix('.tmp')
                        temporary.write_text(json.dumps(updated, ensure_ascii=False), encoding='utf-8')
                        temporary.replace(roster_path)
                        roster[:] = updated
                        combined = list(roster)
                        combined.extend(n for n in mobile_roster
                                        if not any(existing.casefold() == n.casefold() for existing in combined))
                        return self.reply(200, {'players': combined, 'venuePlayers': roster,
                                                'mobilePlayers': mobile_roster})
                if self.path == '/api/mobile-players':
                    names = incoming['players']
                    if not isinstance(names, list) or len(names) > 200:
                        raise ValueError()
                    updated = []
                    for name in names:
                        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 24:
                            raise ValueError()
                        name = name.strip()
                        if not any(existing.casefold() == name.casefold() for existing in updated):
                            updated.append(name)
                    updated.sort(key=str.casefold)
                    with lock:
                        temporary = mobile_roster_path.with_suffix('.tmp')
                        temporary.write_text(json.dumps(updated, ensure_ascii=False), encoding='utf-8')
                        temporary.replace(mobile_roster_path)
                        mobile_roster[:] = updated
                        combined = list(roster)
                        combined.extend(n for n in mobile_roster
                                        if not any(existing.casefold() == n.casefold() for existing in combined))
                        return self.reply(200, {'players': combined, 'venuePlayers': roster,
                                                'mobilePlayers': mobile_roster})
                if self.path == '/api/bot/claim':
                    with lock:
                        if not self.may_edit(incoming): return
                        state = (current.get('match') or {}).get('state') or {}
                        players = state.get('players') or []
                        actor = state.get('active', 0)
                        valid = (incoming.get('revision') == current['revision'] and 0 <= actor < len(players)
                                 and players[actor].get('bot') and state.get('phase') == 'playing'
                                 and not online_local['active'] and shared_setup['value'] is None
                                 and not any((current.get('match') or {}).get(key) for key in ('future','editTurn','pendingTurns')))
                        owner = incoming.get('owner', '')
                        if not isinstance(owner, str) or not 1 <= len(owner) <= 80: raise ValueError()
                        granted = bool(valid and (bot_lease['revision'] != current['revision'] or bot_lease['owner'] == owner or bot_lease['until'] <= time.monotonic()))
                        if granted: bot_lease.update(revision=current['revision'], owner=owner, until=time.monotonic()+7)
                        return self.reply(200, {'granted': granted, 'draft': draft['value']})
                if self.path == '/api/draft':
                    hits = incoming['hits']
                    entry = incoming.get('entry', '')
                    if not isinstance(entry, str) or len(entry) > 3 or any(c not in '0123456789' for c in entry) or (entry and hits):
                        raise ValueError()
                    owner, seq = incoming['owner'], incoming['seq']
                    if not isinstance(owner, str) or not 1 <= len(owner) <= 80 or type(seq) is not int:
                        raise ValueError()
                    if not isinstance(hits, list) or len(hits) > 3:
                        raise ValueError()
                    for hit in hits:
                        if type(hit['number']) is not int or hit['number'] not in [0, *range(1,21), 25] or type(hit['mult']) is not int or hit['mult'] not in (1,2,3) or (hit['number'] == 25 and hit['mult'] == 3):
                            raise ValueError()
                    with lock:
                        if not self.may_edit(incoming): return
                        if not self.bot_ticket_valid(incoming): return
                        state = (current['match'] or {}).get('state', {})
                        if (online_local['active'] and state.get('game') in ('x01','cricket','tactics')
                                and not online_import_valid(incoming,online_local)
                                and (not online_local['ready'] or state.get('active') != online_local['role'])):
                            return self.reply(403,{'error':'De tegenstander is aan de beurt.'})
                        choice = incoming.get('bullChoice')
                        if choice is not None:
                            previous = (draft['value'] or {}).get('hits') or []
                            index = choice.get('index') if isinstance(choice, dict) else None
                            if (not isinstance(choice, dict) or choice.get('startedAt') != state.get('startedAt')
                                    or choice.get('turns') != state.get('turns') or choice.get('active') != state.get('active')
                                    or type(index) is not int or not 0 <= index < len(previous)):
                                return self.reply(409, {**current, 'draft': draft['value']})
                            # Cameras may already have appended darts 2 and 3.
                            # Resolve this one dart in the latest draft atomically.
                            hits = [dict(hit) for hit in previous]
                            hits[index] = {'number': 25, 'mult': 1, 'cell': choice.get('cell'), 'label': 'sB'}
                            entry = ''
                            if not camera_bull_corner_choice(state, draft['value'], hits):
                                return self.reply(409, {**current, 'draft': draft['value']})
                        elif incoming['revision'] != current['revision']:
                            return self.reply(409, current)
                        if state.get('game') not in ('x01','cricket','tactics','gotcha','bobs27','tenlives','fourinarow','scram','killer','bull41','twentyone','seabattle','golf','shanghai','vaultcracker','lastorders') or state.get('phase') != 'playing':
                            return self.reply(409, current)
                        if seq <= sequences.get(owner, -1):
                            return self.reply(200, {**current, 'draft': draft['value']} if choice is not None else {'ok': True})
                        sequences[owner] = seq
                        if len(sequences) > 128:
                            sequences.pop(next(iter(sequences)))
                        bull_choice = (not entry and camera.enabled and camera.expected_revision == current['revision']
                                       and camera_bull_corner_choice(state, draft['value'], hits))
                        draft['value'] = {'owner': owner, 'hits': hits, 'entry': entry, 'revision': current['revision']}
                        if not bull_choice:
                            follow_camera(allow_draft=True)
                        if current.get('cameraDraft'):
                            current['cameraDraft'] = draft['value'] if bull_choice else {}
                            durable_json(path, current)
                        draft['time'] = time.monotonic()
                        library.record(current.get('match'), draft['value'])
                        return self.reply(200, {**current, 'draft': draft['value']} if choice is not None else {'ok': True})
                match = incoming['match']
                if not isinstance(match, dict) or not isinstance(match.get('undo'), list):
                    raise ValueError()
                repair_match_symbols(match)
                if library.is_deleted(library.identity(match)):
                    return self.reply(400, {'error': 'Deze partij is verwijderd. Start een nieuwe partij.'})
                state = match['state']
                if state.get('version') != 2 or not 1 <= len(state['players']) <= 4:
                    raise ValueError()
                restored = match.get('editTurn')
                if restored is not None:
                    if not isinstance(restored, dict):
                        raise ValueError()
                    if 'hits' in restored:
                        hits = restored['hits']
                        if not isinstance(hits, list) or not 1 <= len(hits) <= 3:
                            raise ValueError()
                        for hit in hits:
                            if type(hit['number']) is not int or hit['number'] not in [0, *range(1,21), 25] or type(hit['mult']) is not int or hit['mult'] not in (1,2,3) or (hit['number'] == 25 and hit['mult'] == 3):
                                raise ValueError()
                    elif state.get('game') == 'tenlives' and 'trainingHit' in restored:
                        if type(restored['trainingHit']) is not bool: raise ValueError()
                    elif state.get('game') == 'tenlives' and 'trainingMisses' in restored:
                        if type(restored['trainingMisses']) is not int or not 1 <= restored['trainingMisses'] <= 3: raise ValueError()
                    elif state.get('game') == 'tenlives' and 'trainingResults' in restored:
                        results = restored['trainingResults']
                        if not isinstance(results, list) or not 1 <= len(results) <= 3 or any(type(hit) is not bool for hit in results): raise ValueError()
                    elif type(restored.get('score')) is not int or not 0 <= restored['score'] <= 180:
                        raise ValueError()
                with lock:
                    if not self.may_edit(incoming): return
                    if not self.bot_ticket_valid(incoming): return
                    if incoming['revision'] != current['revision']:
                        return self.reply(409, current)
                    if current['match'] is None and self.client_address[0] not in ('127.0.0.1', '::1'):
                        return self.reply(403, {'error': 'Start de eerste partij op het NUC-scherm'})
                    previous = current.get('match')
                    if not online_classic_write_allowed((previous or {}).get('state',{}),state,online_local,online_import_valid(incoming,online_local)):
                        return self.reply(403,{'error':'Deze wijziging kan alleen via de online dartbaan. Wacht op jouw beurt of verlaat eerst de dartbaan.'})
                    previous_started = (previous or {}).get('state', {}).get('startedAt')
                    incoming_started = state.get('startedAt')
                    if previous and previous_started != incoming_started:
                        if not room_for(path.parent, current, match):
                            return self.reply(507, {'error': 'Te weinig vrije opslag om de vorige partij veilig te bewaren.'})
                        archive_match(previous, draft['value'] if time.monotonic()-draft['time'] < 180 else None)
                    updated = {**current, 'revision': current['revision'] + 1, 'match': match, 'cameraDraft': {}}
                    encoded = json.dumps(updated, allow_nan=False)
                    temporary = path.with_suffix('.tmp')
                    temporary.write_text(encoded, encoding='utf-8')
                    temporary.replace(path)
                    current.update(updated)
                    library.record(match)
                    shared_setup.update(version=shared_setup['version']+1, value=None)
                    restored = match.get('editTurn') or {}
                    hits = restored.get('hits')
                    draft['value'] = {'owner': 'restored-turn', 'hits': hits, 'revision': current['revision']} if hits else None
                    draft['time'] = time.monotonic()
                    sequences.clear()
                    follow_camera()
                    self.reply(200, current)
            except (ValueError, KeyError, TypeError, AttributeError):
                self.reply(400, {'error': 'Ongeldige partij'})
            except OSError:
                self.reply(500, {'error': 'Opslaan op de NUC mislukt'})

    print(f'Oche Darts Touch: http://{host}:{port}', flush=True)
    httpd=ThreadingHTTPServer((host, port), Handler)
    try: httpd.serve_forever()
    finally:
        stop_online()
        httpd.server_close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--host', default='0.0.0.0')
    parser.add_argument('--data-file')
    args = parser.parse_args()
    serve(args.host, args.port, args.data_file)
