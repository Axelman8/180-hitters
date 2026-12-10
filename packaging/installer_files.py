"""Shared, root-owned installer UI and narrowly scoped polkit entry point."""
from pathlib import Path
import shutil


def add_installer(root, standalone=False):
    folder = 'usr/lib/dartsapp-installer' if standalone else 'usr/lib/dartsapp'
    launcher = '180-hitters-installer' if standalone else 'dartsapp-install'
    identity = 'nl.axelman8.Hitters.Bootstrap' if standalone else 'nl.axelman8.Hitters.Install'
    def write(name, text, executable=False):
        path = root / name; path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8'); path.chmod(0o755 if executable else 0o644)
    write(folder + '/linux-installer.py', Path('packaging/linux-installer.py').read_text(encoding='utf-8'))
    for name in ('180-hitters-archive-keyring.gpg', '180-hitters.sources'):
        target = root / folder / 'linux-signing' / name; target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path('packaging/linux-signing') / name, target); target.chmod(0o644)
    write(folder + '/linux-install-system', '#!/bin/sh\n[ "$#" -eq 0 ] || exit 2\nexec /usr/bin/python3 /' + folder + '/linux-installer.py --install\n', True)
    write('usr/bin/' + launcher, '#!/bin/sh\nexec /usr/bin/python3 /' + folder + '/linux-installer.py "$@"\n', True)
    write('usr/share/polkit-1/actions/' + identity + '.policy', f'''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE policyconfig PUBLIC "-//freedesktop//DTD PolicyKit Policy Configuration 1.0//EN" "http://www.freedesktop.org/standards/PolicyKit/1/policyconfig.dtd">
<policyconfig><vendor>Axelman8 / 180 Hitters</vendor><action id="{identity}">
<description>Install or repair 180 Hitters</description><message>Bevestig de installatie of het herstel van 180 Hitters.</message>
<defaults><allow_any>no</allow_any><allow_inactive>no</allow_inactive><allow_active>auth_admin</allow_active></defaults>
<annotate key="org.freedesktop.policykit.exec.path">/{folder}/linux-install-system</annotate>
</action></policyconfig>
''')
    write('usr/share/applications/' + launcher + '.desktop', f'''[Desktop Entry]
Type=Application
Name=180 Hitters installeren en herstellen
Comment=Installeer de nieuwste versie, werk een oude NUC bij of herstel de installatie
Exec={launcher}
Icon=dartsapp
Terminal=false
Categories=Game;Settings;
StartupNotify=true
''')
