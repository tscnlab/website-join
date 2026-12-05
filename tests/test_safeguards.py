"""Archive integrity, public-output boundaries and readable guidance PDFs."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import build
from pdfs import guidance_blocks, render_guidance_pdf
from pypdf import PdfReader


class MetadataSafety(unittest.TestCase):
    def setUp(self): self.project = copy.deepcopy(build.projects()[0])

    def test_portfolio_has_one_source_per_directory(self):
        self.assertEqual(len(build.projects()),len(list((build.ROOT/'projects').glob('*/index.qmd'))))

    def test_missing_metadata_rejected(self):
        del self.project['disclosure']
        with self.assertRaisesRegex(ValueError,'missing metadata'): build.validate_record(self.project)

    def test_numbered_or_year_slugs_rejected(self):
        for slug in ['project-01','light-2026','01-light']:
            self.project['slug']=slug
            with self.assertRaisesRegex(ValueError,'no digits'): build.validate_record(self.project)

    def test_invalid_locations_and_formats_rejected(self):
        for key,value in [('location',['Berlin']),('location',['Remote']),('formats',['Paid job'])]:
            record=copy.deepcopy(self.project);record[key]=value
            with self.assertRaisesRegex(ValueError,'unsupported location or format'): build.validate_record(record)

    def test_unknown_disclosure_rejected(self):
        self.project['disclosure']='private'
        with self.assertRaisesRegex(ValueError,'unsupported status or disclosure'): build.validate_record(self.project)

    def test_embedded_executable_or_hidden_html_rejected(self):
        for snippet in ['\n```python\nprint(1)\n```','\n<!-- private protocol -->','\n{{< include private/notes.md >}}']:
            record=copy.deepcopy(self.project);record['body']+=snippet
            with self.assertRaises(ValueError): build.validate_record(record)


class GuidancePDF(unittest.TestCase):
    def test_visible_prose_and_links_exclude_hidden_and_download_content(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'guidance.html'
            source.write_text('<main id="page-content"><h1>Student guidance</h1>'
                              '<p>Read the <strong>requirements</strong> and <a href="apply.html">how to apply</a>.</p>'
                              '<div hidden><p>Hidden instruction</p></div>'
                              '<p aria-hidden="true">Screen reader exclusion</p>'
                              '<p style="display: none">Invisible text</p>'
                              '<div class="guidance-download"><p>Download PDF</p></div>'
                              '<ul><li>Attend in person.</li></ul></main>')
            blocks = guidance_blocks(source, 'https://join.tscnlab.org/student-projects.html')
            self.assertEqual([block['kind'] for block in blocks], ['h1','p','li'])
            self.assertEqual(blocks[1]['text'], 'Read the requirements and how to apply .')
            self.assertEqual(blocks[1]['links'], ['https://join.tscnlab.org/apply.html'])
            self.assertEqual(blocks[2]['text'], 'Attend in person.')

    def test_long_guidance_flows_to_multiple_a4_pages(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'guidance.html'; target = Path(folder) / 'guidance.pdf'
            paragraphs = [f'<p>Guidance item {i}. ' + 'Clear information about supervised study. ' * 14 + '</p>' for i in range(35)]
            source.write_text('<main id="page-content"><h1>Student guidance</h1>' + ''.join(paragraphs) + '</main>')
            render_guidance_pdf(source, build.shared(), build.LOGO, target)
            reader = PdfReader(target)
            self.assertGreater(len(reader.pages), 1)
            text = ''.join(page.extract_text() for page in reader.pages)
            for i in range(35): self.assertIn(f'Guidance item {i}.', text)
            for page in reader.pages:
                self.assertAlmostEqual(float(page.mediabox.width), 595.276, delta=1)
                self.assertAlmostEqual(float(page.mediabox.height), 841.89, delta=1)
                self.assertIn(build.shared()['unit_name'], page.extract_text())


class PublicOutputSafety(unittest.TestCase):
    def test_complete_output(self): build.validate_output()

    def test_private_and_unexpected_files_rejected(self):
        for name in ['private-notes.txt','copied-source.qmd','.env']:
            target=build.OUT/name
            self.assertFalse(target.exists())
            try:
                target.write_text('Synthetic leak fixture; no private data.')
                with self.assertRaisesRegex(ValueError,'Unexpected public file'): build.validate_output()
            finally: target.unlink(missing_ok=True)

    def test_broken_internal_links_rejected(self):
        target=build.OUT/'index.html'; original=target.read_text()
        try:
            target.write_text(original+'<a href="/missing-test-page.html">Test</a>')
            with self.assertRaisesRegex(ValueError,'Broken internal reference'): build.validate_output()
        finally: target.write_text(original)

    def test_directory_links_rejected_for_local_html(self):
        target=build.OUT/'index.html'; original=target.read_text()
        try:
            target.write_text(original+'<a href="./">Projects</a>')
            with self.assertRaisesRegex(ValueError,'relative file, not a directory'): build.validate_output()
        finally: target.write_text(original)

    def test_missing_pdf_rejected(self):
        target=build.OUT/'student-projects.pdf'
        original=target.read_bytes()
        try:
            target.unlink()
            with self.assertRaisesRegex(ValueError,'Missing PDF'): build.validate_output()
        finally: target.write_bytes(original)

    def test_retired_project_files_rejected(self):
        folder = build.OUT / 'projects' / build.projects()[0]['slug']
        self.assertFalse(folder.exists())
        folder.mkdir(parents=True)
        try:
            for name in ['index.html', 'advert.pdf']:
                target = folder / name
                target.write_text('Retired output fixture')
                try:
                    with self.assertRaisesRegex(ValueError, 'Unexpected public file'):
                        build.validate_output()
                finally: target.unlink()
        finally:
            folder.rmdir(); folder.parent.rmdir()

    def test_archived_project_mentions_rejected_in_public_indexes(self):
        project = build.projects()[0]
        fixtures = {'index.html':'<p>' + project['title'] + '</p>',
                    'search.json':json.dumps([{'text':project['title']}]),
                    'sitemap.xml':'<urlset><url><loc>https://join.tscnlab.org/projects/' + project['slug'] + '/</loc></url></urlset>'}
        for name, fixture in fixtures.items():
            target = build.OUT / name
            original = target.read_bytes() if target.exists() else None
            try:
                target.write_text((original.decode() if name == 'index.html' else '') + fixture)
                with self.assertRaisesRegex(ValueError, 'Unpublished project content'):
                    build.validate_output()
            finally:
                if original is None: target.unlink(missing_ok=True)
                else: target.write_bytes(original)


if __name__=='__main__': unittest.main()
