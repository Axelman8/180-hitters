"""Native Detection compatibility and isolated calibration jobs; no real cameras."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import json,sys,tempfile,threading,time,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from autodarts_bridge import AutoDartsBridge,dart

def native(hits):
 return {'connected':True,'running':True,'status':'takeout' if len(hits)==3 else 'throw','throws':[{'segmentNumber':n,'multiplier':m,'segmentName':'S'+str(n),'bed':'SingleInner','failed':False} for n,m in hits]}

class Detector(BaseHTTPRequestHandler):
 posts=[];starts=0;failure='';release=threading.Event();transient=False;value=native([])
 def log_message(self,*args):pass
 def do_GET(self):
  if self.failure=='backup' and self.path.endswith('/ellipses'):self.send_error(500);return
  if self.failure in ('settings403','both403') and '/config/calibration/' in self.path:self.send_error(403);return
  if self.failure=='ellipses403' and self.path.endswith('/ellipses'):self.send_error(403);return
  if self.failure=='both403' and self.path=='/api/system':self.send_error(403);return
  if self.path=='/api/system':
   self.send_response(200);self.end_headers();self.wfile.write(json.dumps({'calibration':{'calibrated':True,'numCams':3,'cams':[{}, {}, {}]},'config':{'accountSecret':'must-not-be-exported'}}).encode());return
  value=self.value if self.path=='/api/state' else {'calibrated':bool(self.value['running']),'numCams':3 if self.value['running'] else 0,'cams':[]} if self.path.endswith('/geometry') else {'0':{},'1':{},'2':{}}
  self.send_response(200);self.end_headers();self.wfile.write(json.dumps(value).encode())
 def do_PUT(self):
  assert self.path=='/api/start';Detector.starts+=1;Detector.value=native([])
  self.send_response(204);self.end_headers()
 def do_POST(self):
  Detector.posts.append((self.path,self.headers.get('Content-Type'),self.rfile.read(int(self.headers.get('Content-Length','0')))))
  self.release.wait(3)
  if self.failure in ('post','post403'):self.send_error(403 if self.failure=='post403' else 500);return
  if self.transient and len(self.posts)==1:self.send_error(400);return
  self.send_response(204);self.end_headers()

class CalibrationTest(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.server=ThreadingHTTPServer(('127.0.0.1',0),Detector);threading.Thread(target=cls.server.serve_forever,daemon=True).start()
 @classmethod
 def tearDownClass(cls):cls.server.shutdown();cls.server.server_close()
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  Detector.posts=[];Detector.starts=0;Detector.value=native([]);Detector.failure='';Detector.transient=False;Detector.release=threading.Event();Detector.release.set()
  self.bridge=AutoDartsBridge(threading.Lock(),Path(self.temp.name)/'observations','http://127.0.0.1:'+str(self.server.server_port))
  self.bridge.observe(native([]));self.bridge.configure(True,False,7);self.bridge.observe(native([]))
 def wait(self,stage):
  end=time.monotonic()+6
  while time.monotonic()<end:
   if self.bridge.calibration['stage']==stage:return
   time.sleep(.02)
  self.fail(self.bridge.status())
 def test_flat_and_nested_darts_and_lowercase_visits(self):
  b=self.bridge;b.observe(native([(2,1)]));self.assertEqual(b.pending[0]['hit'],{'number':2,'mult':1})
  self.assertEqual(b.latest['numThrows'],1);self.assertEqual(b.latest['status'],'Throw')
  b.observe(native([(2,1)]));self.assertEqual(len(b.pending),1)
  b.observe(native([(2,1),(20,2),(25,2)]));self.assertEqual(len(b.pending),3)
  b.observe(native([]));self.assertEqual(b.pending[-1]['kind'],'removed')
  self.assertEqual(dart({'segment':{'number':20,'multiplier':3}}),{'number':20,'mult':3})
  self.assertEqual(dart({'segmentNumber':20,'multiplier':0,'bed':'Outside'}),{'number':0,'mult':1})
  with self.assertRaises(ValueError):dart({'segmentNumber':20,'multiplier':1,'failed':True})
  b.observe({**native([]),'numThrows':2});self.assertFalse(b.armed)
 def test_calibration_backs_up_retries_and_never_scores_test_darts(self):
  Detector.transient=True;saved=[]
  with self.bridge.lock:self.bridge.start_calibration(lambda:saved.append(False))
  self.wait('testing');self.assertEqual(saved,[False]);self.assertFalse(self.bridge.enabled)
  self.assertEqual(len(Detector.posts),2)
  self.assertTrue(all(path=='/api/config/calibration/auto' and kind is None and body==b'' for path,kind,body in Detector.posts))
  folders=list((Path(self.temp.name)/'camera-calibration-backups').iterdir());self.assertEqual(len(folders),1)
  self.assertEqual(json.loads((folders[0]/'geometry.json').read_text())['numCams'],3)
  self.bridge.observe(native([(20,1),(19,3),(25,2)]));self.assertFalse(self.bridge.pending)
  self.assertEqual(self.bridge.calibration_status()['testHits'],[{'number':20,'mult':1},{'number':19,'mult':3},{'number':25,'mult':2}])
  self.bridge.configure(True,False,7);self.assertFalse(self.bridge.armed)
  self.bridge.observe(native([]));self.assertTrue(self.bridge.armed);self.assertFalse(self.bridge.pending)
 def test_busy_duplicate_and_resume_rejected(self):
  Detector.release.clear()
  try:
   with self.bridge.lock:self.bridge.start_calibration()
   with self.assertRaises(ValueError):self.bridge.start_calibration()
   with self.assertRaises(ValueError):self.bridge.configure(True,False,7)
   with self.assertRaises(ValueError):self.bridge.reset_detector()
  finally:Detector.release.set();self.wait('testing')
  self.assertEqual(len(Detector.posts),1)
 def test_board_not_empty_does_not_disable_existing_input(self):
  self.bridge.observe(native([(1,1)]))
  with self.assertRaises(ValueError):self.bridge.start_calibration()
  self.assertTrue(self.bridge.enabled);self.assertFalse(Detector.posts)
 def test_backup_failure_never_requests_calibration(self):
  Detector.failure='backup'
  with self.bridge.lock:self.bridge.start_calibration()
  self.wait('error');self.assertFalse(Detector.posts);self.assertFalse(self.bridge.enabled)
 def test_error_keeps_scoring_off(self):
  Detector.failure='post'
  with self.bridge.lock:self.bridge.start_calibration()
  self.wait('error');self.assertFalse(self.bridge.enabled);self.assertIn('500',self.bridge.calibration['message'])
 def test_restart_resumes_stopped_detector_without_calibrating(self):
  self.bridge.observe({**native([]),'running':False,'status':'stopped'})
  self.bridge.reset_detector();self.assertEqual(Detector.starts,1);self.assertFalse(Detector.posts)
  self.assertEqual(self.bridge.calibration['stage'],'idle');self.assertFalse(self.bridge.armed)
  self.bridge.observe(native([]));self.assertTrue(self.bridge.armed)
 def test_calibration_can_wake_stopped_detector(self):
  Detector.value={**native([]),'running':False,'status':'stopped'};self.bridge.observe(Detector.value)
  with self.bridge.lock:self.bridge.start_calibration()
  self.wait('testing');self.assertEqual(Detector.starts,1);self.assertEqual(len(Detector.posts),1);self.assertFalse(self.bridge.enabled)
  folder=next((Path(self.temp.name)/'camera-calibration-backups').iterdir())
  self.assertEqual(json.loads((folder/'geometry.json').read_text())['numCams'],3,'Back up the loaded saved calibration, not the stopped detector runtime')
 def test_settings_read_403_uses_runtime_status_and_calibrates(self):
  Detector.failure='settings403'
  status=self.bridge.read_calibration();self.assertTrue(status['calibrated']);self.assertEqual(status['cameras'],3)
  with self.bridge.lock:self.bridge.start_calibration()
  self.wait('testing');self.assertEqual(len(Detector.posts),1);self.assertFalse(self.bridge.enabled)
  folder=next((Path(self.temp.name)/'camera-calibration-backups').iterdir())
  manifest=json.loads((folder/'snapshot.json').read_text());self.assertEqual(manifest['source'],'runtime')
  self.assertEqual(manifest['unavailable'],['settings/ellipses']);self.assertFalse((folder/'ellipses.json').exists())
  self.assertNotIn('must-not-be-exported',''.join(p.read_text() for p in folder.iterdir()))
  self.assertEqual(json.loads((folder/'geometry.json').read_text())['numCams'],3)
 def test_refused_runtime_status_does_not_attempt_calibration(self):
  Detector.failure='both403'
  with self.assertRaisesRegex(ValueError,'weigert de lokale kalibratiestatus'):self.bridge.read_calibration()
  with self.bridge.lock:self.bridge.start_calibration()
  self.wait('error');self.assertFalse(Detector.posts);self.assertFalse(self.bridge.enabled)
 def test_missing_or_malformed_runtime_status_never_confirms_calibration(self):
  Detector.failure='settings403';fetch=self.bridge.fetch
  for value in [{}, {'calibration':{'calibrated':'true','numCams':3,'cams':[{}, {}, {}]}},
                {'calibration':{'calibrated':True,'numCams':3,'cams':[]}}]:
   def response(endpoint,*args):return json.dumps(value).encode() if endpoint=='system' else fetch(endpoint,*args)
   with self.subTest(value=value),patch.object(self.bridge,'fetch',response):
    with self.assertRaisesRegex(ValueError,'geen ondersteunde kalibratiestatus'):self.bridge.read_calibration()
  with patch.object(self.bridge,'fetch',response):
   with self.bridge.lock:self.bridge.start_calibration()
   self.wait('error');self.assertFalse(Detector.posts);self.assertFalse(self.bridge.enabled)
 def test_runtime_uncalibrated_board_is_not_reported_as_calibrated(self):
  Detector.failure='settings403';fetch=self.bridge.fetch
  def response(endpoint,*args):
   return json.dumps({'calibration':{'calibrated':False,'numCams':3,'cams':[{}, {}, {}]}}).encode() if endpoint=='system' else fetch(endpoint,*args)
  with patch.object(self.bridge,'fetch',response):
   status=self.bridge.read_calibration();self.assertIs(status['calibrated'],False);self.assertEqual(status['cameras'],3)
  self.assertFalse(Detector.posts)
 def test_detection3_per_camera_readiness_in_settings_and_runtime(self):
  fetch=self.bridge.fetch
  geometry={'numCams':3,'cams':[{'calibrated':True,'calibrating':False,'fitFailed':False} for _ in range(3)]}
  for source in ('settings','runtime'):
   self.bridge.calibration_source=''
   Detector.failure='settings403' if source=='runtime' else ''
   def response(endpoint,*args):
    if endpoint=='system':return json.dumps({'calibration':geometry,'config':{'accountSecret':'must-not-be-exported'}}).encode()
    if endpoint=='config/calibration/geometry' and source=='settings':return json.dumps(geometry).encode()
    return fetch(endpoint,*args)
   with self.subTest(source=source),patch.object(self.bridge,'fetch',response):
    status=self.bridge.read_calibration();self.assertIs(status['calibrated'],True);self.assertEqual(status['cameras'],3)
    self.assertNotIn('must-not-be-exported',json.dumps(status))
  with patch.object(self.bridge,'fetch',response):
   with self.bridge.lock:self.bridge.start_calibration()
   self.wait('testing');self.assertEqual(len(Detector.posts),1);self.assertFalse(self.bridge.enabled)
 def test_detection3_incomplete_camera_is_not_ready(self):
  fetch=self.bridge.fetch
  for change in ({'calibrated':False},{'calibrating':True},{'fitFailed':True}):
   cameras=[{'calibrated':True} for _ in range(3)];cameras[1].update(change)
   def response(endpoint,*args):return json.dumps({'numCams':3,'cams':cameras}).encode() if endpoint=='config/calibration/geometry' else fetch(endpoint,*args)
   with self.subTest(change=change),patch.object(self.bridge,'fetch',response):
    self.assertIs(self.bridge.read_calibration()['calibrated'],False)
 def test_detection3_malformed_camera_flags_never_confirm_readiness(self):
  fetch=self.bridge.fetch;Detector.failure='settings403'
  for cameras in ([{'calibrated':'true'}]*3,[{'calibrated':True,'fitFailed':'false'}]*3,[{}, {}, {}],[{'calibrated':True}]):
   def response(endpoint,*args):return json.dumps({'calibration':{'numCams':3,'cams':cameras}}).encode() if endpoint=='system' else fetch(endpoint,*args)
   with self.subTest(cameras=cameras),patch.object(self.bridge,'fetch',response):
    with self.assertRaisesRegex(ValueError,'geen ondersteunde kalibratiestatus'):self.bridge.read_calibration()
 def test_ellipse_settings_refused_saves_annotated_runtime_snapshot(self):
  Detector.failure='ellipses403'
  with self.bridge.lock:self.bridge.start_calibration()
  self.wait('testing');folder=next((Path(self.temp.name)/'camera-calibration-backups').iterdir())
  self.assertTrue((folder/'runtime-calibration.json').exists());self.assertFalse((folder/'ellipses.json').exists())
 def test_refused_calibration_command_is_not_retried_or_reported_as_success(self):
  Detector.failure='post403'
  with self.bridge.lock:self.bridge.start_calibration()
  self.wait('error');self.assertEqual(len(Detector.posts),1)
  self.assertIn('weigert de kalibratieopdracht',self.bridge.calibration['message']);self.assertFalse(self.bridge.enabled)

if __name__=='__main__':unittest.main()
