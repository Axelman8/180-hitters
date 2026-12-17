"""One profile on NUC/mobile, pairing and targeted invitations through a real isolated registry."""
from pathlib import Path
from urllib.request import Request, urlopen
import json, os, socket, subprocess, sys, tempfile, time, mimetypes
from urllib.parse import unquote,urlsplit
from urllib.error import HTTPError
import playwright
from playwright.sync_api import sync_playwright, expect

ASSETS=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else None
ROOT=Path(__file__).resolve().parents[1]
CENTRAL='https://180-hitters-online.180-hitters-online.workers.dev'
with socket.socket() as available:
    available.bind(('127.0.0.1',0));RELAY_PORT=available.getsockname()[1]
RELAY='http://127.0.0.1:'+str(RELAY_PORT)
PORTS=[8896,8897,8898]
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
            host_account=post('/club/admin/activate',{'name':'Axel mobiel','adminCode':'fixture-admin'})
            registration=post('/club/register',{'name':'Leen','clubCode':'fixture-club'})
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
                for index,account in enumerate([host_account,guest_account,None]):
                    page=browser.new_page(viewport={'width':393,'height':852} if index!=1 else {'width':1920,'height':1080});page.set_default_timeout(12000);pages.append(page)
                    page.on('pageerror',lambda error:errors.append(str(error)))
                    # Routing the legacy HTML makes Chromium classify the isolated relay
                    # as a local-network resource. This permission is fixture-only.
                    if ASSETS:page.context.grant_permissions(['local-network-access'],origin=f'http://127.0.0.1:{PORTS[index]}')
                    if account:page.add_init_script("localStorage.setItem('180hitters.club.v1',"+json.dumps(json.dumps({'accessToken':account['accessToken'],'member':account['member']}))+")")
                    if index!=1:page.add_init_script("window.DartsAndroid={isLocalMode:()=>true,configureClubPlayerNotifications:t=>window.notificationToken=t,clearClubProfileNotifications:()=>window.notificationToken=''}")
                    for asset in ['online.js','club.js']:
                        page.route('**/'+asset,lambda route,request,asset=asset:route.fulfill(content_type='text/javascript',body=(ROOT/'dist'/asset).read_text(encoding='utf-8').replace(CENTRAL,RELAY)))
                    if ASSETS:
                        def assets(route):
                            path=unquote(urlsplit(route.request.url).path);file=(ASSETS/(path.lstrip('/') or 'index.html')).resolve()
                            if not path.startswith('/api/') and file.is_relative_to(ASSETS) and file.is_file():
                                if file.suffix=='.js':route.fulfill(body=file.read_text(encoding='utf-8').replace(CENTRAL,RELAY),content_type='text/javascript')
                                else:route.fulfill(path=file,content_type=mimetypes.guess_type(file)[0] or 'application/octet-stream')
                            else:route.fallback()
                        page.route(f'http://127.0.0.1:{PORTS[index]}/**',assets)
                    page.goto(f'http://127.0.0.1:{PORTS[index]}' + ('/?android=1' if index!=1 else ''))
                host,nuc,mobile=pages
                for page in [host,nuc]:
                    try:page.wait_for_function("JSON.parse(localStorage.getItem('180hitters.club.v1')).device?.id")
                    except Exception:
                        print('Fixture app errors:',errors,flush=True)
                        print(page.evaluate("({member:JSON.parse(localStorage.getItem('180hitters.club.v1'))?.member,status:document.querySelector('#club-status')?.textContent})"),flush=True)
                        raise
                nuc.locator('.navigation-category[data-menu="online"]').click();nuc.locator('#club-profile-open').click()
                nuc.locator('#club-device-kind').select_option('nuc');nuc.locator('#club-device-name').fill('Leen NUC');nuc.locator('#club-device-save').click();expect(nuc.locator('#club-status')).to_have_text('Apparaat opgeslagen.')
                nuc.locator('#club-pair-create').click();expect(nuc.locator('#club-pair-code-box')).to_be_visible()
                code=nuc.locator('#club-pair-code').inner_text()
                mobile.locator('.navigation-category[data-menu="online"]').click();mobile.locator('#club-profile-open').click()
                mobile.locator('#club-device-kind').select_option('mobiel');mobile.locator('#club-device-name').fill('Leen telefoon');mobile.locator('#club-pair-input').fill(code);mobile.locator('#club-pair-join').click()
                expect(mobile.locator('#club-status')).to_contain_text('gekoppeld aan Leen')
                expect(mobile.locator('#club-device-list')).to_contain_text('Leen NUC');expect(mobile.locator('#club-device-list')).to_contain_text('Leen telefoon')
                profile=lambda page:page.evaluate("JSON.parse(localStorage.getItem('180hitters.club.v1'))")
                nuc_profile,mobile_profile=profile(nuc),profile(mobile)
                assert nuc_profile['member']['id']==mobile_profile['member']['id']
                assert nuc_profile['accessToken']!=mobile_profile['accessToken']
                if not ASSETS:assert mobile.evaluate('window.notificationToken')==mobile_profile['accessToken']
                assert 'adminToken' not in mobile_profile and 'requestToken' not in mobile_profile
                # The profile remains usable with finger-sized actions and the back button at the top.
                for width,height in [(320,640),(393,852),(744,900),(1024,600),(1920,1080)]:
                    mobile.set_viewport_size({'width':width,'height':height})
                    assert mobile.locator('#club-dialog').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
                    assert mobile.locator('#club-pair-create').evaluate('e=>e.getBoundingClientRect().height>=44')
                mobile.set_viewport_size({'width':393,'height':852})
                out=ROOT/'.repair-check/devices89';out.mkdir(parents=True,exist_ok=True);mobile.screenshot(path=str(out/'profile-phone.png'))
                host.locator('.navigation-category[data-menu="online"]').click();host.locator('#online-host-open').click();host.locator('#online-game').select_option('killer');host.locator('#online-host').click()
                expect(host.locator('#online-code')).to_have_text(__import__('re').compile('[A-Z2-9]{6}'))
                host.locator('#online-club-invite').click();host.locator('#online-club-player').select_option(registration['member']['id'])
                expect(host.locator('#online-club-device')).to_contain_text('NUC');expect(host.locator('#online-club-device')).to_contain_text('Mobiel')
                host.locator('#online-club-device').select_option(nuc_profile['device']['id']);host.screenshot(path=str(out/'choose-nuc-phone.png'));host.locator('#online-club-send').click()
                expect(host.locator('#online-club-invite-status')).to_contain_text('op Leen NUC')
                expect(nuc.locator('#online-invite-notice')).to_be_visible(timeout=14000)
                # Force an independent inbox check: the mobile's token cannot receive a NUC-targeted invitation.
                assert post('/club/invitations',{'accessToken':mobile_profile['accessToken']})['invitations']==[]
                expect(mobile.locator('#online-invite-notice')).to_be_hidden()
                nuc.locator('#online-invite-notice-close').click()
                host.locator('#online-club-device').select_option(mobile_profile['device']['id']);host.locator('#online-club-send').click()
                expect(mobile.locator('#online-invite-notice')).to_be_visible(timeout=14000)
                expect(nuc.locator('#online-invite-notice')).to_be_hidden()
                mobile.locator('#online-invite-notice-open').click();expect(mobile.locator('#online-invitations-list')).to_contain_text('Axel mobiel')
                mobile.locator('#online-invitations-list').get_by_role('button',name='Deelnemen',exact=True).click()
                expect(host.locator('#online-starter')).to_be_visible(timeout=10000);expect(mobile.locator('#online-starter')).to_be_visible(timeout=10000)
                try:post('/rooms/'+host.locator('#online-code').inner_text()+'/join',{'accessToken':nuc_profile['accessToken'],'supportedGames':['killer']})
                except HTTPError as error:
                    assert error.code==409 and 'al mee' in json.load(error)['error']
                else:raise AssertionError('The same profile occupied a second player seat')
                assert not errors,errors
                browser.close()
            print('PASS mobile host -> chosen NUC/mobile recipient, code pairing into one profile, independent notification tokens, responsive profile and online joining')
        finally:
            for process in reversed(processes):
                if os.name=='nt':subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                else:process.terminate()
                try:process.wait(timeout=8)
                except subprocess.TimeoutExpired:process.kill();process.wait()
