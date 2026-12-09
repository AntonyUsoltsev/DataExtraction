"""Регрессии по ошибкам реального прогона; без сети и расходов API."""
import tempfile
import unittest
from pathlib import Path

from ontology_population.domain.models import AnalyzedPage, ContentBlock
from ontology_population.extraction.fact_validator import FactValidator
from ontology_population.extraction.llm_fact_extractor import LlmFactExtractor
from ontology_population.rdf.repository import OntologyRepository, BASE, ML
from rdflib import Graph, Literal
from rdflib.namespace import XSD


class FactValidationTests(unittest.TestCase):
    source = Path(__file__).resolve().parents[2] / 'ontology' / 'ml_2025-actual.ttl'

    def setUp(self):
        self.repo = OntologyRepository(self.source)
        self.validator = FactValidator()
        self.page = AnalyzedPage('https://example.org/dataset', 'dataset', 'Demo', [],
                                 ContentBlock('Title', 'Demo', False))

    def extract(self, field, value, quote, scope=None):
        item = {'field': field, 'value': value, 'quote': quote, 'block_id': 'b0'}
        if scope is not None:
            item['scope'] = scope
        return self.validator.parse_result(self.page, self.repo.extraction_schema(self.page.kind),
                                          [ContentBlock('Description', quote, True)], {'facts': [item]})

    def test_license_variants_and_false_match(self):
        for value, quote, expected in [
            ('CC BY-SA 4.0', 'CC BY-SA 4.0 license', 'cc-by-sa-4.0'),
            ('cc-by-sa-4.0', 'CC BY-SA 4.0 license', 'cc-by-sa-4.0'),
            ('CC0: Public Domain', 'CC0: Public Domain', 'cc0-1.0'),
            ('MIT', 'MIT license', 'mit')]:
            with self.subTest(value=value):
                f = self.extract('licenses', value, quote)
                self.assertEqual(f.licenses, [expected])
                self.assertEqual(f.evidence['licenses'][0].value, expected)
                self.assertEqual(f.evidence['licenses'][0].quote, quote)
        self.assertEqual(self.extract('licenses', 'MIT', 'MIT-0').licenses, [])

    def test_task_uses_ontology_not_text_classification_for_iris(self):
        f = self.extract('tasks', 'Classification', 'Classify iris plants into three species.')
        self.assertEqual(f.tasks, ['classification'])
        self.repo.add_resource(f)
        self.assertTrue(list(self.repo.graph.triples((None, ML['созданДля_НаборДанных_Задача'], BASE['Классификация']))))
        wrong = self.extract('tasks', 'text classification', 'Classify iris plants into three species.')
        self.assertEqual(wrong.tasks, [])

    def test_benchmarks_and_unrelated_quotes_are_not_tasks(self):
        cases = [(value, 'Evaluated on AIME25 with reasoning effort 50.') for value in
                 ['AIME25', 'GPQA-Diamond', 'LiveCodeBench v6', 'machine learning', 'reasoning', 'text generation']]
        cases.append(('question answering', 'Question answering.'))
        for value, quote in cases:
            with self.subTest(value=value):
                f = self.extract('tasks', value, quote)
                self.assertEqual(f.tasks, [])
                self.assertTrue(f.warnings)

    def test_size_keeps_units_and_separates_features(self):
        quote = 'This dataset contains 4,464 records (responses) and 13 features.'
        f = self.extract('dataset_size', '4,464 records (responses) and 13 features', quote)
        self.assertEqual(f.dataset_size, '4,464 records')
        self.assertIsNone(self.extract('dataset_size', '13 features', quote).dataset_size)
        self.assertEqual(self.extract('dataset_size', '1.5 GB', 'The dataset contains 1.5 GB.').dataset_size, '1.5 GB')

    def test_size_keeps_version_and_split(self):
        quote = 'SQuAD 1.1 contains 100,000+ question-answer pairs on 500+ articles.'
        self.assertIsNone(self.extract('dataset_size', '100,000+', quote).dataset_size)
        f = self.extract('dataset_size', '100,000+', quote, 'SQuAD 1.1')
        self.assertEqual(f.dataset_size, 'SQuAD 1.1: 100,000+ question-answer pairs')
        self.assertIsNone(self.extract('dataset_size', '100,000+', quote, 'SQuAD 2.0').dataset_size)
        f = self.extract('dataset_size', '10 records', 'The train split contains 10 records.', 'train')
        self.assertEqual(f.dataset_size, 'train: 10 records')

    def test_size_normalizes_label_order_grouping_and_image_dimensions(self):
        for value, quote, expected in [
            ('916 rows', 'Number of rows: 916', '916 rows'),
            ('9,160 rows', 'Rows: 9160', '9160 rows'),
            ('916', 'Rows: 916', '916 rows'),
            ('916 images', 'There are 916 28x28 grayscale images and 13 columns.', '916 images'),
            ('916000 records', 'The dataset has 916K records.', '916000 records'),
            ('916 records', 'There are about 916 records.', 'about 916 records')]:
            with self.subTest(value=value, quote=quote):
                facts = self.extract('dataset_size', value, quote)
                self.assertEqual(facts.dataset_size, expected)
                self.assertEqual(facts.evidence['dataset_size'][0].quote, quote)

    def test_size_rejects_wrong_number_unit_bounds_and_ambiguous_values(self):
        for value, quote in [
            ('916 rows', 'Number of rows: 9160'),
            ('916 records', 'There are 916 images.'),
            ('916+ rows', 'There are 916 rows.'),
            ('916 records and 731 records', 'There are 916 records and 731 records.'),
            ('150 records', 'There are 1,50 records.'),
            ('916 rows', 'There are -916 rows.'),
            ('13 features', 'There are 916 records and 13 features.')]:
            with self.subTest(value=value, quote=quote):
                self.assertIsNone(self.extract('dataset_size', value, quote).dataset_size)

    def test_decisions_preserve_accepted_rejected_and_conflicting_candidates(self):
        schema = self.repo.extraction_schema('dataset')
        blocks = [ContentBlock('', 'Rows: 916. Rows: 731. MIT', True)]
        items = [{'field': 'licenses', 'value': 'MIT', 'quote': 'MIT', 'block_id': 'b0'},
                 {'field': 'languages', 'value': 'en', 'quote': 'English', 'block_id': 'b0'},
                 {'field': 'dataset_size', 'value': '916 rows', 'quote': 'Rows: 916', 'block_id': 'b0'},
                 {'field': 'dataset_size', 'value': '731 rows', 'quote': 'Rows: 731', 'block_id': 'b0'}]
        facts = self.validator.parse_result(self.page, schema, blocks, {'facts': items})
        self.assertEqual([d.candidate for d in facts.decisions], items)
        self.assertEqual([d.status for d in facts.decisions], ['accepted', 'rejected', 'rejected', 'rejected'])
        self.assertEqual(facts.decisions[0].normalized_value, 'mit')
        self.assertIn('цитата', facts.decisions[1].reason)
        self.assertTrue(all('конфликт' in d.reason for d in facts.decisions[2:]))
        self.assertNotIn('decisions', facts.values())
        self.assertIsNone(facts.dataset_size)

    def test_false_citation_and_unknown_property(self):
        schema = self.repo.extraction_schema('dataset')
        for item in [{'field': 'licenses', 'value': 'mit', 'quote': 'MIT', 'block_id': 'b0'},
                     {'field': 'invented', 'value': 'MIT', 'quote': 'CC0', 'block_id': 'b0'}]:
            f = self.validator.parse_result(self.page, schema, [ContentBlock('', 'CC0', False)], {'facts': [item]})
            self.assertEqual(f.licenses, [])
            self.assertTrue(f.warnings)

    def test_pipeline_passes_ontology_choices_to_client(self):
        class FakeClient:
            def extract(inner, payload):
                tasks = next(f for f in payload['schema'] if f['field'] == 'tasks')
                self.assertIn('classification', tasks['allowed_values'])
                block = next(b for b in payload['blocks'] if 'Classify' in b['text'])
                return {'facts': [{'field': 'tasks', 'value': 'classification',
                                   'block_id': block['id'], 'quote': block['text']}]}

        self.page.html = '<html><body><main><h1>Demo</h1><p>Classify iris plants into three species.</p></main></body></html>'
        extractor = LlmFactExtractor({}, client=FakeClient())
        facts = extractor.extract(self.page, self.repo.extraction_schema('dataset'))
        self.assertEqual(facts.tasks, ['classification'])
        self.assertTrue(facts.evidence['tasks'][0].quote.startswith('Classify'))

    def test_normalization_deduplicates_but_distinct_scopes_conflict(self):
        schema = self.repo.extraction_schema('dataset')
        quote = 'CC BY-SA 4.0'
        items = [{'field': 'licenses', 'value': v, 'block_id': 'b0', 'quote': quote}
                 for v in ['CC BY-SA 4.0', 'cc-by-sa-4.0']]
        facts = self.validator.parse_result(self.page, schema, [ContentBlock('', quote, False)], {'facts': items})
        self.assertEqual(facts.licenses, ['cc-by-sa-4.0'])
        blocks = [ContentBlock('', 'train: 10 records', False), ContentBlock('', 'test: 10 records', False)]
        items = [{'field': 'dataset_size', 'value': '10 records', 'scope': scope,
                  'block_id': f'b{i}', 'quote': blocks[i].text} for i, scope in enumerate(['train', 'test'])]
        facts = self.validator.parse_result(self.page, schema, blocks, {'facts': items})
        self.assertIsNone(facts.dataset_size)
        self.assertTrue(facts.warnings)

    def test_int_range_and_source_protection_roundtrip(self):
        self.page.kind = 'model'
        f = self.extract('parameters', 763200000000, 'This model has 763.2B parameters.')
        self.assertEqual(f.parameters, 763200000000)
        warnings = self.repo.add_resource(f)
        self.assertTrue(any('xsd:int' in w for w in warnings))
        subjects = list(self.repo.graph.subjects(ML['МодельОбучения_URL'], Literal(self.page.url, datatype=XSD.anyURI)))
        self.assertTrue(subjects)
        self.assertFalse(list(self.repo.graph.objects(subjects[0], ML['МодельОбучения_КоличествоПараметров'])))
        with self.assertRaises(ValueError):
            self.repo.save(self.source)
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'result.ttl'
            self.repo.save(out)
            self.assertEqual(len(Graph().parse(data=out.read_bytes(), format='turtle')), len(self.repo))


if __name__ == '__main__':
    unittest.main()
