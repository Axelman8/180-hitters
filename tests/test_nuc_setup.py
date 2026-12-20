"""Installer rehearsals: no real sudo, package changes, account linking or cameras."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    module = importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


setup = load('nuc_setup', 'packaging/nuc-setup.py')
builder = load('nuc_setup_builder', 'packaging/build-nuc-installer.py')
updater = load('existing_updater', 'autodarts-update.py')


def manifest():
    name = 'autodarts_3.0.2_linux-amd64.tar.gz'
    return {'track': 'stable', 'platforms': {'linux-amd64': {'version': '3.0.2', 'files': [
        {'name': name, 'url': 'https://releases.autodarts.com/headless/downloads/' + name}]}}}


class NucSetup(unittest.TestCase):
    def test_generated_command_is_one_complete_script(self):
        with tempfile.TemporaryDirectory() as name:
            script = builder.build(Path(name) / 'install.sh')
            text = script.read_text()
            self.assertNotIn('\r', text)
            self.assertIn('sudo apt-get install -y python3', text)
            subprocess.run(['bash', '-n', str(script)], check=True)
            reply = subprocess.run(['bash', str(script), '--help'], capture_output=True, text=True, check=True)
            self.assertIn('--check', reply.stdout)

    def test_connected_oauth_board_does_not_require_an_api_key(self):
        self.assertTrue(setup.linked({'connected': True}, {'auth': {'boardId': 'own-board', 'apiKey': ''}}))
        self.assertFalse(setup.linked({'connected': False}, {'auth': {'boardId': 'own-board'}}))
        self.assertFalse(setup.linked({'connected': True}, {'auth': {}}))

    def test_existing_signin_is_never_replaced_or_opened_again(self):
        with tempfile.TemporaryDirectory() as name:
            instance = setup.Setup(Path(name))
            with patch.object(setup, 'local', side_effect=[{'connected': True}, {'auth': {'boardId': 'own-board', 'apiKey': ''}}]), \
                    patch.object(setup.subprocess, 'Popen') as browser:
                self.assertTrue(instance.pair())
                browser.assert_not_called()

    def test_unfinished_link_is_not_reported_as_completed(self):
        with tempfile.TemporaryDirectory() as name:
            instance = setup.Setup(Path(name))
            with patch.object(setup, 'local', return_value={}), contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertFalse(instance.pair(no_browser=True, timeout=0))
            self.assertIn('Sign in', output.getvalue())
            self.assertIn('auth.autodarts.com/link', output.getvalue())
            self.assertIn('nog niet afgerond', output.getvalue())

    def test_pending_dart_and_calibration_stop_before_package_changes(self):
        for state, camera in [({'draft': {'hits': [20]}}, {}), ({}, {'pending': {'kind': 'dart'}}),
                              ({}, {'calibration': {'stage': 'testing'}})]:
            with patch.object(setup, 'local', side_effect=[state, camera]), self.assertRaises(RuntimeError):
                setup.check_idle()

    def test_foreign_download_manifest_is_rejected(self):
        document = manifest();document['platforms']['linux-amd64']['files'][0]['url'] = 'https://example.com/autodarts.tar.gz'
        with tempfile.TemporaryDirectory() as name, patch.object(setup, 'get', return_value=json.dumps(document).encode()):
            with self.assertRaises(RuntimeError):setup.Setup(Path(name)).versions()

    def rehearse(self, current, expected_install):
        with tempfile.TemporaryDirectory() as name:
            home = Path(name);instance = setup.Setup(home)
            # Use a real temporary canonical executable; only process/command I/O is simulated.
            binary = home / '.local/share/autodarts/autodarts';binary.parent.mkdir(parents=True);binary.touch()
            instance.cli = binary
            config = home / '.config/autodarts';config.mkdir(parents=True)
            (config / 'calibration.json').write_text('private-own-calibration')
            calls = [];value = {'version': current}
            def execute(args, **options):
                calls.append(args)
                if args[0] == 'bash':value['version'] = '3.0.2'
                text = value['version'] if '--version' in args else 'not-found' if 'LoadState' in args else '123' if 'MainPID' in args else ''
                return SimpleNamespace(returncode=0, stdout=text, stderr='')
            original = os.path.samefile
            def same(first, second):
                return True if str(first).startswith('/proc/') else original(first, second)
            with patch.object(setup, 'command', side_effect=execute), patch.object(instance, 'user_bus'), \
                    patch.object(setup, 'get', side_effect=lambda url: b'#!/bin/bash\n' if url == setup.OFFICIAL else json.dumps(manifest()).encode()), \
                    patch.object(setup, 'local', return_value={'running': False}), patch.object(setup, 'owns_port', return_value=True), \
                    patch.object(setup.os.path, 'samefile', side_effect=same):
                self.assertEqual(instance.install_detector(), '3.0.2')
            self.assertEqual(any(c[0] == 'bash' for c in calls), expected_install)
            self.assertTrue((home / '.config/180-hitters/prefer-headless').is_file())
            self.assertIn('ExecStart=%h/.local/bin/autodarts run', (home / '.config/systemd/user/autodarts.service').read_text())
            self.assertEqual((config / 'calibration.json').read_text(), 'private-own-calibration')
            if expected_install:self.assertEqual((instance.backup / '.config/autodarts/calibration.json').read_text(), 'private-own-calibration')

    def test_first_install_uses_official_headless_and_preserves_own_data(self):
        self.rehearse('', True)

    def test_old_headless_is_upgraded_and_runtime_is_checked(self):
        self.rehearse('2.1.1', True)

    def test_current_headless_is_not_downloaded_again(self):
        self.rehearse('3.0.2', False)

    def test_unrelated_listener_is_not_reported_as_success(self):
        with tempfile.TemporaryDirectory() as name:
            proc = Path(name);(proc / 'net').mkdir();(proc / '123/fd').mkdir(parents=True)
            (proc / 'net/tcp').write_text('header\n0: 00000000:0C6C 00000000:0000 0A 0 0 0 1000 0 456\n')
            (proc / 'net/tcp6').write_text('header\n')
            (proc / '123/fd/7').symlink_to('socket:[999]')
            self.assertFalse(setup.owns_port('123', proc))
            (proc / '123/fd/7').unlink();(proc / '123/fd/7').symlink_to('socket:[456]')
            self.assertTrue(setup.owns_port('123', proc))

    def test_wrong_archive_key_cannot_authorize_the_package_source(self):
        with tempfile.TemporaryDirectory() as name:
            calls = []
            def execute(args, **options):
                calls.append(args)
                return SimpleNamespace(returncode=0, stdout='fpr:::::::::WRONG:\n' if args[0] == 'gpg' else '', stderr='')
            with patch.object(setup, 'command', side_effect=execute), patch.object(setup, 'get', return_value=b'wrong-key'):
                with self.assertRaisesRegex(RuntimeError, 'uitgeverssleutel'):setup.Setup(Path(name)).install_app()
            self.assertFalse(any(c[:2] == ['sudo', 'install'] for c in calls))

    def test_installed_package_must_also_be_the_active_version(self):
        with tempfile.TemporaryDirectory() as name:
            calls = []
            def execute(args, **options):
                calls.append(args)
                text = 'fpr:::::::::' + setup.FINGERPRINT + ':\n' if args[0] == 'gpg' else ''
                return SimpleNamespace(returncode=1 if args[:3] == ['sudo', 'test', '-L'] else 0, stdout=text, stderr='')
            with patch.object(setup, 'command', side_effect=execute), patch.object(setup, 'get', return_value=b'publisher-key'), \
                    patch.object(setup, 'installed_app', return_value='1.9.91'), patch.object(setup, 'local', side_effect=[{'runningVersion': '1.9.90'}, {'runningVersion': '1.9.91'}]):
                self.assertEqual(setup.Setup(Path(name)).install_app(), '1.9.91')
            self.assertIn(['sudo', 'systemctl', 'restart', 'dartsapp.service'], calls)
            self.assertFalse(any('--reinstall' in call for call in calls))
            with patch.object(setup, 'command', side_effect=execute), patch.object(setup, 'get', return_value=b'publisher-key'), \
                    patch.object(setup, 'installed_app', return_value='1.9.91'), patch.object(setup, 'local', return_value={'runningVersion': '1.9.90'}), \
                    patch.object(setup.time, 'monotonic', side_effect=[0, 1, 42]), patch.object(setup.time, 'sleep'):
                with self.assertRaisesRegex(RuntimeError, 'actieve versie wijkt af'):setup.Setup(Path(name)).install_app()

    def test_auto_updater_prefers_the_provisioned_engine_not_an_unused_desktop(self):
        with tempfile.TemporaryDirectory() as name:
            home = Path(name);binary = home / '.local/share/autodarts/autodarts';binary.parent.mkdir(parents=True);binary.touch()
            cli = home / '.local/bin/autodarts';cli.parent.mkdir(parents=True);cli.symlink_to(binary)
            image = cli.with_name('autodarts-desktop.AppImage');image.touch()
            flag = home / '.config/180-hitters/prefer-headless';flag.parent.mkdir(parents=True);flag.touch()
            with patch.object(updater.subprocess, 'run', return_value=SimpleNamespace(stdout='3.0.2')), \
                    patch.object(updater, 'desktop_version', return_value='1.0.7'):
                self.assertEqual(updater.identify(home)[0], 'headless')
                self.assertEqual(updater.identify(home, 'desktop')[0], 'desktop')

    def test_existing_kiosk_orientation_and_autostart_are_preserved(self):
        with tempfile.TemporaryDirectory() as name:
            home = Path(name);instance = setup.Setup(home)
            autostart = home / '.config/autostart';autostart.mkdir(parents=True)
            entry = autostart / '180-hitters.desktop';entry.write_text('custom launcher and orientation')
            launcher = home / '.local/bin/180-hitters-kiosk';launcher.parent.mkdir(parents=True)
            launcher.write_text('custom xrandr configuration')
            old = autostart / 'autodarts-browser.desktop';old.write_text('Hidden=true\n')
            calls = []
            def execute(args, **options):
                calls.append(args)
                return SimpleNamespace(returncode=0, stdout='', stderr='')
            with patch.object(setup, 'command', side_effect=execute), patch.object(setup, 'local', return_value={'running': True}):
                instance.desktop();instance.desktop()
            self.assertEqual(entry.read_text(), 'custom launcher and orientation')
            self.assertEqual(launcher.read_text(), 'custom xrandr configuration')
            self.assertEqual(old.read_text(), 'Hidden=true\n')
            self.assertNotIn(['sudo', 'systemctl', 'start', '180-hitters-camera-50hz.service'], calls)


if __name__ == '__main__':unittest.main()
