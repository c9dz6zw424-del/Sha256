from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from threading import Thread
import json
import os
import tempfile
import wave
from playwright.sync_api import sync_playwright, expect

assets = Path(__file__).resolve().parents[1] / 'web'
server = None
base_url = os.environ.get('STUDIO_TEST_URL')
if base_url is None:
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=assets))
    Thread(target=server.serve_forever, daemon=True).start()
    base_url = f'http://127.0.0.1:{server.server_port}'

with tempfile.TemporaryDirectory() as base, sync_playwright() as browser_tools:
    audio = Path(base, 'sample.wav')
    with wave.open(str(audio), 'wb') as stream:
        stream.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
        stream.writeframes(b'\0\0' * 32000)
    browser = browser_tools.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
    page = browser.new_page(viewport={'width': 360, 'height': 780}, accept_downloads=True)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(base_url)
    expect(page).to_have_title('ستوديو٣٦٢٢')
    assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
    expect(page.locator('#home h1')).to_have_text('الفراشة')
    assert page.locator('#home .entrance-link').count() == 3
    page.locator('#home .cover [data-page=write]').click()
    expect(page).to_have_url(base_url.rstrip('/') + '/#kitabat')
    expect(page.locator('#write h1')).to_have_text('Kitabat 3622')
    page.locator('#openStory').click()
    expect(page.locator('#storyDialog')).to_be_visible()
    page.locator('#closeStory').click()
    expect(page.locator('#storyDialog')).to_be_hidden()
    page.locator('#draftTitle').fill('نص بدر')
    page.locator('#draftBody').fill('سطر أول\nسطر ثاني')
    page.reload()
    expect(page.locator('#write')).to_be_visible()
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
    expect(page.locator('#playlist li')).to_have_count(2)
    page.locator('#audioFile').set_input_files(audio)
    page.wait_for_function('() => document.querySelector("#player").readyState >= 2')
    page.locator("#toggleAudio").click()
    page.wait_for_function("() => document.querySelector(\"#player\").currentTime > 0")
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
    page.locator('nav [data-page=shouf]').click()
    expect(page.locator('#shouf h1')).to_have_text('Shouf3622')
    expect(page.locator('#playVideo')).to_be_enabled()
    page.locator('#playVideo').click()
    page.wait_for_function('() => document.querySelector("#videoPlayer").currentTime > 0')
    page.locator('#videoFile').set_input_files(assets / 'media/after-hours.mp4')
    expect(page.locator('#videoName')).to_have_text('after-hours')
    page.locator('#editVideo').click()
    page.locator('#clipTitle').fill('معاينة محفوظة')
    page.locator('#clipStart').fill('1')
    page.locator('#clipEnd').fill('2')
    page.locator('#saveVideo').click()
    expect(page.locator('#videoEditor')).to_be_hidden()
    expect(page.locator('#videoList')).to_contain_text('معاينة محفوظة')
    page.reload()
    page.locator('#videoList button').get_by_text('معاينة محفوظة').click()
    expect(page.locator('#videoName')).to_have_text('معاينة محفوظة')
    expect(page.locator('#editVideo')).to_be_enabled()
    page.locator('#editVideo').click()
    expect(page.locator('#clipStart')).to_have_value('1.00')
    expect(page.locator('#clipEnd')).to_have_value('2.00')
    page.locator('#closeVideoEditor').click()
    page.locator('.brand').click()
    expect(page.locator('#home')).to_be_visible()
    page.go_back()
    expect(page.locator('#shouf')).to_be_visible()
    if os.environ.get('STUDIO_TEST_VOICE') == '1':
        page.locator('nav [data-page=write]').click()
        page.locator('#draftBody').fill('هلا بدر.')
        page.locator('#readDraft').click()
        expect(page.locator('#draftVoice')).to_be_visible(timeout=430000)
        page.wait_for_function('() => document.querySelector("#draftVoice").readyState >= 2')
        assert page.locator('#draftVoice').evaluate('audio => audio.duration > 0')
        print('PASS: Kitabat Chatterbox button generated and loaded a real WAV.', flush=True)
    assert not errors, errors

    desktop = browser.new_page(viewport={'width': 1440, 'height': 960})
    desktop.goto(base_url)
    expect(desktop.locator('#home h1')).to_have_text('الفراشة')
    assert desktop.evaluate('document.documentElement.scrollWidth === innerWidth')
    assert desktop.locator('.cover-picture').evaluate('image => image.complete && image.naturalWidth > 0')
    print('PASS: 360px/1440px Studio home, section routing, story modal, drafts and exports, audio playback and cues, video import, trim range save and reload.')
    browser.close()
if server:
    server.shutdown()
