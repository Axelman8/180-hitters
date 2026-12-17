#!/usr/bin/env python3
"""Small root-only allowlisted helper for NUC power and Bluetooth controls."""
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys
import stat

AUTODARTS_STATUS = Path('/var/lib/dartsapp/autodarts-update.json')
AUTODARTS_LOCK = Path('/var/lib/dartsapp')


def active(unit):
    return subprocess.run(['systemctl', 'is-active', '--quiet', unit]).returncode == 0


def bluetooth_powered():
    result = subprocess.run(['bluetoothctl', 'show'], capture_output=True, text=True, timeout=5)
    return result.returncode == 0 and any(line.strip() == 'Powered: yes' for line in result.stdout.splitlines())


def wifi_powered():
    result = subprocess.run(['/usr/bin/nmcli', 'radio', 'wifi'], capture_output=True, text=True, timeout=5)
    return result.returncode == 0 and result.stdout.strip() == 'enabled'


def later(*command):
    subprocess.run(['systemd-run', '--quiet', '--on-active=2s', '--collect', *command], check=True)


def user_service(action):
    user = os.environ.get('SUDO_USER', 'autodarts')
    if user == 'dartsapp':
        subprocess.run(['/usr/bin/systemctl', action, 'dartsapp-bluetooth.service'], check=True)
        return
    account = pwd.getpwnam(user)
    subprocess.run(['/usr/sbin/runuser', '-u', user, '--', '/usr/bin/env',
                    f'XDG_RUNTIME_DIR=/run/user/{account.pw_uid}',
                    '/usr/bin/systemctl', '--user', action, 'oche-darts-bluetooth.service'], check=True)


def kiosk_desktop_namespace(action):
    """The HTTP service hides /home, /run/user and /tmp from its children.

    Re-enter the host mount namespace only in this root, allowlisted kiosk
    broker. The web server retains ProtectHome/PrivateTmp/ProtectSystem.
    """
    if action not in ('kiosk', 'windowed', 'kiosk-open'):
        return
    if os.readlink('/proc/self/ns/mnt') == os.readlink('/proc/1/ns/mnt'):
        return
    executable = '/usr/bin/nsenter'
    if not Path(executable).is_file():
        raise RuntimeError('Het hulpmiddel voor de lokale kioskbediening ontbreekt.')
    os.execv(executable, [executable, '--target', '1', '--mount', '--',
                         sys.executable, str(Path(__file__).resolve()), action])


def desktop_session(require_display=True):
    """Return the active local graphical account and its display environment."""
    sessions = subprocess.run(['/usr/bin/loginctl', 'list-sessions', '--no-legend', '--no-pager'],
                              capture_output=True, text=True, timeout=5, check=True)
    for line in sessions.stdout.splitlines():
        session = line.split()[0] if line.split() else ''
        if not session:
            continue
        details = subprocess.run(['/usr/bin/loginctl', 'show-session', session,
                                  '-p', 'Active', '-p', 'Remote', '-p', 'Type',
                                  '-p', 'User', '-p', 'Display'], capture_output=True,
                                 text=True, timeout=5, check=True)
        values = dict(item.partition('=')[::2] for item in details.stdout.splitlines() if '=' in item)
        if values.get('Active') != 'yes' or values.get('Remote') == 'yes' or values.get('Type') not in ('x11', 'wayland'):
            continue
        uid = int(values['User'])
        if uid < 1000:
            continue  # the GDM login screen is not the player's desktop
        account = pwd.getpwuid(uid)
        runtime = Path('/run/user') / str(uid)
        display = values.get('Display') or (':0' if Path('/tmp/.X11-unix/X0').exists() else '')
        authorities = [runtime / 'gdm' / 'Xauthority', Path(account.pw_dir) / '.Xauthority']
        authorities.extend(sorted(runtime.glob('.mutter-Xwaylandauth.*')))
        authority = next((path for path in authorities if path.is_file()), None)
        if require_display and (not display or authority is None):
            continue
        environment = {
            'HOME': account.pw_dir, 'USER': account.pw_name, 'LOGNAME': account.pw_name,
            'XDG_RUNTIME_DIR': str(runtime),
            'DBUS_SESSION_BUS_ADDRESS': f'unix:path={runtime}/bus',
        }
        if display: environment['DISPLAY'] = display
        if authority: environment['XAUTHORITY'] = str(authority)
        if (runtime / 'wayland-0').exists(): environment['WAYLAND_DISPLAY'] = 'wayland-0'
        return account, environment
    raise RuntimeError('Meld de NUC eerst aan op het bureaublad.')


def kiosk_control(mode):
    account, environment = desktop_session()
    if not Path('/usr/bin/wmctrl').is_file():
        raise RuntimeError('Vensterbediening ontbreekt. Installeer de nieuwste NUC-installatie.')
    state = Path('/var/lib/dartsapp') / f'kiosk-{account.pw_uid}'
    state.mkdir(mode=0o755, parents=True, exist_ok=True)
    state.chmod(0o755)
    os.chown(state, account.pw_uid, account.pw_gid)
    environment['DARTS_KIOSK_STATE'] = str(state)
    helper = '/usr/lib/dartsapp/kiosk-control.py'
    command = ['/usr/sbin/runuser', '-u', account.pw_name, '--', '/usr/bin/env']
    command.extend(f'{key}={value}' for key, value in environment.items())
    command.extend(['/usr/bin/python3', helper, mode])
    if mode == 'launch':
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    else:
        subprocess.run(command, check=True, timeout=10)
    return state


def camera_software(setup=False):
    # Start an installed system service first; never install/replace AutoDarts
    # or open a second owner of the USB cameras during a recovery request.
    if not setup:
        state = subprocess.run(['systemctl', 'show', 'autodarts.service', '-p', 'LoadState', '--value'],
                               capture_output=True, text=True, timeout=4)
        if state.returncode == 0 and state.stdout.strip() == 'loaded':
            subprocess.run(['systemctl', 'start', '--no-block', 'autodarts.service'], check=True, timeout=4)
            return
    account, environment = desktop_session(require_display=False)
    prefix = ['/usr/sbin/runuser', '-u', account.pw_name, '--', '/usr/bin/env']
    prefix.extend(f'{key}={value}' for key, value in environment.items())
    if not setup:
        state = subprocess.run([*prefix, 'systemctl', '--user', 'show', 'autodarts.service', '-p', 'LoadState', '--value'],
                               capture_output=True, text=True, timeout=4)
        if state.returncode == 0 and state.stdout.strip() == 'loaded':
            subprocess.run([*prefix, 'systemctl', '--user', 'start', '--no-block', 'autodarts.service'], check=True, timeout=4)
            return
        appimage = Path(account.pw_dir) / '.local/bin/autodarts-desktop.AppImage'
        if not appimage.is_file():
            raise RuntimeError('AutoDarts is nog niet ingericht. Kies Camera’s instellen in het NUC-menu.')
    scripts = [Path('/usr/lib/dartsapp/dist/camera-setup.py'), Path('/usr/lib/dartsapp/camera-setup.py'),
               Path(account.pw_dir) / '.local/share/oche-darts/camera-setup.py']
    script = next((path for path in scripts if path.is_file()), None)
    if script is None:
        raise RuntimeError('Werk de Linux-installatie van 180 Hitters bij om de camerasoftware te starten.')
    command = [*prefix, '/usr/bin/python3', str(script)]
    if not setup: command.append('--launch-only')
    subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def autodarts_updater(check_only=False, status_only=False, installation='auto'):
    import fcntl
    account, environment = desktop_session(require_display=False)
    status_path = AUTODARTS_STATUS
    unit = '180-hitters-autodarts-update.service'
    running = subprocess.run(['systemctl','is-active',unit],capture_output=True,text=True,timeout=4).stdout.strip() in ('active','activating')
    if status_only or running:
        value = {'state':'idle','busy':False,'message':'Controleer of er een nieuwe AutoDarts-versie beschikbaar is.'}
        try:
            fd=os.open(status_path,os.O_RDONLY|os.O_NOFOLLOW)
            with os.fdopen(fd) as handle:
                if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):raise ValueError()
                data=json.loads(handle.read(64000))
            allowed=('state','busy','message','time','installedVersion','latestVersion','mode','updateAvailable','backupAvailable','recovered','selection','runningVerified','activeVersion','restartRequired','repairRequired')
            value.update({key:data[key] for key in allowed if key in data})
        except (OSError,ValueError):pass
        if running:value['busy']=True
        elif value.get('busy'):value.update(state='error',busy=False,message='De AutoDarts-updater is onderbroken. Controleer en probeer opnieuw.')
        return {'available':True,**value}
    # Older 180 Hitters updaters copy all web assets but only a fixed set of
    # root-level helpers. Keep the new action usable on the very first update.
    scripts=[Path('/usr/lib/dartsapp/autodarts-update.py'),Path('/usr/lib/dartsapp/dist/autodarts-update.py'),
             Path(account.pw_dir)/'.local/share/oche-darts/autodarts-update.py',
             Path(account.pw_dir)/'.local/share/oche-darts/dist/autodarts-update.py']
    script=next((path for path in scripts if path.is_file()),None)
    if script is None:raise RuntimeError('Werk eerst 180 Hitters op de NUC bij om AutoDarts te kunnen bijwerken.')
    # The packaged server has ProtectSystem=strict. Lock its persistent state
    # directory without writing outside StateDirectory (including /run/lock).
    lock=os.open(AUTODARTS_LOCK,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        status_path.parent.mkdir(parents=True,exist_ok=True)
        fd=os.open(status_path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o644)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):raise RuntimeError('Ongeldig updater-statusbestand.')
            os.fchown(fd,account.pw_uid,account.pw_gid);os.fchmod(fd,0o644)
            import time
            value={'state':'starting','busy':True,'selection':installation,'time':int(time.time()),'message':'AutoDarts-updater op de NUC starten...'}
            data=json.dumps(value).encode();os.pwrite(fd,data,0);os.ftruncate(fd,len(data))
        finally:os.close(fd)
        environment['PATH']=str(Path(account.pw_dir)/'.local/bin')+':/usr/local/bin:/usr/bin:/bin'
        command=['systemd-run','--quiet','--collect','--unit='+unit,'--uid='+account.pw_name,'--gid='+str(account.pw_gid)]
        command.extend('--setenv='+key+'='+value for key,value in environment.items())
        command.extend(['/usr/bin/python3',str(script)])
        if installation!='auto':command.extend(['--installation',installation])
        if check_only:command.append('--check')
        subprocess.run(command,check=True,timeout=6,capture_output=True)
    finally:os.close(lock)
    return {'available':True,**value}


def main():
    updater_actions={
        'autodarts-check':('auto',True),'autodarts-update':('auto',False),
        'autodarts-check-desktop':('desktop',True),'autodarts-update-desktop':('desktop',False),
        'autodarts-check-headless':('headless',True),'autodarts-update-headless':('headless',False)}
    if len(sys.argv) != 2 or sys.argv[1] not in (*updater_actions,'status', 'bluetooth-on', 'bluetooth-off', 'wifi-on', 'wifi-off', 'restart', 'shutdown', 'kiosk', 'windowed', 'kiosk-open', 'camera-start', 'camera-setup', 'autodarts-status', 'apply-bluetooth-on', 'apply-bluetooth-off', 'apply-wifi-on', 'apply-wifi-off'):
        raise SystemExit('Ongeldige actie')
    action = sys.argv[1]
    kiosk_desktop_namespace(action)
    if action in updater_actions or action=='autodarts-status':
        installation,check=updater_actions.get(action,('auto',False))
        print(json.dumps(autodarts_updater(check_only=check,status_only=action=='autodarts-status',installation=installation)))
        return
    if action in ('camera-start', 'camera-setup'):
        camera_software(setup=action == 'camera-setup')
        print(json.dumps({'message': 'AutoDarts wordt gestart.' if action == 'camera-start' else 'Camera-instellingen geopend.'}))
        return
    if action == 'apply-bluetooth-off':
        user_service('stop')
        subprocess.run(['bluetoothctl', 'power', 'off'], check=True)
        return
    if action == 'apply-bluetooth-on':
        subprocess.run(['systemctl', 'start', 'bluetooth.service'], check=True)
        subprocess.run(['bluetoothctl', 'power', 'on'], check=True)
        user_service('restart')
        return
    if action == 'apply-wifi-on':
        subprocess.run(['/usr/bin/nmcli', 'radio', 'wifi', 'on'], check=True)
        return
    if action == 'apply-wifi-off':
        subprocess.run(['/usr/bin/nmcli', 'radio', 'wifi', 'off'], check=True)
        return
    if action in ('kiosk', 'windowed', 'kiosk-open'):
        state = kiosk_control('launch' if action == 'kiosk-open' else action)
        print(json.dumps({'message': 'Kioskbediening gestart.',
                          'kiosk': not (state / '.windowed-mode').exists()}))
        return
    if action == 'bluetooth-on':
        later('/usr/local/sbin/darts-system', 'apply-bluetooth-on')
    elif action == 'bluetooth-off':
        later('/usr/local/sbin/darts-system', 'apply-bluetooth-off')
    elif action == 'wifi-on':
        later('/usr/local/sbin/darts-system', 'apply-wifi-on')
    elif action == 'wifi-off':
        later('/usr/local/sbin/darts-system', 'apply-wifi-off')
    elif action == 'restart':
        later('/usr/bin/systemctl', 'reboot')
    elif action == 'shutdown':
        later('/usr/bin/systemctl', 'poweroff')
    messages = {
        'bluetooth-on': 'Bluetooth is aangezet.',
        'bluetooth-off': 'Bluetooth wordt uitgezet.',
        'wifi-on': 'Wifi wordt aangezet.',
        'wifi-off': 'Wifi wordt uitgezet.',
        'restart': 'De NUC wordt opnieuw gestart.',
        'shutdown': 'De NUC wordt uitgezet.',
        'status': 'NUC-bediening beschikbaar.',
    }
    print(json.dumps({'message': messages[action], 'bluetooth': bluetooth_powered(),
                      'wifi': wifi_powered()}))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(json.dumps({'error': f'NUC-bediening mislukt: {error}'}))
        raise SystemExit(1)
