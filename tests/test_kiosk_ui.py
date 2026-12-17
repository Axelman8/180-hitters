"""Kiosk controls recover from status/command errors without leaving a dead button."""
from pathlib import Path
from urllib.request import urlopen
import json,subprocess,sys,tempfile,time
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://127.0.0.1:8893'
with tempfile.TemporaryDirectory() as temp:
 process=subprocess.Popen([sys.executable,str(ROOT/'server.py'),'--host','127.0.0.1','--port','8893','--data-file',str(Path(temp)/'match.json')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  for _ in range(50):
   try:urlopen(BASE+'/api/state').close();break
   except OSError:time.sleep(.1)
  with sync_playwright() as p:
   browser=p.chromium.launch();page=browser.new_page(viewport={'width':1280,'height':800});errors=[];state={'statusOK':False,'commandOK':False,'kiosk':True};requests=[];page.on('pageerror',lambda e:errors.append(str(e)))
   def status(route):route.fulfill(status=200 if state['statusOK'] else 503,json={'kiosk':state['kiosk']} if state['statusOK'] else {'error':'Desktop tijdelijk niet bereikbaar.'})
   def mode(route):
    value=route.request.post_data_json;requests.append(value['kiosk'])
    if not state['commandOK']:route.fulfill(status=503,json={'error':'Kioskbediening tijdelijk niet beschikbaar.'})
    else:state['kiosk']=value['kiosk'];route.fulfill(status=202,json={'kiosk':state['kiosk'],'message':'Schermstand wordt gewijzigd.'})
   page.route('**/api/kiosk/status',status);page.route('**/api/kiosk/mode',mode);page.route('https://180-hitters-online.180-hitters-online.workers.dev/**',lambda r:r.fulfill(json={'players':[],'invitations':[]}));page.goto(BASE)
   page.locator('.navigation-category[data-menu="nuc"]').click();button=page.locator('#kiosk-mode-toggle');expect(button).to_have_text('Kioskstatus opnieuw ophalen');expect(button).to_be_enabled();expect(page.locator('.kiosk-mode-message')).to_contain_text('Desktop tijdelijk')
   state['statusOK']=True;button.click();expect(button).to_have_text('Kioskmodus verlaten');expect(button).to_be_enabled()
   button.click();expect(page.locator('.kiosk-mode-message')).to_contain_text('Kioskbediening tijdelijk');expect(button).to_have_text('Kioskmodus verlaten');expect(button).to_be_enabled()
   state['commandOK']=True;button.click();expect(button).to_have_text('Kioskmodus starten');expect(button).to_be_enabled();expect(page.locator('.kiosk-mode-message')).to_contain_text('Schermstand wordt gewijzigd')
   button.click();expect(button).to_have_text('Kioskmodus verlaten');expect(button).to_be_enabled();assert requests==[False,False,True],requests
   local=browser.new_page();local.add_init_script('window.DartsAndroid={isLocalMode:()=>true}');local.route('https://180-hitters-online.180-hitters-online.workers.dev/**',lambda r:r.fulfill(json={'players':[],'invitations':[]}));local.goto(BASE+'/?android=1');assert local.locator('#kiosk-mode-toggle').count()==0
   assert not errors,errors;browser.close();print('PASS kiosk UI: own NUC menu, status retry, visible errors, command retry, both toggle directions, button stays usable and local Android excludes NUC action')
 finally:process.terminate();process.wait()
