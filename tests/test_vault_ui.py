"""Real isolated app: settings, four players, responsive board, input and report."""
from pathlib import Path
from urllib.parse import unquote,urlsplit
import mimetypes
import os,subprocess,sys,tempfile,time
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://127.0.0.1:8893'
(ROOT/'.repair-check').mkdir(exist_ok=True)
ASSETS=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else None
with tempfile.TemporaryDirectory() as name:
 process=subprocess.Popen([sys.executable,str(ROOT/'server.py'),'--host','127.0.0.1','--port','8893','--data-file',str(Path(name)/'match.json')],env={**os.environ,'DARTS_AUTODARTS_URL':'http://127.0.0.1:1'},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  time.sleep(.8)
  with sync_playwright() as p:
   browser=p.chromium.launch();page=browser.new_page(viewport={'width':393,'height':852},has_touch=True);errors=[];page.on('pageerror',lambda error:errors.append(str(error)));page.set_default_timeout(5000)
   page.add_init_script("""window.sharedVault=null;window.DartsAndroid={images:[],chunks:[],beginPngShareCollection(){this.images=[];return true},beginPngSharePart(name){this.name=name;this.chunks=[];return true},appendPngShare(chunk){this.chunks.push(chunk);return chunk.length<=196608},finishPngSharePart(){this.images.push({name:this.name,data:this.chunks.join('')});return true},finishPngShareCollection(){window.sharedVault=this.images;return true}}""")
   page.route('https://180-hitters-online.180-hitters-online.workers.dev/**',lambda route:route.fulfill(json={'players':[],'invitations':[]}))
   if ASSETS:
    def assets(route):
     path=unquote(urlsplit(route.request.url).path);file=(ASSETS/(path.lstrip('/') or 'index.html')).resolve()
     if not path.startswith('/api/') and file.is_relative_to(ASSETS) and file.is_file():route.fulfill(path=file,content_type=mimetypes.guess_type(file)[0] or 'application/octet-stream')
     else:route.fallback()
    page.route(BASE+'/**',assets)
   page.goto(BASE+'/?remote=1');page.locator('#navigation-close').click()
   if ASSETS:
    page.evaluate("Object.assign(window.DartsAndroid,{images:[],chunks:[],beginPngShareCollection(){this.images=[];return true},beginPngSharePart(name){this.name=name;this.chunks=[];return true},appendPngShare(chunk){this.chunks.push(chunk);return chunk.length<=196608},finishPngSharePart(){this.images.push({name:this.name,data:this.chunks.join('')});return true},finishPngShareCollection(){window.sharedVault=this.images;return true}});CanvasRenderingContext2D.prototype.roundRect=undefined")
   get=lambda:page.request.get(BASE+'/api/state').json()
   # The new card uses the same wizard, name controls and BOT levels.
   page.locator('#toggle-toolbar').click();page.locator('.navigation-category[data-menu="play"]').click();page.locator('#settings').click()
   expect(page.locator('.wizard-game[data-game="vaultcracker"]')).to_be_visible()
   page.locator('.wizard-game[data-game="vaultcracker"]').click();print('Vault wizard opened',flush=True)
   expect(page.locator('[data-field="vault-mode"]')).to_be_visible();expect(page.locator('[data-field="vault-level"]')).to_be_visible()
   page.locator('[data-field="vault-mode"] button').nth(1).click()
   page.locator('[data-field="vault-level"] button').nth(2).click()
   page.locator('.wizard-next').click();page.locator('[data-field="count"] button').filter(has_text=__import__('re').compile('^4$')).click()
   expect(page.locator('.wizard-player-card')).to_have_count(4);expect(page.locator('.wizard-bot-choice')).to_contain_text('BOT 40');expect(page.locator('.wizard-bot-choice')).to_contain_text('BOT 50')
   page.locator('.wizard-next').click();expect(page.locator('.vault-game')).to_be_visible();assert get()['match']['state']['vaultLevel']=='hard'
   assert get()['match']['state']['vaultMode']=='battle'
   # Exercise exact early claims against a predictable saved fixture.
   state=page.evaluate("async()=>{const {newMatch}=await import('/engine.js');const s=newMatch(['Alexandra','Bert van Dalen','Christine','Daan'],0,'single',1,{game:'vaultcracker'});s.vaultCodes=[25,50,37,60,121];return s;}")
   assert page.request.post(BASE+'/api/state',data={'revision':get()['revision'],'match':{'state':state,'undo':[]}}).ok
   expect(page.locator('.vault-code.current>b')).to_have_text('25');print('Vault live input fixture loaded',flush=True)
   for width,height in [(320,640),(393,852),(744,900),(872,736),(1024,600),(1920,1080),(852,393)]:
    page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(120)
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(width,height,'horizontal scroll')
    arena=page.locator('.vault-arena').bounding_box();controls=page.locator('.vault-controls').bounding_box();assert arena and controls
    assert arena['x']+arena['width']<=controls['x']+1 or controls['x']+controls['width']<=arena['x']+1 or arena['y']+arena['height']<=controls['y']+1 or controls['y']+controls['height']<=arena['y']+1,(width,height,arena,controls)
    for selector in ['.vault-codes','.vault-controls','.vault-players']:
     box=page.locator(selector).bounding_box();assert box['y']>=-1 and box['y']+box['height']<=height+1,(width,height,selector,box)
    covered=page.locator('.vault-numbers button').evaluate_all('buttons=>buttons.filter(e=>{const r=e.getBoundingClientRect();const top=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return !top||e!==top&&!e.contains(top);}).map(e=>{const r=e.getBoundingClientRect();return {text:e.textContent,x:r.x,y:r.y,w:r.width,h:r.height,cover:document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.outerHTML.slice(0,160)};})')
    if covered:print(page.locator('.vault-player').first.evaluate('e=>({style:{minH:getComputedStyle(e).minHeight,rows:getComputedStyle(e).gridTemplateRows,pad:getComputedStyle(e).padding},children:[...e.children].map(c=>({class:c.className,tag:c.tagName,font:getComputedStyle(c).fontSize,line:getComputedStyle(c).lineHeight,area:getComputedStyle(c).gridArea,h:c.getBoundingClientRect().height}))})'),flush=True)
    if covered:page.screenshot(path=str(ROOT/'.repair-check/vault-layout-failure.png'));print(page.locator('.vault-game').evaluate('e=>({display:getComputedStyle(e).display,rows:getComputedStyle(e).gridTemplateRows,areas:getComputedStyle(e).gridTemplateAreas,height:e.getBoundingClientRect().height,children:[...e.children].map(c=>({class:c.className,area:getComputedStyle(c).gridArea,y:c.getBoundingClientRect().y,h:c.getBoundingClientRect().height}))})'),flush=True);print(page.locator('.vault-controls').evaluate('e=>({rows:getComputedStyle(e).gridTemplateRows,areas:getComputedStyle(e).gridTemplateAreas,height:e.getBoundingClientRect().height,children:[...e.children].map(c=>({class:c.className,area:getComputedStyle(c).gridArea,y:c.getBoundingClientRect().y,h:c.getBoundingClientRect().height}))})'),flush=True)
    assert not covered,(width,height,covered)
    if width in (393,1920):page.screenshot(path=str(ROOT/f'.repair-check/vault-{width}.png'))
   page.set_viewport_size({'width':393,'height':852});page.locator('.vault-numbers [data-number="25"]').click()
   expect(page.locator('.vault-code.current>b')).to_have_text('50');assert get()['match']['state']['players'][0]['darts']==1
   page.locator('.vault-controls .vault-multipliers button').nth(1).click();page.locator('.vault-numbers [data-number="25"]').click()
   expect(page.locator('.vault-code.current>b')).to_have_text('37')
   page.locator('.vault-controls .vault-multipliers button').nth(0).click();page.locator('.vault-numbers [data-number="20"]').click()
   colors=page.locator('.vault-multipliers button').evaluate_all('buttons=>buttons.map(b=>getComputedStyle(b).backgroundColor)');assert colors[0]!=colors[1]
   expect(page.locator('.vault-controls .vault-darts .current')).to_have_text('Pijl 2')
   # Clock ticks update text in place; the SVG keeps the same mounted node.
   page.evaluate("window.__vaultDoor=document.querySelector('.vault-door')");page.wait_for_timeout(1100);assert page.evaluate("window.__vaultDoor===document.querySelector('.vault-door')")
   page.locator('.vault-numbers [data-number="17"]').click();expect(page.locator('.vault-code.current>b')).to_have_text('60')
   page.locator('.vault-controls .vault-multipliers button').nth(2).click();page.locator('.vault-numbers [data-number="20"]').click();expect(page.locator('.vault-code.current>b')).to_have_text('121')
   for number in [20,17]:
    page.locator('.vault-controls .vault-multipliers button').nth(2).click();page.locator('.vault-numbers [data-number="'+str(number)+'"]').click()
   page.locator('.vault-controls .vault-multipliers button').nth(0).click();page.locator('.vault-numbers [data-number="10"]').click()
   expect(page.locator('#result-dialog')).to_be_visible();expect(page.locator('#result-dialog #result-title')).to_have_text('Samen de kluis gekraakt!');expect(page.locator('#result-dialog #game-report')).to_contain_text('5/5 codes samen gekraakt')
   expect(page.locator('#result-rematch')).to_be_visible();expect(page.locator('#result-dialog #game-report .game-report-table tbody tr')).to_have_count(5)
   page.locator('#result-dialog .game-report-share').click();page.wait_for_function('window.sharedVault?.length>=3')
   shared=page.evaluate('window.sharedVault');assert shared[0]['name'].endswith('-eindstand.png')
   import base64,io
   from PIL import Image
   for part in shared:
    image=Image.open(io.BytesIO(base64.b64decode(part['data'])));assert image.width>=1000 and image.height>100
   assert get()['match']['state']['vaultTeamWon'] is True;assert not errors,errors
   page.locator('#result-dialog').evaluate('e=>e.close()')
   bot=page.evaluate("async()=>{const {newMatch}=await import('/engine.js');const s=newMatch(['BOT 40','BOT 50'],0,'single',1,{game:'vaultcracker',vaultMode:'battle',vaultLevel:'hard',botLevels:[40,50]});s.vaultCodes=[121,120,119,118,117];return s;}")
   assert page.request.post(BASE+'/api/state',data={'revision':get()['revision'],'match':{'state':bot,'undo':[]}}).ok
   lengths=[];started=time.monotonic()
   while time.monotonic()-started<15:
    saved=get();hits=(saved.get('draft') or {}).get('hits',[])
    if hits and (not lengths or lengths[-1]!=len(hits)):lengths.append(len(hits))
    if saved['match']['state']['history']:break
    page.wait_for_timeout(75)
   assert lengths==[1,2,3],lengths
   assert len(get()['match']['state']['history'])==1 and time.monotonic()-started>3
   browser.close();print('PASS Vault UI: common settings/names/BOT40/50, four players, seven screen sizes, no input overlap, per-dart early codes, stable timer board and cooperative winner/report/share-ready final board')
 finally:process.terminate();process.wait()
