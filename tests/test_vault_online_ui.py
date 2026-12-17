"""Two independent browsers and a real isolated Durable Object relay.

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
PORTS=[8896,8897]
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
    host.locator('#online-host-open').click();host.locator('#online-game').select_option('vaultcracker')
    expect(host.locator('#online-vault-mode')).to_be_visible()
    host.locator('#online-vault-level').select_option('hard');host.locator('#online-host').click()
    expect(host.locator('#online-code')).to_have_text(re.compile('[A-Z2-9]{6}'));code=host.locator('#online-code').inner_text()
    guest.locator('#online-join-open').click();guest.locator('.online-lobby-room').filter(has_text=code).get_by_role('button',name='Deelnemen',exact=True).click()
    expect(guest.locator('#online-starter')).to_be_visible();guest.locator('#online-starter-options button').nth(1).click()
    for page in pages:
     expect(page.locator('#online-starter')).to_be_hidden();expect(page.locator('.vault-game')).to_be_visible()
    assert data(0)['vaultCodes']==data(1)['vaultCodes'];assert data(0)['vaultLevel']=='hard'
    # An exact planner supplies manual targets; real controls and network paths
    # still publish every dart, advance turns, and finish the shared vault.
    for progress in range(5):
     actor=data(0)['active'];view=pages[actor];other=pages[1-actor]
     for page in pages:
      page.wait_for_function("n=>JSON.parse(localStorage.getItem('oche.match.v1')).state.vaultProgress===n",arg=progress)
      expect(page.locator('.vault-players .active strong')).to_have_text(['Axel','Leen'][actor])
     for dart in range(3):
      target=view.evaluate("async()=>{const {chooseBotTarget}=await import('/bot.js');const state=JSON.parse(localStorage.getItem('oche.match.v1')).state;const draft=await (await fetch('/api/state')).json();return chooseBotTarget(state,draft.draft?.hits||[],()=>.5);}")
      view.locator('.vault-multipliers button').nth(target['mult']-1).click()
      view.locator('.vault-numbers [data-number="'+str(target['number'])+'"]').click()
      for _ in range(80):
       current=data(0);remote=data(1)
       if current['vaultProgress']>progress and remote['vaultProgress']>progress:break
       draft=other.request.get(f'http://127.0.0.1:{PORTS[1-actor]}/api/state').json().get('draft') or {}
       if len(draft.get('hits',[]))==dart+1:break
       view.wait_for_timeout(75)
      if current['vaultProgress']>progress:
       for _ in range(80):
        if data(1)['vaultProgress']>progress:break
        view.wait_for_timeout(75)
       break
      if len(draft.get('hits',[]))!=dart+1:
       print('No remote dart',json.dumps({'progress':progress,'dart':dart,'target':target,'host':current,'guest':remote,'status':view.locator('#online-status').text_content(),'localDraft':view.request.get(f'http://127.0.0.1:{PORTS[actor]}/api/state').json().get('draft')}),flush=True)
      expect(other.locator('.vault-darts .current')).to_have_text('Pijl '+str(dart+2))
      view.wait_for_timeout(250)
     assert data(0)['vaultProgress']==progress+1 and data(1)['vaultProgress']==progress+1
    for page in pages:
     expect(page.locator('#result-dialog')).to_be_visible();expect(page.locator('#result-dialog #result-title')).to_have_text('Samen de kluis gekraakt!')
     expect(page.locator('#result-dialog .game-report-table tbody tr')).to_have_count(5)
    host.locator('#result-rematch').click();host.locator('.rematch-starter[data-starter="0"]').click()
    for page in pages:expect(page.locator('#result-dialog')).to_be_hidden();expect(page.locator('.vault-players .active strong')).to_have_text('Axel')
    assert data(0)['history']==[] and data(1)['vaultProgress']==0
    assert not errors,errors
    browser.close();print('PASS Vault online UI: two independent apps, common options, synchronized codes, every dart, alternating players, shared result/report and rematch')
  finally:
   for process in reversed(processes):
    if os.name=='nt' and process.poll() is None:subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    elif process.poll() is None:process.terminate()
    process.wait()
