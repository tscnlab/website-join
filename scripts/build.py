#!/usr/bin/env python3
"""Build public guidance; retain individual project records as unpublished sources."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import urllib.request
from datetime import date
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit, urlunsplit
from xml.etree import ElementTree

import yaml
from bs4 import BeautifulSoup
from markdown_it import MarkdownIt
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '_site'
GEN = ROOT / '_generated'
LOGO = ROOT / 'assets/tscn-logo.png'
LOGO_URL = 'https://raw.githubusercontent.com/tscnlab/Templates/main/logo/logo_with_text-01.png'
LOGO_SHA = 'ad721549a8fd502f376ead0afa3426265bca46491607bfea3043db5e7dbb6ee3'
LOCATIONS = {'Tübingen', 'Munich'}
FORMATS = {"Master's thesis", 'Research internship', 'Erasmus+ research placement', 'Engineering project'}
THEMES = {'Human photobiology', 'Measuring the environment', 'Sleep, brain and sensory function', 'Clinical translation', 'Circadian health in society'}
REQUIRED = {'title', 'subtitle', 'slug', 'lang', 'location', 'formats', 'primary-theme', 'backgrounds', 'methods', 'status', 'disclosure'}
HEADINGS = {'en': ['The question', 'The project', 'What you will do', 'Possible scope'], 'de': ['Die Frage', 'Das Projekt', 'Ihre Aufgaben', 'Möglicher Umfang']}
PRIVATE = re.compile(r'(^|[/_.-])(private|confidential|protocols|pilot-data|implementation-notes|\.env)([/_.-]|$)', re.I)
MD = MarkdownIt('commonmark', {'html': False})
PUBLIC_PAGES = ('index', 'student-projects', 'jobs', 'phd', 'research-visits', 'about', 'expectations', 'funding', 'apply', 'programmes', '404')


def read_project(path: Path) -> dict:
    text = path.read_text(encoding='utf-8')
    match = re.fullmatch(r'---\n(.*?)\n---\n(.*)', text, re.S)
    if not match:
        raise ValueError(f'{path}: expected YAML front matter')
    data = yaml.safe_load(match[1])
    if not isinstance(data, dict):
        raise ValueError(f'{path}: metadata must be a mapping')
    return {**data, 'body': match[2].strip(), 'path': path}


def validate_record(p: dict) -> None:
    name = str(p['path'].relative_to(ROOT)) if p['path'].is_relative_to(ROOT) else str(p['path'])
    missing = REQUIRED - p.keys()
    if missing:
        raise ValueError(f'{name}: missing metadata {sorted(missing)}')
    if not isinstance(p['slug'], str) or not re.fullmatch(r'[a-z]+(?:-[a-z]+)*', p['slug']):
        raise ValueError(f'{name}: slug must contain only semantic lowercase words, no digits')
    if p['path'].parent.name != p['slug']:
        raise ValueError(f'{name}: slug must match directory')
    if p['lang'] not in HEADINGS:
        raise ValueError(f'{name}: lang must be en or de')
    for key in ('title', 'subtitle', 'primary-theme'):
        if not isinstance(p[key], str) or not p[key].strip():
            raise ValueError(f'{name}: {key} must be non-empty text')
    if re.match(r'^(?:project\s*)?(?:\d+|[IVX]+)[.:-]\s', p['title'], re.I):
        raise ValueError(f'{name}: no numbered project titles')
    for key in ('location', 'formats', 'backgrounds', 'methods'):
        if not isinstance(p[key], list) or not p[key] or any(not isinstance(x, str) or not x.strip() for x in p[key]):
            raise ValueError(f'{name}: {key} must be a non-empty list of strings')
        if len(set(p[key])) != len(p[key]):
            raise ValueError(f'{name}: duplicate {key}')
    if not set(p['location']) <= LOCATIONS or not set(p['formats']) <= FORMATS:
        raise ValueError(f'{name}: unsupported location or format')
    if p['primary-theme'] not in THEMES:
        raise ValueError(f'{name}: unsupported primary theme')
    if p['status'] not in {'open', 'paused', 'closed'} or p['disclosure'] not in {'standard', 'teaser'}:
        raise ValueError(f'{name}: unsupported status or disclosure')
    headings = re.findall(r'^## (.+)$', p['body'], re.M)
    if headings != HEADINGS[p['lang']]:
        raise ValueError(f'{name}: use the four documented section headings, in order')
    # A deliberately small common Markdown subset keeps both renderers faithful.
    supported = {'heading_open', 'heading_close', 'paragraph_open', 'paragraph_close', 'inline', 'bullet_list_open', 'bullet_list_close', 'list_item_open', 'list_item_close'}
    for token in MD.parse(p['body']):
        if token.type not in supported or (token.type == 'heading_open' and token.tag != 'h2'):
            raise ValueError(f'{name}: unsupported Markdown block {token.type}; use paragraphs, H2 headings and bullets')
        if token.type == 'inline' and any(t.type not in {'text','softbreak','strong_open','strong_close','em_open','em_close','link_open','link_close','code_inline'} for t in token.children or []):
            raise ValueError(f'{name}: unsupported inline Markdown')
    if len(p['body'].split()) > 330:
        raise ValueError(f'{name}: keep the advert under 330 words for a legible A4 page')
    if re.search(r'\{\{|<[/!a-zA-Z]|^```', p['body'], re.M):
        raise ValueError(f'{name}: raw HTML, includes and executable code are not supported in public adverts')


def projects() -> list[dict]:
    paths = sorted((ROOT / 'projects').glob('*/index.qmd'))
    if not paths:
        raise ValueError('No project sources found')
    extra = set((ROOT / 'projects').rglob('*.qmd')) - set(paths)
    if extra:
        raise ValueError(f'Noncanonical project QMD files: {extra}')
    records = [read_project(path) for path in paths]
    for p in records:
        validate_record(p)
    if len({p['slug'] for p in records}) != len(records):
        raise ValueError('Duplicate project slugs')
    return records


def shared() -> dict:
    data = yaml.safe_load((ROOT / 'shared/content.yml').read_text(encoding='utf-8'))
    updated = date.fromisoformat(str(data['last_updated']))
    data['last_updated'] = updated.isoformat()
    months = {
        'en': 'January February March April May June July August September October November December'.split(),
        'de': 'Januar Februar März April Mai Juni Juli August September Oktober November Dezember'.split(),
    }
    for lang, names in months.items():
        data[lang]['updated_date'] = f'{updated.day}{"." if lang == "de" else ""} {names[updated.month - 1]} {updated.year}'
    return data


def ensure_logo() -> None:
    if not LOGO.exists():
        LOGO.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(LOGO_URL, timeout=30) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != LOGO_SHA:
            raise ValueError('Canonical logo changed; review upstream before updating the digest')
        LOGO.write_bytes(data)
    if hashlib.sha256(LOGO.read_bytes()).hexdigest() != LOGO_SHA:
        raise ValueError('Logo differs from the verified canonical asset')


def check_tracked_private() -> None:
    result = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError('Cannot inspect tracked files for private material: ' + result.stderr)
    bad = [s for s in result.stdout.split('\0') if s and (PRIVATE.search(s) or Path(s).suffix in {'.pem', '.key'})]
    if bad:
        raise ValueError(f'Private material must not be tracked: {bad}')


def prepare() -> None:
    archived = projects(); ensure_logo(); check_tracked_private(); s = shared()
    GEN.mkdir(exist_ok=True)
    (GEN / 'shared.json').write_text(json.dumps(s, ensure_ascii=False), encoding='utf-8')
    for name in ('about', 'expectations', 'funding', 'apply'):
        (GEN / f'{name}.md').write_text(s['en'][name], encoding='utf-8')
    (GEN / 'jobs-status.md').write_text(s['en']['jobs_status'] + '\n', encoding='utf-8')
    # Generated discovery content must not survive the retirement of the adverts.
    for name in ('catalogue.md', 'programmes.md'):
        (GEN / name).unlink(missing_ok=True)
    print(f'Validated {len(archived)} unpublished project records; prepared general guidance.')


def pdfs() -> None:
    from pdfs import render_guidance_pdf
    ensure_logo()
    render_guidance_pdf(OUT / 'student-projects.html', shared(), LOGO, OUT / 'student-projects.pdf')
    print('Generated general student guidance PDF; archived student adverts remain unpublished.')


def norm(text: str) -> str:
    return re.sub(r'\s+', '', html.unescape(text)).replace('’', "'").casefold()


def unpublished_mentions(text: str, archived: list[dict]) -> list[str]:
    compact = norm(text)
    return [p['slug'] for p in archived if norm(p['title']) in compact or p['slug'].casefold() in compact]


def portable_links() -> None:
    """Use explicit relative files, including index.html, for offline navigation.

    Quarto normally shortens directory-index links for HTTP hosting. A file://
    browser does not resolve those directories to index.html automatically.
    Keep published routes intact while making the rendered folder browsable.
    """
    for page in OUT.rglob('*.html'):
        soup = BeautifulSoup(page.read_text(encoding='utf-8'), 'html.parser')
        changed = False
        for link in soup.select('a[href]'):
            url = urlsplit(link['href'])
            if url.scheme or url.netloc or not url.path:
                continue
            target = (OUT / unquote(url.path).lstrip('/') if url.path.startswith('/') else page.parent / unquote(url.path)).resolve()
            directory = target.is_dir()
            if directory:
                target /= 'index.html'
            if (directory or url.path.startswith('/')) and target.is_relative_to(OUT.resolve()):
                relative = Path(os.path.relpath(target, page.parent)).as_posix()
                link['href'] = urlunsplit(('', '', quote(relative, safe='/.-'), url.query, url.fragment))
                changed = True
        if changed:
            page.write_text(str(soup), encoding='utf-8')


def validate_output() -> None:
    from pdfs import guidance_blocks
    ps = projects(); errors = []; pages = list(OUT.rglob('*.html')); s = shared()
    expected_pages = {OUT / (name + '.html') for name in PUBLIC_PAGES}
    for missing in expected_pages - set(pages):
        errors.append(f'Missing public HTML: {missing.name}')
    pdf = OUT / 'student-projects.pdf'
    guidance_source = OUT / 'student-projects.html'
    pdf_text = ''
    if not pdf.is_file():
        errors.append('Missing PDF: student-projects.pdf')
    else:
        reader = PdfReader(pdf)
        if not reader.pages:
            errors.append('Student guidance PDF is empty')
        if reader.metadata.author != s['unit_name']:
            errors.append('Student guidance PDF must use the full unit author name')
        body_pages = []
        for number, page in enumerate(reader.pages, 1):
            if abs(float(page.mediabox.width) - 595.276) > 1 or abs(float(page.mediabox.height) - 841.89) > 1:
                errors.append('Student guidance PDF must use A4 pages')
            text = page.extract_text()
            pdf_text += text
            if norm(s['unit_name']) not in norm(text) or norm(s['en']['updated_date']) not in norm(text):
                errors.append(f'Student guidance PDF footer missing on page {number}')
            footer = f'join.tscnlab.org/student-projects.html · Last updated: {s["en"]["updated_date"]} · Page {number}'
            body_pages.append(norm(text).replace(norm(s['unit_name']), '', 1).replace(norm(footer), '', 1))
        pdf_links = {str(annotation.get_object().get('/A', {}).get('/URI', ''))
                     for page in reader.pages for annotation in page.get('/Annots', [])}
        pdf_text += str(reader.metadata) + ' '.join(pdf_links)
        if guidance_source.is_file():
            blocks = guidance_blocks(guidance_source, s['site_url'].rstrip('/') + '/student-projects.html')
            body = ''.join(body_pages)
            for block in blocks:
                if norm(block['text']) not in body:
                    errors.append(f'Guidance PDF content missing or clipped: {block["text"][:70]}')
            expected_links = {link for block in blocks for link in block['links']}
            for link in expected_links - pdf_links:
                errors.append(f'Guidance PDF link missing: {link}')
        for slug in unpublished_mentions(pdf_text + ''.join(body_pages), ps):
            errors.append(f'Unpublished project content in student-projects.pdf: {slug}')
    cache = {path.resolve(): BeautifulSoup(path.read_text(encoding='utf-8'), 'html.parser') for path in pages}
    for path, soup in cache.items():
        if not soup.find('h1'):
            errors.append(f'Page lacks H1: {path}')
        footer = soup.select_one('.site-footer')
        stamp = soup.select_one('.site-footer time')
        if not footer or s['unit_name'] not in footer.get_text(' ', strip=True):
            errors.append(f'Footer must use the full unit name: {path}')
        if not stamp or stamp.get('datetime') != s['last_updated']:
            errors.append(f'Missing or incorrect update date: {path}')
        if re.search(r'\bTSCN\b', soup.get_text(' ', strip=True)):
            errors.append(f'Use the full unit name instead of its abbreviation: {path}')
        for tag in soup.select('[href], [src]'):
            value = tag.get('href') or tag.get('src')
            if not value or value.startswith(('data:', 'mailto:', 'tel:')): continue
            url = urlsplit(value)
            if url.scheme or url.netloc: continue
            target = (OUT / unquote(url.path).lstrip('/') if url.path.startswith('/') else path.parent / unquote(url.path)) if url.path else path
            target = target.resolve()
            if tag.name == 'a' and (url.path.startswith('/') or target.is_dir()):
                errors.append(f'Link must target a relative file, not a directory: {path.relative_to(OUT)} -> {value}')
            if target.is_dir(): target = target / 'index.html'
            if not target.is_relative_to(OUT.resolve()) or not target.is_file():
                errors.append(f'Broken internal reference: {path.relative_to(OUT)} -> {value}')
            elif url.fragment and target.suffix == '.html':
                doc = cache.get(target)
                if doc and not doc.find(id=unquote(url.fragment)) and not doc.find(attrs={'name': unquote(url.fragment)}):
                    errors.append(f'Broken anchor: {path.relative_to(OUT)} -> {value}')
    # Public output is an allowlist, not a copy of the repository.
    root_files = {name + '.html' for name in PUBLIC_PAGES} | {'student-projects.pdf','CNAME','robots.txt','sitemap.xml','search.json','.nojekyll'}
    assets = {'assets/tscn-logo.png','assets/favicon.png','assets/social-preview.png','assets/cactus-logo.svg','assets/tum-logo.svg','assets/programme-mpk-postech.png','assets/site.css',
              'assets/jobs/20261207-tSCN-PhD-Human-Visual-and-Circadian-Neuroscience.pdf'}
    for path in OUT.rglob('*'):
        if path.is_symlink(): errors.append(f'Symlink in public output: {path}')
        if not path.is_file(): continue
        rel = path.relative_to(OUT).as_posix()
        allowed = rel in root_files | assets or (rel.startswith('site_libs/') and path.suffix in {'.js','.css','.woff','.woff2','.ttf','.map'})
        if PRIVATE.search(rel) or not allowed:
            errors.append(f'Unexpected public file: {rel}')
        if path.suffix in {'.html', '.json', '.xml'}:
            raw = path.read_text(encoding='utf-8')
            if path.suffix == '.json':
                # Decode escaped Unicode in generated search indexes too.
                scanned = json.dumps(json.loads(raw), ensure_ascii=False)
            elif path.suffix == '.xml':
                scanned = raw + ' ' + ' '.join(ElementTree.fromstring(raw).itertext())
            else:
                scanned = raw + ' ' + BeautifulSoup(raw, 'html.parser').get_text(' ', strip=True)
            for slug in unpublished_mentions(scanned, ps):
                errors.append(f'Unpublished project content in {rel}: {slug}')
    if not (OUT / 'CNAME').is_file() or (OUT / 'CNAME').read_text().strip() != 'join.tscnlab.org':
        errors.append('Missing or incorrect custom domain')
    for path, soup in cache.items():
        if soup.select('.project-card, #project-search, #location-filter, .programme-list'):
            errors.append(f'Retired project discovery UI in {path.name}')
    if errors: raise ValueError('\n'.join(errors))
    print(f'PASS: {len(pages)} guidance HTML pages, complete A4 guidance PDF and links, no archived student adverts, public-file allowlist.')



def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['prepare','pdfs','validate','finish','check-output','build'])
    args = parser.parse_args()
    if args.command == 'prepare': prepare()
    elif args.command == 'pdfs': pdfs()
    elif args.command == 'validate':
        ps = projects(); ensure_logo(); check_tracked_private(); print(f'PASS: {len(ps)} unpublished project metadata records and canonical logo.')
    elif args.command == 'check-output': validate_output()
    elif args.command == 'finish':
        portable_links(); pdfs(); (OUT / '.nojekyll').touch(); validate_output()
    elif args.command == 'build':
        # Clean output avoids retaining deleted opportunities or stale private assets.
        import shutil
        if OUT.exists(): shutil.rmtree(OUT)
        # Quarto caches indexes: clear them so withdrawn pages cannot survive in a sitemap/search index.
        cache = ROOT / '.quarto'
        if cache.exists(): shutil.rmtree(cache)
        prepare()  # Quarto discovers include files before running its pre-render hook.
        subprocess.run(['quarto','render'], cwd=ROOT, check=True)


if __name__ == '__main__':
    try: main()
    except (ValueError, RuntimeError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr); sys.exit(1)
