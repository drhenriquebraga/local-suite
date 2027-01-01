import json
import os
from pathlib import Path
import tempfile
import urllib.request
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:8914'
out = Path(tempfile.mkdtemp(prefix='radai_lung_chrome_v814_'))
data = json.load(urllib.request.urlopen(BASE + '/fixture'))
assert data['synthetic'] is True
errors = []
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe', headless=True)
    context = browser.new_context(viewport={'width': 1280, 'height': 900})
    page = context.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(BASE + '/lung/4d')
    page.wait_for_load_state('networkidle')
    page.screenshot(path=str(out / 'initial.png'), full_page=True)
    print(json.dumps({'buttons': page.locator('button').all_text_contents(), 'errors': errors}), flush=True)
    page.goto(BASE + '/lote?protocolo_3d=anatomia_toracica')
    page.wait_for_load_state('networkidle')
    if not page.locator('#cx1_pasta').is_visible():
        page.locator('#cd_add').click()
    page.locator('#cx1_pasta').fill(data['data'])
    page.evaluate("uiDias('cx1_dias',0)")
    page.locator('#cx1_form button[type=submit]').click()
    page.wait_for_function("SERIES.length===3 && Object.keys(OPC).length>0")
    page.screenshot(path=str(out / 'batch-loaded.png'), full_page=True)
    page.locator('#linha_0 button[onclick="alternar(0)"]').click()
    page.locator('#tab button[data-v=fast]:enabled').first.click()
    snapshot = page.evaluate("({pasta:el('pasta').value,choices:JSON.stringify(ESCOLHA),n:carrinhoLista().length,dias:uiDias('cx1_dias')})")
    assert snapshot['n'] > 0
    page.goto(BASE + '/lung/4d')
    page.go_back()
    page.wait_for_function("SERIES.length===3 && Object.keys(ESCOLHA).length>0")
    restored = page.evaluate("({pasta:el('pasta').value,choices:JSON.stringify(ESCOLHA),n:carrinhoLista().length,dias:uiDias('cx1_dias')})")
    assert restored == snapshot, (snapshot, restored)
    page.screenshot(path=str(out / 'batch-draft-restored.png'), full_page=True)
    fresh = context.new_page()
    fresh.goto(BASE + '/lote')
    fresh.wait_for_load_state('networkidle')
    assert fresh.evaluate("sessionStorage.getItem('radai_lote_rascunho_v814')") is None
    fresh.close()
    assert not errors, errors
    context.close()
    browser.close()
print(json.dumps({'ok': True, 'screenshots': str(out), 'console_errors': errors}))
