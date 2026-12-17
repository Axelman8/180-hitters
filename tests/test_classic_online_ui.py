"""Last Orders: two independent clients, authoritative shared events and winner.

No production lanes, invitations, accounts or saved matches are used.
"""
from pathlib import Path
from urllib.request import urlopen
import json, os, re, socket, subprocess, sys, tempfile, time
import playwright
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
CENTRAL='https://180-hitters-online.180-hitters-online.workers.dev'
NODE=Path(playwright.__file__).parent/'driver'/('node.exe' if os.name=='nt' else 'node')
with socket.socket() as sock:
 sock.bind(('127.0.0.1',0));RELAY='http://127.0.0.1:'+str(sock.getsockname()[1])
PORTS=[8899,8900]
def wait_url(url):
 for _ in range(160):
  try:
   with urlopen(url,timeout=1):return
  except OSError:time.sleep(.15)
 raise RuntimeError('Fixture did not start: '+url)

with tempfile.TemporaryDirectory() as temp:
 folder=Path(temp);processes=[]
 with (folder/'relay.log').open('w',encoding='utf-8') as log:
  try:
   processes.append(subprocess.Popen([str(NODE),str(ROOT/'cloudflare/node_modules/wrangler/bin/wrangler.js'),
    'dev','--local','--port',RELAY.rsplit(':',1)[1],'--inspector-port','0','--persist-to',str(folder/'registry')],cwd=ROOT/'cloudflare',stdout=log,stderr=log))
   wait_url(RELAY+'/health')
   fixture=folder/'server.py'
   fixture.write_text((ROOT/'server.py').read_text(encoding='utf-8')
    .replace('allowed_base = re.fullmatch(',"allowed_base = base == '"+RELAY+"' or re.fullmatch(")
    .replace('https://180-hitters-online.180-hitters-online.workers.dev',RELAY)
    .replace('root = Path(__file__).parent','root = Path('+repr(str(ROOT))+')')
    .replace('import sys\n','import sys\nsys.path.insert(0,'+repr(str(ROOT))+')\n'),encoding='utf-8')
   for i,port in enumerate(PORTS):
    processes.append(subprocess.Popen([sys.executable,str(fixture),'--host','127.0.0.1','--port',str(port),'--data-file',str(folder/f'{i}.json')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL))
    wait_url(f'http://127.0.0.1:{port}/api/state')
   with sync_playwright() as p:
    browser=p.chromium.launch();pages=[];errors=[]
    for i,name in enumerate(['Axel','Leen']):
     page=browser.new_page(viewport={'width':393,'height':852},has_touch=True);pages.append(page);page.set_default_timeout(10000)
     page.on('pageerror',lambda error:errors.append(str(error)))
     page.add_init_script("localStorage.setItem('180hitters.club.v1',"+json.dumps(json.dumps({'accessToken':'fixture','device':{'id':'fixture-device-0123456789','kind':'mobiel','name':'Testapparaat'},'member':{'name':name,'status':'approved'}}))+")")
     page.route('**/online.js',lambda route:route.fulfill(content_type='text/javascript',body=(ROOT/'dist/online.js').read_text(encoding='utf-8').replace(CENTRAL,RELAY)))
     page.route(CENTRAL+'/club/**',lambda route,request,name=name:route.fulfill(json={'players':[],'invitations':[],'member':{'name':name,'status':'approved'}}))
     page.goto(f'http://127.0.0.1:{PORTS[i]}/?remote=1')
     page.locator('.navigation-category[data-menu="online"]').click()

    host,guest=pages
    def data(i):return pages[i].request.get(f'http://127.0.0.1:{PORTS[i]}/api/state').json()['match']['state']
    def wait_history(n):
     for page in pages:page.wait_for_function("n=>JSON.parse(localStorage.getItem('oche.match.v1')).state.history.length===n",arg=n)
    def total(page,value):
     page.locator('#mode-total').click()
     for digit in str(value):page.locator('#keypad button').filter(has_text=re.compile('^'+digit+'$')).click()
    host.locator('#online-host-open').click()
    assert host.locator('#online-game option').first.get_attribute('value')=='x01'
    host.locator('#online-classic-start').select_option('121');host.locator('#online-classic-out').select_option('single');host.locator('#online-classic-legs').select_option('2')
    host.locator('#online-host').click();expect(host.locator('#online-code')).to_have_text(re.compile('[A-Z2-9]{6}'));code=host.locator('#online-code').inner_text()
    guest.locator('#online-join-open').click();guest.locator('.online-lobby-room').filter(has_text=code).get_by_role('button',name='Deelnemen',exact=True).click()
    expect(guest.locator('#online-starter')).to_be_visible();guest.locator('#online-starter-options button').first.click()
    for page in pages:expect(page.locator('#online-starter')).to_be_hidden();expect(page.locator('.scoring')).to_be_visible()
    # X01 total drafts, opponent read-only, end-of-leg and next leg from either role.
    total(host,121)
    expect(guest.locator('#entry')).to_have_text('121')
    assert 'online-waiting' in guest.locator('body').get_attribute('class')
    host.locator('#confirm-total').click();host.locator('#finish-dialog [data-darts="3"]').click()
    wait_history(1)
    for page in pages:expect(page.locator('#result-dialog')).to_be_visible()
    paired=browser.new_page(viewport={'width':1280,'height':800});paired.set_default_timeout(10000);paired.on('pageerror',lambda error:errors.append(str(error)))
    paired.add_init_script("window.DartsAndroid={isLocalMode:()=>false};")
    paired.route('**/online.js',lambda route:route.fulfill(content_type='text/javascript',body=(ROOT/'dist/online.js').read_text(encoding='utf-8').replace(CENTRAL,RELAY)))
    paired.route(RELAY+'/**',lambda route:route.abort()) # Controller has no direct internet.
    paired.route(CENTRAL+'/club/**',lambda route:route.fulfill(json={'players':[],'invitations':[]}))
    paired.goto(f'http://127.0.0.1:{PORTS[1]}/?remote=1');paired.evaluate("document.dispatchEvent(new Event('close-navigation'))")
    paired.evaluate("async()=>await (await import('/controller.js')).takeControl()");expect(paired.locator('#result-dialog')).to_be_visible();paired.locator('#continue').click()

    for page in pages:
     expect(page.locator('#result-dialog')).to_be_hidden();page.wait_for_function("JSON.parse(localStorage.getItem('oche.match.v1')).state.leg===2")
    assert data(0)['active']==1 and data(1)['active']==1;paired.close();guest.evaluate("async()=>await (await import('/controller.js')).takeControl()")
    total(guest,0);guest.locator('#confirm-total').click();wait_history(2)
    host.locator('#mode-dart').click()
    for n,m in [(20,3),(20,3),(1,1)]:
     host.locator('#multipliers button').nth(m-1).click();host.locator('#board-keys button').filter(has_text=re.compile('^'+str(n)+'$')).click()
    wait_history(3)
    for page in pages:expect(page.locator('#result-dialog')).to_be_visible()
    assert data(0)['phase']=='won' and data(1)['winner']==0
    guest.locator('#result-rematch').click();guest.locator('.rematch-starter[data-starter="1"]').click()
    for page in pages:expect(page.locator('#result-dialog')).to_be_hidden()
    assert data(0)['start']==121 and data(1)['target']==2 and data(0)['active']==1
    # Leave only fixture lanes, then start independent Cricket and Tactics lanes.
    for game in ['cricket','tactics']:
     session=host.request.get(f'http://127.0.0.1:{PORTS[0]}/api/online/local').json()
     host.request.post(RELAY+'/rooms/'+session['code']+'/close',data={'key':session['key']})
     for i,page in enumerate(pages):
      page.request.post(f'http://127.0.0.1:{PORTS[i]}/api/online/local',data={'active':False})
      page.reload();page.locator('.navigation-category[data-menu="online"]').click()
     host.locator('#online-host-open').click();host.locator('#online-game').select_option(game)
     expect(host.locator('#online-classic-start')).to_be_hidden();expect(host.locator('#online-classic-scoring')).to_be_visible();host.locator('#online-classic-scoring').select_option('cut-throat');host.locator('#online-host').click()
     expect(host.locator('#online-code')).to_have_text(re.compile('[A-Z2-9]{6}'));code=host.locator('#online-code').inner_text()
     guest.locator('#online-join-open').click();guest.locator('.online-lobby-room').filter(has_text=code).get_by_role('button',name='Deelnemen',exact=True).click();expect(guest.locator('#online-starter')).to_be_visible();guest.locator('#online-starter-options button').first.click()
     for page in pages:expect(page.locator('#online-starter')).to_be_hidden();expect(page.locator('body')).to_have_attribute('data-game',game)
     for dart in range(3):
      host.locator('.graphic-compact-buttons button').nth(2).click();host.locator('.graphic-mark-target').filter(has_text=re.compile('^20$')).click()
      if dart<2:
       for _ in range(100):
        draft=guest.request.get(f'http://127.0.0.1:{PORTS[1]}/api/state').json().get('draft') or {}
        if len(draft.get('hits',[]))==dart+1:break
        host.wait_for_timeout(75)
       assert len(draft.get('hits',[]))==dart+1
     wait_history(1);assert data(0)['active']==1;assert data(1)['players'][1]['cricketPoints']==120;assert data(0)['history']==data(1)['history']
    assert not errors,errors
    browser.close();print('PASS classic online UI: X01 first, selectable rules, live total/per-dart, opponent read-only, both result screens, next leg by guest, match win/rematch, Cricket/Tactics live marks/cut-throat')
  finally:
   for process in reversed(processes):
    if os.name=='nt' and process.poll() is None:subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    elif process.poll() is None:process.terminate()
    process.wait()
