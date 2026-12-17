"""Own rulebook, responsive controls, real drafts, reports, PNGs and BOT darts."""
from pathlib import Path
from urllib.parse import unquote,urlsplit
import base64,io,mimetypes,os,re,subprocess,sys,tempfile,time
from PIL import Image
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://127.0.0.1:8898';(ROOT/'.repair-check').mkdir(exist_ok=True)
ASSETS=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else None
BRIDGE="""Object.assign(window.DartsAndroid||(window.DartsAndroid={}),{images:[],chunks:[],beginPngShareCollection(){this.images=[];return true},beginPngSharePart(name){this.name=name;this.chunks=[];return true},appendPngShare(chunk){this.chunks.push(chunk);return chunk.length<=196608},finishPngSharePart(){this.images.push({name:this.name,data:this.chunks.join('')});return true},finishPngShareCollection(){window.sharedOrders=this.images;return true}})"""
with tempfile.TemporaryDirectory() as temp:
 process=subprocess.Popen([sys.executable,str(ROOT/'server.py'),'--host','127.0.0.1','--port','8898','--data-file',str(Path(temp)/'match.json')],env={**os.environ,'DARTS_AUTODARTS_URL':'http://127.0.0.1:1'},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  time.sleep(.8)
  with sync_playwright() as p:
   browser=p.chromium.launch();page=browser.new_page(viewport={'width':393,'height':852},has_touch=True);page.set_default_timeout(5000);errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
   page.add_init_script(BRIDGE);page.route('https://180-hitters-online.180-hitters-online.workers.dev/**',lambda route:route.fulfill(json={'players':[],'invitations':[]}))
   if ASSETS:
    def assets(route):
     path=unquote(urlsplit(route.request.url).path);file=(ASSETS/(path.lstrip('/') or 'index.html')).resolve()
     if not path.startswith('/api/') and file.is_relative_to(ASSETS) and file.is_file():route.fulfill(path=file,content_type=mimetypes.guess_type(file)[0] or 'application/octet-stream')
     else:route.fallback()
    page.route(BASE+'/**',assets)
   page.goto(BASE+'/?remote=1');page.locator('#navigation-close').click()
   if ASSETS:page.evaluate(BRIDGE);page.evaluate('CanvasRenderingContext2D.prototype.roundRect=undefined')
   get=lambda:page.request.get(BASE+'/api/state').json()
   page.locator('#toggle-toolbar').click();page.locator('.navigation-category[data-menu="play"]').click();page.locator('#settings').click()
   tile=page.locator('.wizard-game[data-game="lastorders"]');expect(tile).to_contain_text('Online mogelijk');expect(tile.locator('svg')).to_be_visible();tile.click()
   page.locator('.orders-rules-open').filter(has_text='Spelregels').click();expect(page.locator('#orders-rules-dialog')).to_be_visible();expect(page.locator('#orders-rules-dialog tbody tr')).to_have_count(15)
   expect(page.locator('#orders-rules-dialog')).to_contain_text('onze eigen variant')
   for width,height in [(320,640),(393,852),(852,393),(1920,1080)]:
    page.set_viewport_size({'width':width,'height':height});assert page.locator('#orders-rules-dialog').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
    box=page.locator('#orders-rules-close').bounding_box();assert box and box['x']>=0 and box['x']+box['width']<=width+1 and box['y']>=0 and box['y']+box['height']<=height+1
   page.set_viewport_size({'width':393,'height':852});page.locator('#orders-rules-close').click()
   page.locator('[data-field="orders-mode"] button').nth(2).click();page.locator('.wizard-next').click();page.locator('[data-field="count"] button').filter(has_text=re.compile('^4$')).click()
   expect(page.locator('.wizard-player-card')).to_have_count(4);expect(page.locator('.wizard-bot-choice')).to_contain_text('BOT 40');expect(page.locator('.wizard-bot-choice')).to_contain_text('BOT 50');page.locator('.wizard-next').click()
   expect(page.locator('.orders-game')).to_be_visible();assert get()['match']['state']['ordersMode']=='mayhem'
   def fixture(winning=False,bots=False):
    state=page.evaluate("async ({winning,bots})=>{const {newMatch}=await import('/engine.js');const s=newMatch(['Alexandra','Bert van Dalen','Christine','Daan'],0,'single',1,{game:'lastorders',botLevels:bots?[40,50,0,0]:[]});if(!bots){s.players[0].ordersVolume=winning?160:145;s.players[0].ordersCaps=winning?2:0;s.players[1].ordersVolume=100;}return s;}",{'winning':winning,'bots':bots})
    assert page.request.post(BASE+'/api/state',data={'revision':get()['revision'],'match':{'state':state,'undo':[]}}).ok
    page.wait_for_function("n=>JSON.parse(localStorage.getItem('oche.match.v1')).state.startedAt===n",arg=state['startedAt']);return state
   fixture()
   page.locator('.orders-goal').click();expect(page.locator('#orders-rules-dialog')).to_have_count(1);expect(page.locator('#orders-rules-dialog')).to_be_visible();page.locator('#orders-rules-close').click()
   for width,height in [(320,640),(393,852),(744,900),(872,736),(1024,600),(1920,1080),(852,393)]:
    page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(120)
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(width,height,'horizontal scroll')
    arena=page.locator('.orders-arena').bounding_box();controls=page.locator('.orders-controls').bounding_box();assert arena and controls
    assert arena['x']+arena['width']<=controls['x']+1 or controls['x']+controls['width']<=arena['x']+1 or arena['y']+arena['height']<=controls['y']+1 or controls['y']+controls['height']<=arena['y']+1,(width,height,arena,controls)
    for selector in ['.orders-heading','.orders-players','.orders-event','.orders-controls']:
     box=page.locator(selector).bounding_box()
     if width>360 or height>720:assert box['y']>=-1 and box['y']+box['height']<=height+1,(width,height,selector,box)
    # Three-times-larger rule text stays readable on the smallest portrait
    # screens; their page scrolls to the full input instead of clipping it.
    if width<=360 and height<=720:page.locator('.orders-controls').scroll_into_view_if_needed()
    covered=page.locator('.orders-numbers button').evaluate_all('buttons=>buttons.filter(e=>{const r=e.getBoundingClientRect(),top=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return !top||e!==top&&!e.contains(top);}).map(e=>e.textContent)');assert not covered,(width,height,covered)
    if width in (393,1920):page.screenshot(path=str(ROOT/f'.repair-check/orders-{width}.png'))
   page.set_viewport_size({'width':393,'height':852});page.evaluate("window.__ordersGlass=document.querySelector('.orders-glass-svg')")
   page.locator('.orders-numbers [data-number="20"]').click();expect(page.locator('.orders-darts .current')).to_have_text('Pijl 2');expect(page.locator('.orders-glass>strong').first).to_contain_text('165')
   page.wait_for_timeout(1100);assert len(get()['draft']['hits'])==1;assert page.evaluate("window.__ordersGlass===document.querySelector('.orders-glass-svg')")
   page.locator('.orders-numbers [data-number="5"]').click();expect(page.locator('.orders-caps').first).to_have_attribute('aria-label','1 van 3 gouden doppen');expect(page.locator('.orders-darts .current')).to_have_text('Pijl 3')
   page.locator('.orders-multipliers button').nth(2).click();page.locator('.orders-numbers [data-number="20"]').click();expect(page.locator('.orders-player.active>strong')).to_have_text('Bert van Dalen')
   assert get()['match']['state']['players'][0]['ordersVolume']==60;assert get()['match']['state']['history'][0]['caps']==1
   fixture(winning=True);page.locator('.orders-numbers [data-number="20"]').click();expect(page.locator('#result-dialog')).to_be_visible();expect(page.locator('#result-dialog #result-title')).to_have_text('Alexandra wint Last Orders!')
   assert get()['match']['state']['history'][0]['darts']==1;expect(page.locator('#result-dialog .game-report-table tbody tr')).to_have_count(1)
   page.locator('#result-dialog .game-report-share').click();page.wait_for_function('window.sharedOrders?.length>=3')
   for part in page.evaluate('window.sharedOrders'):
    image=Image.open(io.BytesIO(base64.b64decode(part['data'])));assert image.width>=1000 and image.height>100
   expect(page.locator('#result-rematch')).to_be_visible();page.locator('#result-dialog').evaluate('e=>e.close()')
   fixture(bots=True);lengths=[];started=time.monotonic()
   while time.monotonic()-started<15:
    saved=get();hits=(saved.get('draft') or {}).get('hits',[])
    if hits and (not lengths or lengths[-1]!=len(hits)):lengths.append(len(hits))
    if saved['match']['state']['history']:break
    page.wait_for_timeout(75)
   assert lengths==[1,2,3],lengths;assert len(get()['match']['state']['history'])==1 and time.monotonic()-started>3;assert not errors,errors
   browser.close();print('PASS Last Orders UI: own full rulebook/15events, common setup/names/BOTs, seven viewport sizes, stable glasses/live caps, retained darts, immediate winner/report/PNG share and natural BOT1/2/3')
 finally:process.terminate();process.wait()
