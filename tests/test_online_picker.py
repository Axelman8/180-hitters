"""Own rulebook, responsive controls, real drafts, reports, PNGs and BOT darts."""
from pathlib import Path
from urllib.parse import unquote,urlsplit
import base64,io,mimetypes,os,re,subprocess,sys,tempfile,time,json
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
   page.add_init_script("localStorage.setItem('180hitters.club.v1',"+json.dumps(json.dumps({'accessToken':'fixture','device':{'id':'fixture-device-0123456789','kind':'mobiel','name':'Testapparaat'},'member':{'name':'Axel','status':'approved'}}))+")")
   page.add_init_script(BRIDGE);page.route('https://180-hitters-online.180-hitters-online.workers.dev/**',lambda route:route.fulfill(json={'players':[],'invitations':[],'member':{'name':'Axel','status':'approved'}}))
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

   for width,height in [(393,852),(1280,800),(1920,1080)]:
    page.set_viewport_size({'width':width,'height':height})
    ids=page.locator('.wizard-game').evaluate_all('a=>a.map(e=>e.dataset.game)')
    assert ids[0]=='x01' and ids.index('lastorders')==ids.index('vaultcracker')+1,ids
    for game in ['x01','cricket','tactics']:expect(page.locator('.wizard-game[data-game="'+game+'"]')).to_contain_text('Online mogelijk')
   page.set_viewport_size({'width':393,'height':852})
   page.locator('.wizard-game[data-game="x01"]').click()
   page.locator('[data-field="start"] button').filter(has_text=re.compile('^301$')).click()
   page.locator('#wizard-online-start').click()
   expect(page.locator('#online-dialog')).to_be_visible();expect(page.locator('#online-game')).to_have_value('x01');expect(page.locator('#online-classic-start')).to_have_value('301')
   expect(page.locator('#online-dialog')).to_have_count(1);expect(page.locator('#online-classic-start')).to_have_count(1)
   options=page.locator('#online-game option').evaluate_all('a=>a.map(e=>e.value)')
   assert options[0]=='x01' and options.index('lastorders')==options.index('vaultcracker')+1
   for game in ['cricket','tactics']:
    page.locator('#online-game').select_option(game);expect(page.locator('#online-classic-start')).to_be_hidden();expect(page.locator('#online-classic-scoring')).to_be_visible()
    page.locator('#online-classic-match-mode').select_option('sets');expect(page.locator('#online-classic-set-legs')).to_be_visible()
   assert not errors,errors
   browser.close();print('PASS game picker: X01 first, Vault/Last Orders adjacent, all3 online badges, wizard settings forwarded and one responsive online form'+(' (legacy tablet assets)' if ASSETS else ''))
 finally:process.terminate();process.wait()
