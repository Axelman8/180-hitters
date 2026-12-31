"""A phone-controlled visit must stay visible on the physical NUC screen."""
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as temporary:
    server = subprocess.Popen(
        [sys.executable, str(ROOT / 'server.py'), '--host', '127.0.0.1',
         '--port', '8794', '--data-file', str(Path(temporary) / 'match.json')],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(1)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            nuc = browser.new_page(viewport={'width': 1280, 'height': 800})
            phone = browser.new_page(viewport={'width': 393, 'height': 852})
            base = 'http://127.0.0.1:8794'
            nuc.goto(base)
            match = nuc.evaluate("""async () => {
                const {newMatch} = await import('/engine.js');
                return {state:newMatch(['A','B'],301,'double',3,{game:'x01'}),undo:[]};
            }""")
            revision = nuc.request.get(base + '/api/state').json()['revision']
            assert nuc.request.post(base + '/api/state', data={'revision': revision, 'match': match}).ok
            expect(nuc.locator('#game')).to_be_visible()
            expect(nuc.locator('#header-menu')).to_be_hidden()

            phone.goto(base + '/?remote=1')
            expect(phone.locator('#header-menu')).to_be_visible()
            expect(nuc.locator('#header-menu')).to_be_hidden()
            phone.evaluate("document.dispatchEvent(new Event('close-navigation'))")
            expect(phone.locator('#game')).to_be_visible(timeout=10000)

            nuc.locator('#toggle-toolbar').click()
            expect(nuc.locator('#header-menu')).to_be_visible()
            phone.locator('#mode-dart').click()
            phone.locator('#board-keys').get_by_role('button', name='20', exact=True).click()
            expect(nuc.locator('#header-menu')).to_be_hidden(timeout=5000)
            expect(nuc.locator('#dart-slots span').first).to_have_text('20')
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=5)
