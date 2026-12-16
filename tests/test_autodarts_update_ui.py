"""NUC and Bluetooth-phone update controls, using an isolated fake worker."""
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json,os,subprocess,sys,tempfile,threading,time
from playwright.sync_api import sync_playwright,expect
from test_camera_calibration import native
ROOT=Path(__file__).resolve().parents[1];BASE='http://127.0.0.1:8886'
class Detector(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_GET(self):
  value=native([]) if self.path=='/api/state' else {'calibrated':True,'numCams':3,'cams':[]}
  self.send_response(200);self.end_headers();self.wfile.write(json.dumps(value).encode())
mock=ThreadingHTTPServer(('127.0.0.1',0),Detector);threading.Thread(target=mock.serve_forever,daemon=True).start()
with tempfile.TemporaryDirectory() as temp:
 folder=Path(temp)
 fixture=(ROOT/'server.py').read_text(encoding='utf-8').replace('root = Path(__file__).parent','root = Path('+repr(str(ROOT))+')').replace('import sys\n','import sys\nsys.path.insert(0,'+repr(str(ROOT))+')\n')
 i=fixture.index('def desktop_environment():')
 fixture=fixture[:i]+'''_real_system_control=system_control
_update={'available':True,'busy':False,'state':'idle','selection':'auto','mode':'headless','message':'Controleer AutoDarts.'}
_update_until=0
def system_control(action):
    global _update_until
    if action.startswith('autodarts-check'):
        selection=action.rsplit('-',1)[1] if action!='autodarts-check' else 'auto'
        _update.update(state='checked',selection=selection,mode='desktop' if selection=='desktop' else 'headless',installedVersion='1.0.7' if selection=='desktop' else '2.1.1',latestVersion='3.0.1',updateAvailable=True)
    elif action.startswith('autodarts-update'):_update_until=time.monotonic()+2;_update.update(state='installing',busy=True,message='AutoDarts installeren...')
    elif action!='autodarts-status':return _real_system_control(action)
    if _update_until and time.monotonic()>=_update_until:_update_until=0;_update.update(state='restart-required' if _update['mode']=='desktop' else 'updated',busy=False,installedVersion='3.0.1',updateAvailable=False,message='Desktop-bestand gecontroleerd. Sluit het oude venster en open Autodarts Desktop via het Ubuntu-appmenu.' if _update['mode']=='desktop' else 'Bijgewerkt. Controleer cameras en kies Camera aan.')
    return dict(_update)
def system_update_busy():return _update_until>time.monotonic()

'''+fixture[i:]
 script=folder/'server.py';script.write_text(fixture,encoding='utf-8')
 process=subprocess.Popen([sys.executable,str(script),'--host','127.0.0.1','--port','8886','--data-file',str(folder/'match.json')],env={**os.environ,'DARTS_AUTODARTS_URL':'http://127.0.0.1:'+str(mock.server_port)},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  time.sleep(.8)
  with sync_playwright() as p:
   browser=p.chromium.launch();page=browser.new_page(viewport={'width':1280,'height':800});errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
   page.goto(BASE);expect(page.locator('#header-menu')).to_be_visible()
   get=lambda:page.request.get(BASE+'/api/state').json();cam=lambda:page.request.get(BASE+'/api/autoscoring').json()
   state=page.evaluate("async()=>(await import('/engine.js')).newMatch(['Axel','Leen'],501,'double',1,{game:'x01'})")
   assert page.request.post(BASE+'/api/state',data={'revision':get()['revision'],'match':{'state':state,'undo':[]}}).ok
   saved=get()['match'];page.locator('.navigation-category[data-menu="nuc"]').click();page.locator('#autodarts-updater-open').click()
   expect(page.locator('#autodarts-updater-dialog')).to_be_visible();page.locator('#autodarts-updater-check').click()
   expect(page.locator('#autodarts-updater-versions')).to_contain_text('3.0.1')
   expect(page.locator('#autodarts-updater-install')).to_be_disabled()
   # Backend independently enforces consent and a finished turn.
   body={'mode':'install','revision':get()['revision']}
   assert page.request.post(BASE+'/api/autodarts/update',data=body).status==409
   assert page.request.post(BASE+'/api/system/action',data={'action':'autodarts-update'}).status==400
   assert page.request.post(BASE+'/api/system/action',data={'action':'autodarts-update-desktop'}).status==400
   assert page.request.post(BASE+'/api/autodarts/update',data={'mode':'check','installation':'/tmp/untrusted'}).status==400
   assert page.request.post(BASE+'/api/draft',data={'revision':get()['revision'],'owner':'fixture','seq':1,'hits':[{'number':20,'mult':1}],'entry':''}).ok
   assert page.request.post(BASE+'/api/autodarts/update',data={**body,'emptyBoardConfirmed':True}).status==409
   assert page.request.post(BASE+'/api/draft',data={'revision':get()['revision'],'owner':'fixture','seq':2,'hits':[],'entry':''}).ok
   # Android uses the same protected API and must hold NUC control.
   mobile=browser.new_page(viewport={'width':393,'height':852})
   mobile.add_init_script("window.DartsAndroid={isLocalMode:()=>false,getConnectionInfo:()=>JSON.stringify({mode:'bluetooth',bluetoothConnected:true})}")
   mobile.goto(BASE+'/?remote=1&transport=bluetooth');mobile.locator('.navigation-category[data-menu="nuc"]').click();mobile.locator('#autodarts-updater-open').click()
   mobile.locator('#autodarts-updater-check').click();expect(mobile.locator('#autodarts-updater-versions')).to_contain_text('3.0.1')
   assert page.request.post(BASE+'/api/autodarts/update',data={**body,'emptyBoardConfirmed':True},headers={'X-Darts-Transport':'bluetooth'}).status==423
   mobile.locator('#autodarts-updater-empty').check();mobile.locator('#autodarts-updater-install').click()
   expect(mobile.locator('#autodarts-updater-status')).to_have_text('AutoDarts installeren...')
   expect(mobile.locator('#autodarts-updater-install')).to_be_disabled()
   blocked=page.request.post(BASE+'/api/autoscoring',data={'enabled':True,'recording':False})
   assert blocked.status==409,(blocked.status,blocked.json(),mobile.locator('#autodarts-updater-status').inner_text())
   expect(mobile.locator('#autodarts-updater-status')).to_contain_text('Bijgewerkt',timeout=8000)
   assert not cam()['enabled'] and get()['match']==saved
   mobile.locator('#autodarts-updater-installation').select_option('desktop')
   expect(mobile.locator('#autodarts-updater-install')).to_be_disabled()
   expect(mobile.locator('#autodarts-updater-empty')).not_to_be_checked()
   mobile.locator('#autodarts-updater-check').click()
   expect(mobile.locator('#autodarts-updater-versions')).to_contain_text('Desktop (programma)')
   expect(mobile.locator('#autodarts-updater-versions')).to_contain_text('1.0.7')
   mobile.locator('#autodarts-updater-empty').check();mobile.locator('#autodarts-updater-install').click()
   expect(mobile.locator('#autodarts-updater-status')).to_contain_text('Ubuntu-appmenu',timeout=8000)
   expect(mobile.locator('#autodarts-updater-versions')).to_contain_text('3.0.1')
   assert get()['match']==saved
   for width,height in [(1920,1080),(1024,600),(393,852),(852,393)]:
    mobile.set_viewport_size({'width':width,'height':height});assert mobile.locator('#autodarts-updater-dialog').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
   mobile.locator('#autodarts-updater-close').click();expect(mobile.locator('#autodarts-updater-dialog')).to_be_hidden()
   local=browser.new_page();local.add_init_script('window.DartsAndroid={isLocalMode:()=>true}');local.goto(BASE+'/?android=1');expect(local.locator('#autodarts-updater-open')).to_have_count(0)
   assert not errors,errors;browser.close();print('PASS AutoDarts updater: NUC and paired phone, control ownership, consent/unfinished-turn guards, busy camera interlock, paused input, saved match and four display sizes; hidden in local mobile play')
 finally:process.terminate();process.wait();mock.shutdown();mock.server_close()
