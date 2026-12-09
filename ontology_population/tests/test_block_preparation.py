"""Смысловые блоки, их происхождение, лимиты и диагностика без LLM."""
import unittest
from pathlib import Path
from types import SimpleNamespace

from bs4 import BeautifulSoup

from ontology_population.analysis.html_block_extractor import HtmlBlockExtractor
from ontology_population.analysis.content_preprocessor import ContentPreprocessor
from ontology_population.domain.models import AnalyzedPage, ContentBlock
from evaluation.block_analysis import BlockCoverageAnalyzer
from ontology_population.configuration import AppConfig


class BlockPreparationTests(unittest.TestCase):
    def test_hidden_and_interactive_content_is_excluded_without_changing_dom(self):
        html = '''<html><body><main><nav><p>Navigation</p></nav>
            <p hidden>Hidden secret</p><div style="display: none"><p>Invisible</p></div>
            <div role="dialog"><p>Cookie preferences</p></div><p>Useful <span aria-hidden="true">icon</span>text.</p>
            <div><span class="google-symbols">calendar_view_week</span></div></main></body></html>'''
        soup = BeautifulSoup(html, 'lxml')
        original = str(soup)
        blocks = HtmlBlockExtractor().extract(soup.main)
        self.assertEqual([b.text for b in blocks], ['Useful text.'])
        self.assertEqual(str(soup), original)
        self.assertIs(soup.select_one(blocks[0].selector), soup.find_all('p')[-1])

    def test_nested_inline_text_and_definition_pairs_are_not_duplicated(self):
        soup = BeautifulSoup('<main><h2>Metadata</h2><div><span>License</span> <b>MIT</b></div>'
                             '<dl><dt>Parameters</dt><dd>731</dd></dl></main>', 'lxml')
        blocks = HtmlBlockExtractor().extract(soup.main)
        self.assertEqual([b.text for b in blocks], ['License MIT', 'Parameters: 731'])
        self.assertTrue(all(b.section == 'Metadata' for b in blocks))

    def test_chunking_prefers_sentences_and_keeps_all_text(self):
        text = 'First sentence about parameters. Second sentence with useful details. A final statement.'
        soup = BeautifulSoup(f'<main><p>{text}</p></main>', 'lxml')
        blocks = HtmlBlockExtractor(60).extract(soup.main)
        self.assertEqual(blocks[0].text, 'First sentence about parameters.')
        self.assertTrue(all(len(b.text) <= 60 for b in blocks))
        self.assertEqual(' '.join(b.text for b in blocks), text)
        with self.assertRaises(ValueError):
            HtmlBlockExtractor(0)

    def test_content_header_and_compact_numeric_metadata_survive(self):
        soup = BeautifulSoup('<body><header role="banner"><p>Site menu</p></header>'
                             '<main><header><h1>Resource</h1><div><span>Language:</span>'
                             '<a><div><span>English</span></div></a></div></header>'
                             '<a><div>Number of rows:</div><div>731</div></a></main></body>', 'lxml')
        blocks = HtmlBlockExtractor().extract(soup.body)
        self.assertEqual([b.text for b in blocks], ['Language: English', 'Number of rows: 731'])
        self.assertTrue(all(soup.select_one(b.selector) is not None for b in blocks))

    def test_table_rows_keep_column_names_without_changing_quote(self):
        soup = BeautifulSoup('<main><h2>Architecture</h2><table>'
                             '<thead><tr><th>Variant</th><th>Parameters</th></tr></thead>'
                             '<tbody><tr><td>target</td><td>731</td></tr></tbody></table>'
                             '<tr><td>orphan</td><td>17</td></tr></main>', 'lxml')
        blocks = HtmlBlockExtractor(20).extract(soup.main)
        row = next(b for b in blocks if b.text == 'target 731')
        self.assertIn('Parameters', row.section)
        self.assertIn('Architecture', row.section)
        self.assertEqual(soup.select_one(row.selector).get_text(' ', strip=True), row.text)

    def test_compact_table_stays_complete_with_all_variant_rows(self):
        soup = BeautifulSoup('<main><h2>Architecture</h2><table>'
                             '<tr><th>Variant</th><th>Parameters</th></tr>'
                             '<tr><td>first</td><td>731</td></tr>'
                             '<tr><td>second</td><td>946</td></tr></table></main>', 'lxml')
        blocks = HtmlBlockExtractor().extract(soup.main)
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].text, 'Variant Parameters first 731 second 946')
        self.assertTrue(blocks[0].is_metadata)
        self.assertEqual(soup.select_one(blocks[0].selector).name, 'table')

    def test_title_and_sections_are_included_in_budget(self):
        title = ContentBlock('Title', 'Synthetic resource', False)
        page = AnalyzedPage('https://example.org/a', 'model', title.text, [], title,
                            '<main><h2>Parameters</h2><p>Total count is 731 parameters.</p></main>')
        blocks, _ = ContentPreprocessor(max_chars=45).prepare(page, [])
        self.assertEqual(blocks, [title])
        with self.assertRaises(ValueError):
            ContentPreprocessor(max_chars=10).prepare(page, [])

    def test_colon_in_prose_is_not_structured_metadata(self):
        soup = BeautifulSoup('<main><p>Example: an ordinary paragraph.</p>'
                             '<div><span>Label</span><strong>Value</strong></div></main>', 'lxml')
        blocks = HtmlBlockExtractor().extract(soup.main)
        self.assertFalse(blocks[0].is_metadata)
        self.assertTrue(blocks[1].is_metadata)

    def test_diagnostics_do_not_use_annotations_to_select_blocks(self):
        page = AnalyzedPage('https://example.org/a', 'model', 'Demo', [],
                            html='<main><p>Total count is 731 parameters.</p></main>')
        entry = {'url': page.url, 'reviewed': False, 'fields': {
            'parameters': {'values': [731], 'evidence': [{'value': 731, 'quote': '731 parameters'}]}}}
        dataset = SimpleNamespace(html=lambda e: page.html, extraction_schema=lambda repo, kind: [])
        config = AppConfig.load(Path(__file__).resolve().parents[1] / 'config.json')
        analyzer = BlockCoverageAnalyzer(dataset, SimpleNamespace(analyze_html=lambda url, html: page), config)
        before = analyzer.run([entry])['pages'][0]
        entry['fields']['parameters'] = {'values': [999], 'evidence': [{'value': 999, 'quote': 'SECRET ANSWER'}]}
        after = analyzer.run([entry])['pages'][0]
        for key in ['candidates', 'blocks_lr', 'blocks_no_lr', 'budget_lr', 'budget_no_lr', 'shared_blocks']:
            self.assertEqual(before[key], after[key])
        self.assertEqual(before['coverage']['selected_lr']['matched'], 1)
        self.assertEqual(after['coverage']['selected_lr']['matched'], 0)
