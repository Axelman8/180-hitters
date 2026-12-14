"""Two independent NUC browsers invite/join through an isolated real registry."""
from pathlib import Path
from urllib.request import Request, urlopen
import json, os, socket, subprocess, sys, tempfile, time
import playwright
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
CENTRAL='https://180-hitters-online.180-hitters-online.workers.dev'
with socket.socket() as available:
    available.bind(('127.0.0.1',0));RELAY_PORT=available.getsockname()[1]
RELAY='http://127.0.0.1:'+str(RELAY_PORT)
PORTS=[8894,8895]
NODE=Path(playwright.__file__).parent/'driver'/('node.exe' if os.name=='nt' else 'node')

def post(path,body):
    with urlopen(Request(RELAY+path,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'}),timeout=10) as response:
        return json.load(response)

def wait_url(url):
    for attempt in range(160):
        try:
            with urlopen(url,timeout=1):return
        except OSError:time.sleep(.15)
    raise RuntimeError('Fixture did not start: '+url)

with tempfile.TemporaryDirectory() as temp:
    folder=Path(temp);processes=[]
    with (folder/'relay.log').open('w',encoding='utf-8') as log:
        try:
            processes.append(subprocess.Popen([str(NODE),str(ROOT/'cloudflare/node_modules/wrangler/bin/wrangler.js'),
                'dev','--local','--port',str(RELAY_PORT),'--inspector-port','0','--persist-to',str(folder/'registry'),
                '--var','CLUB_CODE:fixture-club','--var','ADMIN_SETUP_CODE:fixture-admin'],
                cwd=ROOT/'cloudflare',stdout=log,stderr=log))
            wait_url(RELAY+'/health')
            host_account=post('/club/admin/activate',{'name':'NUC Axel','adminCode':'fixture-admin'})
            registration=post('/club/register',{'name':'NUC Tegenstander','clubCode':'fixture-club'})
            post('/club/admin/action',{'adminToken':host_account['adminToken'],'id':registration['member']['id'],'action':'approve'})
            guest_account=post('/club/status',{'requestToken':registration['requestToken']})
            fixture=folder/'server.py'
            fixture.write_text((ROOT/'server.py').read_text(encoding='utf-8')
                .replace('allowed_base = re.fullmatch(',"allowed_base = base == '"+RELAY+"' or re.fullmatch(")
                .replace('root = Path(__file__).parent','root = Path('+repr(str(ROOT))+')')
                .replace('import sys\n','import sys\nsys.path.insert(0,'+repr(str(ROOT))+')\n'),encoding='utf-8')
            for index,port in enumerate(PORTS):
                processes.append(subprocess.Popen([sys.executable,str(fixture),'--host','127.0.0.1','--port',str(port),
                    '--data-file',str(folder/f'match-{index}.json')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL))
                wait_url(f'http://127.0.0.1:{port}/api/state')
            with sync_playwright() as p:
                browser=p.chromium.launch();pages=[];errors=[]
                for index,account in enumerate([host_account,guest_account]):
                    page=browser.new_page(viewport={'width':1920,'height':1080});page.set_default_timeout(10000);pages.append(page)
                    page.on('pageerror',lambda error:errors.append(str(error)))
                    page.add_init_script("localStorage.setItem('180hitters.club.v1',"+json.dumps(json.dumps({
                        'accessToken':account['accessToken'],'member':account['member']}))+")")
                    for asset in ['online.js','club.js']:
                        page.route('**/'+asset,lambda route,request,asset=asset:route.fulfill(content_type='text/javascript',
                            body=(ROOT/'dist'/asset).read_text(encoding='utf-8').replace(CENTRAL,RELAY)))
                host,guest=pages
                host.goto(f'http://127.0.0.1:{PORTS[0]}')
                assert host.evaluate('typeof window.DartsAndroid')=='undefined'
                host.locator('.navigation-category[data-menu="online"]').click()
                host.locator('#online-host-open').click();host.locator('#online-game').select_option('killer')
                host.locator('#online-host').click();expect(host.locator('#online-code')).to_have_text(__import__('re').compile('[A-Z2-9]{6}'))
                code=host.locator('#online-code').inner_text()
                host.locator('#online-club-invite').click()
                host.locator('#online-club-player').select_option(registration['member']['id'])
                host.locator('#online-club-send').click()
                expect(host.locator('#online-club-invite-status')).to_contain_text('Uitnodiging verstuurd')
                guest.goto(f'http://127.0.0.1:{PORTS[1]}')
                assert guest.evaluate('typeof window.DartsAndroid')=='undefined'
                expect(guest.locator('#header-menu')).to_be_visible()
                expect(guest.locator('#online-invite-notice')).to_be_visible(timeout=12000)
                expect(guest.locator('#online-invite-notice-text')).to_contain_text('NUC Axel')
                for width,height in [(1920,1080),(1024,600),(393,852),(852,393),(320,640)]:
                    guest.set_viewport_size({'width':width,'height':height})
                    assert guest.locator('#online-invite-notice').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
                    box=guest.locator('#online-invite-notice-open').bounding_box()
                    assert box and 0<=box['x'] and box['x']+box['width']<=width+1
                guest.set_viewport_size({'width':1920,'height':1080})
                screenshot=ROOT/'.repair-check/invite68-nuc.png';screenshot.parent.mkdir(exist_ok=True)
                guest.screenshot(path=str(screenshot))
                # Visibility alone misses the old failure: a modal menu made
                # the body's high-z-index notice inert and covered its button.
                guest.locator('#online-invite-notice-open').click(timeout=2000)
                expect(guest.locator('#online-invitations-dialog')).to_be_visible()
                expect(guest.locator('#online-invitations-list')).to_contain_text(code)
                guest.locator('#online-invitations-close').click()
                # A new invitation must arrive while another settings dialog is
                # open; no refresh, Android bridge or native notifications.
                guest.evaluate("for(const d of document.querySelectorAll('dialog[open]'))d.close();document.querySelector('#appearance-open').click()")
                expect(guest.locator('#appearance-dialog')).to_be_visible()
                host.locator('#online-club-send').click()
                expect(guest.locator('#online-invite-notice')).to_be_visible(timeout=12000)
                guest.locator('#online-invite-notice-open').click(timeout=2000)
                selected_symbol=guest.locator('#online-invitation-symbol').select_option(index=3)[0]
                guest.locator('#online-invitations-list').get_by_role('button',name='Deelnemen',exact=True).click()
                expect(guest.locator('#online-invitations-dialog')).to_be_hidden(timeout=8000)
                joined=guest.request.get(f'http://127.0.0.1:{PORTS[1]}/api/state').json()
                assert joined['match']['state']['players'][1]['sonnySymbol']==selected_symbol
                for page in pages:
                    expect(page.locator('#online-starter')).to_be_visible(timeout=8000)
                    expect(page.locator('dialog[open]')).to_have_count(0,timeout=8000)
                guest.locator('#online-starter-options button').nth(1).click()
                for page in pages:expect(page.locator('#online-starter')).to_be_hidden(timeout=6000)
                guest.locator('.killer-sector[data-number="7"]').click()
                for page in pages:expect(page.locator('.killer-number').nth(1)).to_contain_text('7',timeout=8000)
                assert not errors,errors
                assert post('/club/invitations',{'accessToken':guest_account['accessToken']})['invitations']==[]
                print('PASS two real NUC browsers: invitation delivery, clickable over startup/settings modals, selected symbol, join, agreed starter and live scoring')
                browser.close()
        finally:
            for process in reversed(processes):
                if process.poll() is None:
                    if os.name=='nt':subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                    else:process.terminate()
                process.wait(timeout=15)
