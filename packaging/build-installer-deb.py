"""Small graphical recovery package, independent of an old dartsapp install."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from installer_files import add_installer

version = sys.argv[1]
assert re.fullmatch(r'\d+\.\d+\.\d+', version)
with tempfile.TemporaryDirectory(prefix='hitters-installer-') as temporary:
    root = Path(temporary); root.chmod(0o755)
    add_installer(root, standalone=True)
    icon = root / 'usr/share/icons/hicolor/scalable/apps/dartsapp.svg'
    # Use a separate icon filename so the bootstrap and main package can coexist.
    icon = icon.with_name('180-hitters-installer.svg'); icon.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2('packaging/dartsapp.svg', icon); icon.chmod(0o644)
    desktop = root / 'usr/share/applications/180-hitters-installer.desktop'
    desktop.write_text(desktop.read_text().replace('Icon=dartsapp', 'Icon=180-hitters-installer'))
    control = root / 'DEBIAN/control'; control.parent.mkdir()
    control.write_text(f'''Package: dartsapp-installer
Version: {version}
Architecture: all
Section: admin
Priority: optional
Maintainer: Axelman8 <noreply@users.noreply.github.com>
Depends: python3 (>= 3.10), python3-tk, apt, ca-certificates, xdg-utils, polkitd | policykit-1, pkexec | policykit-1
Homepage: https://github.com/Axelman8/180-hitters
Description: 180 Hitters graphical installation and recovery
 Adds the signed package source and installs or repairs the darts application
 after administrator approval. Keeps existing players and saved games.
''', encoding='utf-8'); control.chmod(0o644)
    subprocess.run(['dpkg-deb', '--root-owner-group', '--build', str(root), '180-Hitters-Linux-Installer.deb'], check=True)
