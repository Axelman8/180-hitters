"""Denied calibration API: use the native board UI, never weaken access checks."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen
import json,os,subprocess,sys,tempfile,threading,time
from playwright.sync_api import sync_playwright,expect
from test_camera_calibration import native

ROOT=Path(__file__).resolve().parents[1];BASE='http://127.0.0.1:8876'
COMMAND_REFUSED='--command-refused' in sys.argv
class Board(BaseHTTPRequestHandler):
 value=native([]);native_calibrations=0;refused_calibrations=0
 def log_message(self,*args):pass
 def do_GET(self):
  if COMMAND_REFUSED and '/api/config/calibration/' in self.path:
   self.send_response(200);self.end_headers();self.wfile.write(json.dumps({'calibrated':True,'numCams':3,'cams':[]} if self.path.endswith('/geometry') else {}).encode());return
  if self.path=='/api/state':
   self.send_response(200);self.end_headers();self.wfile.write(json.dumps(self.value).encode());return
  if self.path=='/':
   self.send_response(200);self.send_header('Content-Type','text/html');self.send_header('Set-Cookie','board-ui=fixture; HttpOnly; SameSite=Lax; Path=/');self.end_headers()
   self.wfile.write(b'''<!doctype html><title>AutoDarts Board</title><h1>AutoDarts</h1><button id="calibrate">Calibrate</button><button id="test">Test darts</button><p id="status"></p><script>calibrate.onclick=async()=>{const r=await fetch('/api/config/calibration/auto',{method:'POST'});document.querySelector('#status').textContent=r.ok?'Calibration OK':'Refused';};test.onclick=()=>fetch('/api/test',{method:'POST'});</script>''');return
  self.send_error(403)
 def do_POST(self):
  if 'board-ui=fixture' not in self.headers.get('Cookie',''):
   Board.refused_calibrations+=1;self.send_error(403);return
  if self.path=='/api/config/calibration/auto':Board.native_calibrations+=1
  elif self.path=='/api/test':Board.value=native([(20,1),(19,3),(25,2)])
  else:self.send_error(404);return
  self.send_response(204);self.end_headers()

def wait(fn):
 for attempt in range(100):
  if fn():return
  time.sleep(.1)
 raise AssertionError('Expected native calibration condition')

mock=ThreadingHTTPServer(('127.0.0.1',0),Board);threading.Thread(target=mock.serve_forever,daemon=True).start()
with tempfile.TemporaryDirectory() as temp:
 env={**os.environ,'DARTS_AUTODARTS_URL':'http://127.0.0.1:'+str(mock.server_port)}
 process=subprocess.Popen([sys.executable,str(ROOT/'server.py'),'--host','127.0.0.1','--port','8876','--data-file',str(Path(temp)/'match.json')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  time.sleep(.7)
  with sync_playwright() as p:
   browser=p.chromium.launch();page=browser.new_page(viewport={'width':1280,'height':800});errors=[]
   page.on('pageerror',lambda error:errors.append(str(error)))
   page.route('http://127.0.0.1:3180/**',lambda route:route.fulfill(response=route.fetch(url='http://127.0.0.1:'+str(mock.server_port)+route.request.url.split(':3180',1)[1])))
   page.goto(BASE);expect(page.locator('#header-menu')).to_be_visible()
   get=lambda:page.request.get(BASE+'/api/state').json();cam=lambda:page.request.get(BASE+'/api/autoscoring').json()
   state=page.evaluate("async()=>(await import('/engine.js')).newMatch(['Axel','Leen'],501,'double',1,{game:'x01'})")
   assert page.request.post(BASE+'/api/state',data={'revision':get()['revision'],'match':{'state':state,'undo':[]}}).ok
   wait(lambda:cam()['connected'])
   assert page.request.post(BASE+'/api/autoscoring',data={'enabled':True,'recording':False}).ok
   saved=get()['match'];page.locator('.navigation-category[data-menu="nuc"]').click();page.locator('#camera-calibration-nuc').click()
   if COMMAND_REFUSED:
    expect(page.locator('#camera-calibration-native')).to_be_hidden()
    page.locator('#camera-calibration-empty').check();page.locator('#camera-calibration-start').click()
    expect(page.locator('#camera-calibration-status')).to_contain_text('weigert de kalibratieopdracht')
   else:expect(page.locator('#camera-calibration-current')).to_contain_text('HTTP 403')
   expect(page.locator('#camera-calibration-native')).to_be_visible()
   expect(page.locator('#camera-calibration-start')).to_be_disabled()
   if not COMMAND_REFUSED:expect(page.locator('#camera-calibration-native-open')).to_be_disabled()
   page.locator('#camera-calibration-empty').check();page.locator('#camera-calibration-native-open').click()
   expect(page.locator('#camera-native-dialog')).to_be_visible()
   assert not cam()['enabled'] and get()['match']==saved
   frame=page.frame_locator('#camera-native-frame');frame.locator('#calibrate').click()
   for width,height in [(1920,1080),(1280,720),(1024,600),(1080,1920)]:
    page.set_viewport_size({'width':width,'height':height})
    page.frame(url='http://127.0.0.1:3180/').wait_for_function('innerWidth>=960&&innerHeight>=640')
    page.wait_for_function("()=>{const b=document.querySelector('#camera-native-frame').getBoundingClientRect();return b.x>=0&&b.right<=innerWidth+1&&b.bottom<=innerHeight+1}")
    box=page.locator('#camera-native-frame').bounding_box();assert box and box['x']>=0 and box['x']+box['width']<=width+1 and box['y']+box['height']<=height+1,box
   expect(frame.locator('#status')).to_have_text('Calibration OK')
   assert Board.native_calibrations==1 and Board.refused_calibrations==int(COMMAND_REFUSED)
   frame.locator('#test').click();wait(lambda:len(Board.value['throws'])==3)
   page.wait_for_timeout(700);assert not cam()['enabled'] and get()['match']==saved
   page.locator('#camera-native-close').click()
   expect(page.locator('#camera-native-dialog')).to_be_hidden()
   expect(page.locator('#camera-calibration-native-resume')).to_be_disabled()
   expect(page.locator('#camera-calibration-power')).to_be_hidden()
   Board.value=native([]);page.locator('#camera-calibration-native-verified').check()
   page.locator('#camera-calibration-native-resume').click()
   expect(page.locator('#camera-calibration-dialog')).to_be_hidden()
   wait(lambda:cam()['enabled'] and cam()['armed'])
   assert get()['match']==saved and not errors,errors
   print('PASS denied '+('command' if COMMAND_REFUSED else 'status')+' API: native authenticated board UI, empty-board consent, paused input, unscored test darts, return and explicit verified resume; match preserved')
   browser.close()
 finally:process.terminate();process.wait();mock.shutdown();mock.server_close()
