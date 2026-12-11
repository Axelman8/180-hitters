"""Real end-screen replay, NUC ownership, archive retention and offline escape."""
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import unquote,urlsplit
import json, mimetypes, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:8898'
ASSETS=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else None
GAMES=['x01','cricket','tactics','gotcha','bobs27','tenlives','fourinarow','scram','killer','bull41','twentyone','seabattle','golf','shanghai','121']
with tempfile.TemporaryDirectory() as temp:
 process=subprocess.Popen([sys.executable,str(ROOT/'server.py'),'--host','127.0.0.1','--port','8898','--data-file',str(Path(temp)/'match.json')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  for _ in range(60):
   try:urlopen(BASE+'/api/state',timeout=1).close();break
   except OSError:time.sleep(.1)
  else:raise RuntimeError('Test server did not start')
  with sync_playwright() as p:
   browser=p.chromium.launch();page=browser.new_page(viewport={'width':393,'height':852});errors=[]
   page.on('pageerror',lambda error:errors.append(str(error)))
   if ASSETS:
    page.add_init_script("window.DartsAndroid={isLocalMode:()=>false,getConnectionInfo:()=>JSON.stringify({mode:'bluetooth',bluetoothConnected:true})};HTMLDialogElement.prototype.showModal=undefined;HTMLDialogElement.prototype.close=undefined;")
    def assets(route):
     path=unquote(urlsplit(route.request.url).path);file=(ASSETS/(path.lstrip('/') or 'index.html')).resolve()
     if path=='/api/tablet/config':route.fulfill(json={'mode':'bluetooth','bluetoothConnected':True,'devices':[]})
     elif not path.startswith('/api/') and file.is_relative_to(ASSETS) and file.is_file():route.fulfill(path=file,content_type=mimetypes.guess_type(file)[0] or 'application/octet-stream')
     else:route.fallback()
    page.route(BASE+'/**',assets)
   page.goto(BASE+'/?remote=1&transport=bluetooth');page.wait_for_function("document.querySelector('#connection-status').textContent.includes('Verbonden')")
   def state():return page.request.get(BASE+'/api/state').json()
   def finish(game,count=4):
    match=page.evaluate('''async({game,count})=>{
     const {newMatch}=await import('/engine.js');
     const s=newMatch(Array.from({length:count},(_,i)=>'Speler '+(i+1)),game==='gotcha'?301:501,'double',3,{game:game==='121'?'x01':game,training121:game==='121',livesMode:'triple',golfHoles:18,golfScoring:'last',shanghaiRounds:20});
     s.phase=game==='121'?'leg':'won';s.winner=0;s.completedAt=Date.now();
     return {state:s,undo:[]};
    }''',{'game':game,'count':count})
    current=state();result=page.request.post(BASE+'/api/state',data={'revision':current['revision'],'match':match});assert result.ok,result.text()
    page.evaluate('''data=>{for(const d of document.querySelectorAll('dialog[open]'))d.close();document.dispatchEvent(new Event('close-navigation'));document.dispatchEvent(new CustomEvent('resume-saved-match',{detail:data}));}''',result.json())
    expect(page.locator('#result-dialog')).to_be_visible()
    expect(page.locator('#result-dialog>.dialog-navigation #result-rematch')).to_be_visible()
    return match['state']
   for game in GAMES:
    old=finish(game)
    page.locator('#result-rematch').click();expect(page.locator('#rematch-dialog')).to_be_visible()
    expect(page.locator('.rematch-starter')).to_have_count(4)
    page.locator('.rematch-starter[data-starter="2"]').click()
    expect(page.locator('#rematch-dialog')).to_be_hidden(timeout=10000)
    latest=state()['match']['state'];assert latest['game']==old['game'] and latest['active']==2 and latest['phase']=='playing',game
    assert latest['startedAt']!=old['startedAt'] and latest['history']==[]
    assert [p['name'] for p in latest['players']]==[p['name'] for p in old['players']]
    saved=page.request.get(BASE+'/api/matches').json()['matches'];assert any(item.get('startedAt')==old['startedAt'] and item['phase']==old['phase'] for item in saved),game
   old=finish('fourinarow')
   page.locator('#result-rematch').click()
   for width,height in [(320,640),(393,852),(744,1100),(1024,600),(1920,1080),(1080,1920)]:
    page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(80)
    assert page.locator('#rematch-dialog').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
    for button in page.locator('.rematch-starter').all():
     button.scroll_into_view_if_needed();box=button.bounding_box();assert box['width']>=100 and box['height']>=44 and box['x']>=0 and box['x']+box['width']<=width
   page.screenshot(path=str(ROOT/'.repair-check/rematch-tablet.png'))
   # A failed connection must preserve the finished game and leave TERUG usable.
   page.route('**/api/state',lambda route:route.abort() if route.request.method=='GET' else route.continue_())
   page.locator('.rematch-starter').first.click();expect(page.locator('#rematch-status')).to_contain_text('verbinding')
   page.locator('#rematch-cancel').click();expect(page.locator('#rematch-dialog')).to_be_hidden();expect(page.locator('#result-dialog')).to_be_visible()
   page.unroute('**/api/state');assert state()['match']['state']==old
   assert not errors,errors
   browser.close()
   print('PASS 15 end screens: same game/players, chosen starter, archived result, controller takeover, responsive touch buttons and offline TERUG', 'bundled legacy tablet/dialog polyfill' if ASSETS else 'modern')
 finally:process.terminate();process.wait()
