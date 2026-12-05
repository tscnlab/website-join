"""General student guidance PDF derived from the rendered Quarto page."""
from __future__ import annotations

from html import escape
from pathlib import Path
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup, NavigableString, Tag
import reportlab
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate

INK = colors.HexColor('#073b4b')
TEXT = colors.HexColor('#293e45')
MUTED = colors.HexColor('#54686e')
LINE = colors.HexColor('#cedad6')
FONT_DIR = Path(reportlab.__file__).parent / 'fonts'
for name, filename in [('TSCN', 'Vera.ttf'), ('TSCN-Bold', 'VeraBd.ttf'), ('TSCN-Italic', 'VeraIt.ttf'), ('TSCN-BoldItalic', 'VeraBI.ttf')]:
    if name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / filename)))
pdfmetrics.registerFontFamily('TSCN', normal='TSCN', bold='TSCN-Bold', italic='TSCN-Italic', boldItalic='TSCN-BoldItalic')


def style(name='body', **kwargs):
    options = dict(fontName='TSCN', fontSize=10.2, leading=14.5, textColor=TEXT,
                   spaceAfter=8, allowWidows=0, allowOrphans=0)
    options.update(kwargs)
    return ParagraphStyle(name, **options)


def guidance_blocks(source: Path, page_url: str) -> list[dict]:
    """Extract visible semantic prose, preserving inline emphasis and links.

    This is deliberately separate from the website's navigation and footer.
    Hidden instructions, scripts, decorative images and the PDF download control
    are not part of the printable guidance.
    """
    soup = BeautifulSoup(source.read_text(encoding='utf-8'), 'html.parser')
    main = soup.select_one('main#page-content')
    if not main:
        raise ValueError('Student guidance HTML lacks its main content')
    for node in list(main.select('[hidden], [aria-hidden="true"], script, style, noscript, .guidance-download, .visually-hidden, .sr-only, .anchorjs-link')):
        if node.parent is not None:
            node.decompose()
    for node in list(main.select('[style]')):
        if node.parent is not None and re.search(r'(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:[;\s]|$))', node.get('style', ''), re.I):
            node.decompose()

    def inline(node, links):
        if isinstance(node, NavigableString):
            return escape(re.sub(r'\s+', ' ', str(node)))
        if not isinstance(node, Tag) or node.name in {'img', 'svg', 'ul', 'ol'}:
            return ''
        if node.name == 'br':
            return '<br/>'
        content = ''.join(inline(child, links) for child in node.children)
        if node.name in {'strong', 'b'}:
            return '<b>' + content + '</b>'
        if node.name in {'em', 'i'}:
            return '<i>' + content + '</i>'
        if node.name == 'a' and node.get('href') and content.strip():
            target = urljoin(page_url, node['href'])
            links.append(target)
            return f'<a href="{escape(target, quote=True)}" color="#073b4b">{content}</a>'
        return content

    blocks = []
    for node in main.find_all(['h1', 'h2', 'h3', 'h4', 'p', 'li']):
        if node.name == 'p' and node.find_parent('li') is not None:
            continue
        links = []
        markup = ''.join(inline(child, links) for child in node.children).strip()
        text = BeautifulSoup(markup, 'html.parser').get_text(' ', strip=True)
        if not text:
            continue
        depth = len(node.find_parents(['ul', 'ol']))
        bullet = None
        if node.name == 'li':
            if node.parent.name == 'ol':
                bullet = str(int(node.parent.get('start', 1)) + len(node.find_previous_siblings('li'))) + '.'
            else:
                bullet = '•'
        blocks.append(dict(kind=node.name, markup=markup, text=text, links=links,
                           depth=depth, bullet=bullet))
    if not blocks or sum(block['kind'] == 'h1' for block in blocks) != 1:
        raise ValueError('Student guidance must contain exactly one visible H1')
    return blocks


def render_guidance_pdf(source: Path, shared: dict, logo: Path, target: Path) -> None:
    page_url = shared['site_url'].rstrip('/') + '/student-projects.html'
    blocks = guidance_blocks(source, page_url)
    title = next(block['text'] for block in blocks if block['kind'] == 'h1')
    target.parent.mkdir(parents=True, exist_ok=True)
    margin = 17 * mm
    width, height = A4
    doc = SimpleDocTemplate(str(target), pagesize=A4, leftMargin=margin,
                            rightMargin=margin, topMargin=44 * mm,
                            bottomMargin=29 * mm, title=title,
                            author=shared['unit_name'],
                            subject='General student project and research internship guidance')
    flow = []
    for block in blocks:
        kind = block['kind']
        if kind.startswith('h'):
            size = {'h1':21, 'h2':13, 'h3':11, 'h4':10.2}[kind]
            paragraph_style = style(kind, fontName='TSCN-Bold', fontSize=size,
                                    leading=size * 1.24, textColor=INK,
                                    spaceBefore=0 if kind == 'h1' else 12,
                                    spaceAfter=10 if kind == 'h1' else 6,
                                    keepWithNext=True)
        elif kind == 'li':
            paragraph_style = style('list', leftIndent=12 * max(block['depth'], 1),
                                    bulletIndent=12 * max(block['depth'] - 1, 0),
                                    spaceAfter=5)
        else:
            paragraph_style = style()
        flow.append(Paragraph(block['markup'], paragraph_style, bulletText=block['bullet']))

    def page_frame(c, document):
        c.saveState()
        logo_width = 100 * mm
        logo_height = logo_width * 1451 / 7660
        c.drawImage(str(logo), margin, height - 15 * mm - logo_height,
                    width=logo_width, height=logo_height, mask='auto')
        c.setStrokeColor(LINE)
        c.setLineWidth(.6)
        c.line(margin, height - 39 * mm, width - margin, height - 39 * mm)
        c.line(margin, 24 * mm, width - margin, 24 * mm)
        footer = Paragraph(
            escape(shared['unit_name']) + '<br/>'
            + f'<a href="{escape(page_url, quote=True)}">join.tscnlab.org/student-projects.html</a>'
            + f' · Last updated: {escape(shared["en"]["updated_date"])} · Page {document.page}',
            style('footer', fontSize=7.1, leading=9.5, textColor=MUTED, spaceAfter=0))
        footer.wrap(width - 2 * margin, 30 * mm)
        footer.drawOn(c, margin, 12 * mm)
        c.restoreState()

    def reproducible_canvas(*args, **kwargs):
        kwargs['invariant'] = 1
        return canvas.Canvas(*args, **kwargs)

    doc.build(flow, onFirstPage=page_frame, onLaterPages=page_frame,
              canvasmaker=reproducible_canvas)
