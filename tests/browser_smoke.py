from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from threading import Thread
import json
import tempfile
import wave
from playwright.sync_api import sync_playwright, expect

assets = Path(__file__).resolve().parents[1] / 'app/src/main/assets'
server = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=assets))
Thread(target=server.serve_forever, daemon=True).start()

with tempfile.TemporaryDirectory() as base, sync_playwright() as browser_tools:
    audio = Path(base, 'sample.wav')
    with wave.open(str(audio), 'wb') as stream:
        stream.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
        stream.writeframes(b'\0\0' * 32000)
    browser = browser_tools.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
    page = browser.new_page(viewport={'width': 360, 'height': 780}, accept_downloads=True)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(f'http://127.0.0.1:{server.server_port}')
    expect(page).to_have_title('ستوديو٣٦٢٢')
    assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
    page.locator('main [data-page=write]').click()
    page.locator('#draftTitle').fill('نص بدر')
    page.locator('#draftBody').fill('سطر أول\nسطر ثاني')
    page.reload()
    page.locator('nav [data-page=write]').click()
    expect(page.locator('#draftBody')).to_have_value('سطر أول\nسطر ثاني')
    with page.expect_download() as export:
        page.locator('#exportDraft').click()
    assert export.value.path().read_text() == 'سطر أول\nسطر ثاني'
    page.locator('#draftToShouf').click()
    expect(page.locator('#sceneCaption')).to_have_value('سطر أول\nسطر ثاني')
    page.locator('#sceneDuration').fill('7')
    page.locator('#saveScene').click()
    page.locator('#sceneTitle').fill('المشهد الثاني')
    page.locator('#sceneCaption').fill('نهاية')
    page.locator('#saveScene').click()
    page.locator('#sceneList li').nth(1).get_by_role('button', name='فوق').click()
    with page.expect_download() as export:
        page.locator('#exportSrt').click()
    assert export.value.path().read_text() == '1\n00:00:00,000 --> 00:00:05,000\nنهاية\n\n2\n00:00:05,000 --> 00:00:12,000\nسطر أول\nسطر ثاني\n'
    with page.expect_download() as export:
        page.locator('#exportProject').click()
    assert [x['seconds'] for x in json.loads(export.value.path().read_text())['scenes']] == [5, 7]
    page.locator('nav [data-page=listen]').click()
    page.locator('#audioFile').set_input_files(audio)
    page.wait_for_function('() => document.querySelector("audio").readyState >= 2')
    page.locator("#player").evaluate("player => player.play()")
    page.wait_for_function("() => document.querySelector(\"audio\").currentTime > 0")
    page.locator("#player").evaluate("player => { player.pause(); player.currentTime = 0; }")
    page.locator('#cueNote').fill('بداية')
    page.locator('#addCue').click()
    expect(page.locator('#cueList')).to_contain_text('بداية')
    with page.expect_download() as export:
        page.locator('#exportCues').click()
    assert export.value.path().read_text() == '00:00:00,000  بداية'
    page.reload()
    page.locator('nav [data-page=listen]').click()
    page.locator('#audioFile').set_input_files(audio)
    expect(page.locator('#cueList')).to_contain_text('بداية')
    assert not errors, errors
    print('PASS: 360px RTL, draft persistence and TXT, draft-to-scene, reordering, SRT, JSON, WAV metadata, timed cues, cue persistence and export.')
    browser.close()
server.shutdown()
