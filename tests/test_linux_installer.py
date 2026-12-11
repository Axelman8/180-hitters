"""Scoped source repair, administrator-only install and truthful readiness."""
from pathlib import Path
from unittest.mock import patch
import importlib.util
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('installer', ROOT / 'packaging/linux-installer.py')
installer = importlib.util.module_from_spec(spec); spec.loader.exec_module(installer)


class Installer(unittest.TestCase):
    def test_source_registration_is_scoped_repeatable_and_keeps_old_config(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'etc/apt/sources.list.d/180-hitters.sources'
            source.parent.mkdir(parents=True); source.write_text('broken previous source')
            installer.register_source(root, ROOT / 'packaging/linux-signing')
            self.assertIn('Signed-By: /usr/share/keyrings/', source.read_text())
            self.assertNotIn('trusted=yes', source.read_text())
            backups = root / 'var/lib/dartsapp-installation/source-backups'
            self.assertEqual(len(list(backups.iterdir())), 1)
            installer.register_source(root, ROOT / 'packaging/linux-signing')
            self.assertEqual(len(list(backups.iterdir())), 1)
    def test_non_admin_cannot_install(self):
        with patch.object(installer.os, 'geteuid', return_value=1000, create=True), patch.object(installer, 'checked') as command:
            with self.assertRaises(RuntimeError): installer.install()
            command.assert_not_called()
    def test_install_checks_running_version_and_keeps_signature_checks(self):
        commands = []; messages = []
        with patch.object(installer.os, 'geteuid', return_value=0, create=True), \
             patch.object(installer, 'register_source', return_value=Path('/etc/apt/sources.list.d/180-hitters.sources')), \
             patch.object(installer, 'checked', side_effect=lambda command, **kw: commands.append(command)), \
             patch.object(installer, 'installed_version', return_value='1.9.63'), \
             patch.object(installer, 'running_version', side_effect=['1.9.26', '1.9.63']), \
             patch.object(installer.time, 'sleep'), patch.object(installer, 'emit', side_effect=lambda message, **kw: messages.append(kw)):
            installer.install()
        self.assertEqual(commands[-1][-1], 'dartsapp')
        self.assertEqual(commands[0], ['apt-get', '--no-list-cleanup', 'update'])
        self.assertIn('APT::Update::Error-Mode=any', commands[1])
        self.assertIn('--no-list-cleanup', commands[1])
        self.assertFalse(any('unauthenticated' in str(command) for command in commands))
        self.assertTrue(messages[-1]['complete'])


if __name__ == '__main__': unittest.main()
