"""Complete calibration on the NUC screen, without any Android/phone bridge."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen
import json,os,subprocess,sys,tempfile,threading,time
from playwright.sync_api import sync_playwright,expect
from test_camera_calibration import native

ROOT=Path(__file__).resolve().parents[1];BASE='http://127.0.0.1:8887'
RUNTIME_ONLY='--runtime-status' in sys.argv
class Detector(BaseHTTPRequestHandler):
 value=native([]);calibrations=0;starts=0
 def log_message(self,*args):pass
 def do_GET(self):
  if RUNTIME_ONLY and '/config/calibration/' in self.path:self.send_error(403);return
  if self.path=='/api/system':
   self.send_response(200);self.end_headers();self.wfile.write(json.dumps({'calibration':{'calibrated':True,'numCams':3,'cams':[{}, {}, {}]}}).encode());return
  value=self.value if self.path=='/api/state' else {'calibrated':True,'numCams':3,'cams':[]} if self.path.endswith('/geometry') else {'0':{},'1':{},'2':{}}
  self.send_response(200);self.end_headers();self.wfile.write(json.dumps(value).encode())
 def do_POST(self):
  assert self.path=='/api/config/calibration/auto' and self.headers.get('Content-Type') is None
  assert not self.rfile.read(int(self.headers.get('Content-Length','0')))
  Detector.calibrations+=1;self.send_response(204);self.end_headers()
 def do_PUT(self):
  assert self.path=='/api/start';Detector.starts+=1;Detector.value=native([])
  self.send_response(204);self.end_headers()

def wait(fn):
 end=time.monotonic()+12
 while time.monotonic()<end:
  if fn():return
  time.sleep(.05)
 raise AssertionError('Expected camera state was not reached')

mock=ThreadingHTTPServer(('127.0.0.1',0),Detector);threading.Thread(target=mock.serve_forever,daemon=True).start()
with tempfile.TemporaryDirectory() as temp:
 env={**os.environ,'DARTS_AUTODARTS_URL':'http://127.0.0.1:'+str(mock.server_port)}
 server=subprocess.Popen([sys.executable,str(ROOT/'server.py'),'--host','127.0.0.1','--port','8887','--data-file',str(Path(temp)/'match.json')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  wait(lambda:__import__('socket').socket().connect_ex(('127.0.0.1',8887))==0)
  with sync_playwright() as p:
   browser=p.chromium.launch();page=browser.new_page(viewport={'width':1920,'height':1080});errors=[]
   page.on('pageerror',lambda error:errors.append(str(error)));page.goto(BASE)
   assert page.evaluate('typeof window.DartsAndroid')=='undefined'
   get=lambda:page.request.get(BASE+'/api/state').json()
   cam=lambda:page.request.get(BASE+'/api/autoscoring').json()
   wait(lambda:cam()['connected'])
   # No game and cameras off: the local menu entry must remain reachable.
   page.locator('.navigation-category[data-menu="nuc"]').click();page.locator('#camera-calibration-nuc').click()
   expect(page.locator('#camera-calibration-dialog')).to_be_visible()
   expect(page.locator('#camera-calibration-power')).to_be_visible()
   expect(page.locator('#camera-calibration-start')).to_be_disabled();assert Detector.calibrations==0
   page.locator('#camera-calibration-power').click()
   expect(page.locator('#camera-calibration-power')).to_be_hidden(timeout=12000)
   assert cam()['enabled'] and Detector.calibrations==0
   # Keep a finished match behind the wizard: synchronization must not cover
   # it with the winner dialog while calibrating or checking test darts.
   old=page.evaluate("async()=>{const {newMatch,applyTurn}=await import('/engine.js');return applyTurn(newMatch(['NUC A','NUC B'],1,'single',1,{game:'x01'}),{score:1,darts:1})}")
   result=page.request.post(BASE+'/api/state',data={'revision':get()['revision'],'match':{'state':old,'undo':[]}});assert result.ok
   page.evaluate("data=>document.dispatchEvent(new CustomEvent('resume-saved-match',{detail:data}))",result.json())
   expect(page.locator('#camera-calibration-dialog')).to_be_visible();expect(page.locator('#result-dialog')).to_be_hidden()
   saved=get()['match'];page.locator('#camera-calibration-empty').check();page.locator('#camera-calibration-start').click()
   wait(lambda:cam()['calibration']['stage']=='testing');assert Detector.calibrations==1
   assert get()['match']==saved and not cam()['enabled']
   page.locator('#camera-calibration-close').click()
   if not page.locator('#header-menu').is_visible():page.locator('#toggle-toolbar').click()
   if not page.locator('#camera-calibration-nuc').is_visible():page.locator('.navigation-category[data-menu="nuc"]').click()
   page.locator('#camera-calibration-nuc').click()
   expect(page.locator('#camera-calibration-test')).to_be_visible()
   expect(page.locator('#camera-calibration-power')).to_be_hidden()
   expect(page.locator('#camera-calibration-resume')).to_be_disabled()
   Detector.value=native([(20,1),(19,3),(25,2)])
   expect(page.locator('#camera-calibration-darts span')).to_have_text(['20','T19','BB'],timeout=8000)
   assert get()['match']==saved
   for width,height in [(1920,1080),(1080,1920),(1024,600),(744,1100),(393,852),(320,640)]:
    page.set_viewport_size({'width':width,'height':height});assert page.locator('#camera-calibration-dialog').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
    for selector in ['#camera-game-toggle','#camera-calibration-open','#toggle-toolbar']:
     box=page.locator(selector).bounding_box();assert box and box['x']>=0 and box['x']+box['width']<=width+1,box
   page.set_viewport_size({'width':1920,'height':1080});page.screenshot(path=str(ROOT/'.repair-check/nuc-calibration66.png'))
   page.locator('#camera-calibration-verified').check();page.locator('#camera-calibration-resume').click()
   expect(page.locator('#camera-calibration-dialog')).to_be_hidden();wait(lambda:cam()['enabled'])
   assert get()['match']==saved and not cam()['armed']
   Detector.value=native([]);wait(lambda:cam()['calibration']['detectorStatus']=='Throw');assert get()['match']==saved and not cam()['armed']
   assert not errors,errors;browser.close()
   print('PASS NUC-only calibration: no phone, no game required, local camera start, empty-board consent, preserved match, reopen test stage, unscored test darts, explicit resume and six header sizes', 'with settings HTTP403 and runtime status' if RUNTIME_ONLY else 'with settings status')
 finally:server.terminate();server.wait();mock.shutdown();mock.server_close()
