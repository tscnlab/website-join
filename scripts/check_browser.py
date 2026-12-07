#!/usr/bin/env python3
"""Desktop/mobile QA for the public guidance pages and retired project URLs."""
from __future__ import annotations

import functools
import http.server
import json
import os
from pathlib import Path
import threading

from playwright.sync_api import sync_playwright
from build import OUT, ROOT, PUBLIC_PAGES, projects


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_): pass


def check():
    results = ROOT / 'test-results'
    results.mkdir(exist_ok=True)
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(QuietHandler, directory=str(OUT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f'http://127.0.0.1:{server.server_port}'
    failures = []; observations = []
    archived = projects()
    routes = ['/' if name == 'index' else '/' + name + '.html' for name in PUBLIC_PAGES]
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ.get('PLAYWRIGHT_CHROMIUM_EXECUTABLE') or None)
            page = browser.new_page(viewport={'width':1440,'height':1000}, device_scale_factor=1, reduced_motion='reduce')
            page.on('pageerror', lambda error: failures.append(str(error)))
            page.on('response', lambda response: failures.append(f'HTTP {response.status}: {response.url}') if response.status >= 400 else None)
            page.goto(origin, wait_until='networkidle')
            page.screenshot(path=str(results/'desktop-home.png'), full_page=False)
            page.keyboard.press('Tab')
            assert page.locator('.skip-link').evaluate('(el) => el === document.activeElement')
            page.get_by_role('link', name='Job vacancies').click()
            assert page.locator('h1').inner_text() == 'Jobs'
            assert page.get_by_role('heading', name='PhD position in human visual and circadian neuroscience', exact=True).is_visible()
            with page.expect_download() as job_download:
                page.get_by_role('link', name='Download the full PhD advert (PDF)').click()
            advert = '20261207-tSCN-PhD-Human-Visual-and-Circadian-Neuroscience.pdf'
            assert job_download.value.suggested_filename == advert
            assert job_download.value.failure() is None
            assert Path(job_download.value.path()).read_bytes() == (ROOT / 'assets/jobs' / advert).read_bytes()
            page.get_by_role('link', name='Funding and fellowships', exact=True).click()
            page.get_by_role('link', name='contact us with your research idea and the programme you have in mind').click()
            assert page.url.endswith('/apply.html#fellowships-and-research-visits')
            page.goto(origin)
            page.get_by_role('link', name='PhD programmes and deadlines').click()
            assert page.locator('h1').inner_text() == 'PhD opportunities'
            page.get_by_role('link', name='How to apply', exact=True).last.click()
            assert page.url.endswith('/apply.html#phd-opportunities')
            page.goto(origin)
            page.locator('main').get_by_role('link', name='Research visits').click()
            for name, anchor in [('DAAD', 'daad'), ('Erasmus+', 'erasmus')]:
                page.locator('main').get_by_role('link', name=name, exact=True).click()
                assert page.url.endswith('/funding.html#' + anchor)
                assert page.locator('#' + anchor).is_visible()
                page.go_back()
            page.get_by_role('link', name='How to enquire about a research visit').click()
            assert page.url.endswith('/apply.html#fellowships-and-research-visits')
            page.goto(origin)
            page.get_by_role('link', name='Theses and internships').click()
            assert page.locator('h1').inner_text() == 'BSc/MSc projects and research internships'
            with page.expect_download() as download:
                page.get_by_role('link', name='Download student guidance (PDF)').click()
            assert download.value.suggested_filename == 'student-projects.pdf'
            assert download.value.failure() is None
            # Old filter URLs still lead to useful general guidance, without a catalogue.
            page.goto(origin + '/student-projects.html?q=engineering&location=Remote')
            assert page.locator('h1').inner_text() == 'BSc/MSc projects and research internships'
            assert page.locator('.project-card, #project-search, #location-filter').count() == 0
            # API requests deliberately expect 404 and do not enter the page error collector.
            for project in archived:
                for suffix in ('/', '/index.html', '/advert.pdf'):
                    response = page.request.get(origin + '/projects/' + project['slug'] + suffix)
                    assert response.status == 404, response.url
            assert page.request.get(origin + '/collaborations.html').status == 404
            for width,height in [(1440,1000),(390,844),(320,740)]:
                page.set_viewport_size({'width':width,'height':height})
                for route in routes:
                    page.goto(origin + route, wait_until='networkidle')
                    assert page.locator('h1').count() == 1, route
                    assert page.locator('main').count() == 1, route
                    assert page.locator('.project-card, #project-search, #location-filter, .programme-list').count() == 0, route
                    assert page.locator('a[href*="collaborations.html"], a[href*="#wildcard-collaborations"]').count() == 0, route
                    links = page.locator('.site-nav a')
                    assert links.count() == 9, route
                    for link in links.all():
                        assert link.is_visible(), f'Hidden navigation link: {route}'
                        box = link.bounding_box()
                        assert box and box['x'] >= 0 and box['x'] + box['width'] <= width + 1, route
                        assert box['y'] >= 0 and box['y'] + box['height'] <= height, f'Navigation outside initial viewport: {route}'
                    assert not page.evaluate('document.documentElement.scrollWidth > innerWidth + 1'), route
                    broken = page.locator('img').evaluate_all('(imgs) => imgs.filter(i => !i.complete || !i.naturalWidth).map(i => i.src)')
                    assert not broken, broken
                    if width == 390 or (width == 1440 and route in ['/','/student-projects.html','/phd.html']):
                        name = route.strip('/').replace('/','-') or 'home'
                        page.screenshot(path=str(results/f'{width}-{name}.png'), full_page=True)
                observations.append(f'{len(routes)} routes checked at {width} × {height}')
                print(observations[-1], flush=True)
            # All guidance and navigation remain usable with JavaScript disabled.
            context = browser.new_context(java_script_enabled=False)
            plain = context.new_page(); plain.goto(origin)
            for name in ['PhD opportunities', 'Research visits']:
                plain.get_by_role('navigation').get_by_role('link', name=name, exact=True).click()
                assert plain.locator('h1').inner_text() == name
            plain.goto(origin)
            plain.get_by_role('link', name='Theses and internships').click()
            assert plain.get_by_role('link', name='Download student guidance (PDF)').is_visible()
            context.close()
            # Directly opened HTML keeps explicit relative file destinations.
            offline = browser.new_page(viewport={'width':556,'height':851})
            offline.on('pageerror', lambda error: failures.append('Local HTML: ' + str(error)))
            home_file = (OUT / 'index.html').as_uri()
            student_file = (OUT / 'student-projects.html').as_uri()
            offline.goto(home_file)
            offline.get_by_role('link', name='Theses and internships').click()
            assert offline.url == student_file
            for filename in PUBLIC_PAGES:
                offline.goto((OUT / (filename + '.html')).as_uri())
                offline.get_by_role('navigation').get_by_role('link',name='BSc/MSc projects and research internships',exact=True).click()
                assert offline.url == student_file
            offline.goto((OUT / 'programmes.html').as_uri())
            offline.locator('main').get_by_role('link', name='student guidance page').click()
            assert offline.url == student_file
            observations.append(f'{len(archived) * 3} retired project URLs and the withdrawn collaboration page return 404; all root pages support file:// navigation')
            offline.close(); browser.close()
        assert not failures, '\n'.join(failures)
        report = {'result':'PASS','public_pages':len(routes),'unpublished_projects':len(archived),
                  'layout_checks':observations,
                  'behaviour':['Opportunity and application navigation','Funding anchors','Keyboard skip link',
                               'General guidance and PhD advert PDF downloads','No project listings or discovery UI',
                               'Retired project and collaboration URLs return 404','No-JavaScript and local HTML navigation'],
                  'browser_errors':failures}
        (results/'browser-report.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps(report,indent=2))
    finally:
        server.shutdown(); server.server_close()


if __name__ == '__main__': check()
