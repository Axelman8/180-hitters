"""Explicit startup/retry stays outside the match lock; no real cameras."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import sys
import tempfile
import threading
import time
import unittest
import importlib.util
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from autodarts_bridge import AutoDartsBridge, dart


class Detector(BaseHTTPRequestHandler):
    reachable = True
    running = False
    starts = 0
    release = threading.Event()
    entered = threading.Event()
    def log_message(self, *args): pass
    def do_GET(self):
        if not self.reachable:
            self.send_error(503); return
        self.send_response(200); self.end_headers()
        self.wfile.write(json.dumps({'running': self.running, 'throws': [], 'status': 'throw'}).encode())
    def do_PUT(self):
        assert self.path == '/api/start'
        Detector.starts += 1; Detector.entered.set(); self.release.wait(3)
        Detector.running = True
        self.send_response(204); self.end_headers()


class Activation(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        Detector.reachable = True; Detector.running = False; Detector.starts = 0
        Detector.release = threading.Event(); Detector.release.set(); Detector.entered = threading.Event()
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Detector)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        self.bridge = AutoDartsBridge(threading.Lock(), Path(self.temp.name), 'http://127.0.0.1:' + str(self.server.server_port))
    def wait(self, stage):
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            if self.bridge.startup['stage'] == stage: return
            time.sleep(.025)
        self.fail(self.bridge.status())
    def activate(self, starter=lambda: None):
        with self.bridge.lock: self.bridge.activate(False, 10, starter)
    def test_slow_camera_start_does_not_lock_game_or_duplicate_start(self):
        Detector.release.clear(); self.addCleanup(Detector.release.set)
        self.activate(); self.assertTrue(Detector.entered.wait(2))
        self.assertTrue(self.bridge.lock.acquire(timeout=.1)); self.bridge.lock.release()
        self.activate(); self.assertEqual(Detector.starts, 1)
        with self.bridge.lock:
            with self.assertRaises(ValueError): self.bridge.start_calibration()
        Detector.release.set(); self.wait('ready')
        self.assertFalse(self.bridge.armed)
    def test_unavailable_detector_can_be_started_once_and_retried_after_error(self):
        Detector.reachable = False
        def fail(): raise RuntimeError('AutoDarts eerst instellen')
        self.activate(fail); self.wait('error')
        self.assertIn('AutoDarts eerst instellen', self.bridge.status()['message'])
        calls = []
        def recover(): calls.append(True); Detector.reachable = True
        self.activate(recover); self.wait('ready')
        self.assertEqual(calls, [True]); self.assertEqual(Detector.starts, 1)
    def test_running_detector_is_not_reset_or_recalibrated(self):
        self.bridge.observe({'running': True, 'status': 'throw', 'throws': []})
        self.activate(lambda: self.fail('Duplicate camera owner'))
        self.assertEqual(self.bridge.startup['stage'], 'ready'); self.assertEqual(Detector.starts, 0)
    def test_off_during_start_stays_off(self):
        Detector.release.clear(); self.addCleanup(Detector.release.set)
        self.activate(); self.assertTrue(Detector.entered.wait(2))
        with self.bridge.lock: self.bridge.configure(False, False, 10)
        Detector.release.set(); time.sleep(.5)
        self.assertFalse(self.bridge.enabled); self.assertFalse(self.bridge.armed)


class MetadataRefresh(unittest.TestCase):
    def test_geometry_retries_when_detection_starts_before_cameras_are_loaded(self):
        bridge = AutoDartsBridge(threading.Lock(), Path('unused'))
        clock = [100]; reads = []; loops = []
        bridge.recording = False
        def fetch(endpoint, *args):
            if endpoint == 'state': return json.dumps({'running':True,'status':'throw','throws':[]}).encode()
            reads.append(endpoint)
            return json.dumps({'calibrated':len(reads)>1,'numCams':3 if len(reads)>1 else 0}).encode()
        def sleep(seconds):
            loops.append(True); clock[0] += 3
            if len(loops)==3: raise StopIteration()
        with patch.object(bridge, 'fetch', side_effect=fetch), patch('autodarts_bridge.time.monotonic', side_effect=lambda:clock[0]), \
             patch('autodarts_bridge.time.sleep', side_effect=sleep):
            with self.assertRaises(StopIteration): bridge.poll()
        self.assertEqual(bridge.status()['calibration']['cameras'], 3)
        self.assertEqual(len(reads), 2)


class TransientPollFailure(unittest.TestCase):
    def setUp(self):
        self.bridge = AutoDartsBridge(threading.Lock(), Path('unused'))
        self.bridge.recording = False
        self.bridge.configure(True, False, 10, wake=False)
        self.empty = {'running': True, 'status': 'throw', 'throws': []}
        self.bridge.observe(self.empty)
        self.assertTrue(self.bridge.armed)
        self.bridge.calibration_geometry = {'numCams': 3, 'calibrated': True}
        self.bridge.calibration_checked = time.monotonic()

    def test_one_timeout_recovers_without_disarming_visit(self):
        first = {'running': True, 'status': 'throw', 'throws': [
            {'segmentNumber': 20, 'multiplier': 1}]}
        second = {'running': True, 'status': 'throw', 'throws': [
            {'segmentNumber': 20, 'multiplier': 1},
            {'segmentNumber': 5, 'multiplier': 1}]}
        self.bridge.observe(first)
        self.bridge.acknowledge(self.bridge.pending[0]['id'], 11)
        responses = [TimeoutError('brief timeout'), json.dumps(second).encode()]
        def sleep(_):
            if not responses:
                raise StopIteration()
        with patch.object(self.bridge, 'fetch', side_effect=lambda *args: responses.pop(0)), \
             patch('autodarts_bridge.time.sleep', side_effect=sleep):
            with self.assertRaises(StopIteration): self.bridge.poll()
        self.assertTrue(self.bridge.enabled)
        self.assertTrue(self.bridge.armed)
        self.assertTrue(self.bridge.connected)
        self.assertEqual(self.bridge.status()['pollError'], '')
        self.assertEqual([event['hit']['number'] for event in self.bridge.pending], [5])

    def test_persistent_failure_pauses_after_three_attempts(self):
        attempts = 0
        def sleep(_):
            nonlocal attempts
            attempts += 1
            if attempts == 3:
                raise StopIteration()
        with patch.object(self.bridge, 'fetch', side_effect=TimeoutError('offline')), \
             patch('autodarts_bridge.time.sleep', side_effect=sleep):
            with self.assertRaises(StopIteration): self.bridge.poll()
        self.assertFalse(self.bridge.armed)
        self.assertFalse(self.bridge.connected)
        self.assertIn('TimeoutError', self.bridge.status()['pollError'])


class BouncerVisit(unittest.TestCase):
    def test_failed_bouncer_counts_as_miss_and_keeps_next_dart_active(self):
        bridge = AutoDartsBridge(threading.Lock(), Path('unused'))
        bridge.configure(True, False, 10, wake=False)
        good = {'segmentNumber': 19, 'multiplier': 1, 'segmentName': 'S19',
                'bouncer': False, 'failed': False}
        # Detection 3 reports both flags on the same bounce-out.
        bounce = {'segmentNumber': 0, 'multiplier': 0, 'segmentName': 'Miss',
                  'bed': 'outside', 'bouncer': True, 'failed': True}
        self.assertEqual(dart(bounce), {'number': 0, 'mult': 1})
        self.assertRaises(ValueError, dart, {**bounce, 'bouncer': False})
        state = lambda throws: {'running': True, 'status': 'throw', 'throws': throws}
        bridge.observe(state([]))
        for revision, throws, expected in (
                (11, [good], {'number': 19, 'mult': 1}),
                (12, [good, bounce], {'number': 0, 'mult': 1}),
                (13, [good, bounce, good], {'number': 19, 'mult': 1})):
            bridge.observe(state(throws))
            self.assertTrue(bridge.armed)
            self.assertEqual(len(bridge.pending), 1)
            self.assertEqual(bridge.pending[0]['hit'], expected)
            bridge.acknowledge(bridge.pending[0]['id'], revision,
                               closed=revision == 13)
        bridge.observe(state([]))
        self.assertEqual(bridge.pending[0]['kind'], 'removed')


class SoftwareStart(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('camera_broker', Path(__file__).resolve().parents[1] / 'system-control.py')
        self.broker = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'pwd': SimpleNamespace()}): spec.loader.exec_module(self.broker)
    def test_existing_system_service_starts_without_a_second_camera_owner(self):
        with patch.object(self.broker.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stdout='loaded')) as run, \
             patch.object(self.broker, 'desktop_session') as desktop, patch.object(self.broker.subprocess, 'Popen') as gui:
            self.broker.camera_software()
            self.assertEqual(run.call_args.args[0], ['systemctl', 'start', '--no-block', 'autodarts.service'])
            desktop.assert_not_called(); gui.assert_not_called()
    def test_user_service_is_started_as_the_desktop_user(self):
        account = SimpleNamespace(pw_name='player', pw_dir='/home/player')
        def result(command, **kw):
            return SimpleNamespace(returncode=0, stdout='not-found' if command[0] == 'systemctl' else 'loaded')
        with patch.object(self.broker.subprocess, 'run', side_effect=result) as run, \
             patch.object(self.broker, 'desktop_session', return_value=(account, {'HOME': '/home/player'})), \
             patch.object(self.broker.subprocess, 'Popen') as gui:
            self.broker.camera_software()
            self.assertIn('player', run.call_args.args[0])
            self.assertEqual(run.call_args.args[0][-4:], ['--user', 'start', '--no-block', 'autodarts.service'])
            gui.assert_not_called()


if __name__ == '__main__': unittest.main()
