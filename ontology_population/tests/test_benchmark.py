"""Проверка расчёта метрик на маленьких примерах с известным ответом."""
import base64
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ontology_population.evaluation.metrics import Counts, BenchmarkScorer
from ontology_population.evaluation.dataset import BenchmarkDataset


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.scorer = BenchmarkScorer(SimpleNamespace(tasks={}))

    def test_wrong_value_counts_as_fp_and_fn(self):
        counts = Counts()
        counts.add({1, 2}, {1, 3})
        self.assertEqual(counts.metrics(), {'tp': 1, 'fp': 1, 'fn': 1, 'precision': .5, 'recall': .5, 'f1': .5})

    def test_empty_denominators_are_not_perfect_quality(self):
        metrics = Counts().metrics()
        self.assertIsNone(metrics['precision'])
        self.assertIsNone(metrics['recall'])
        self.assertIsNone(metrics['f1'])

    def test_predictions_from_different_pages_cannot_match(self):
        pages = [{'url': 'a', 'reviewed': True, 'fields': {'parameters': {'values': [10]}}},
                 {'url': 'b', 'reviewed': True, 'fields': {'parameters': {'values': []}}}]
        runs = {'a': {'values': {}}, 'b': {'values': {'parameters': 10}}}
        m = self.scorer.score(pages, runs)['micro']
        self.assertEqual((m['tp'], m['fp'], m['fn']), (0, 1, 1))

    def test_unannotated_is_not_the_same_as_empty(self):
        pages = [{'url': 'a', 'reviewed': True, 'fields': {'tasks': {'values': []}}}]
        runs = {'a': {'values': {'tasks': ['benchmark'], 'languages': ['en']}}}
        result = self.scorer.score(pages, runs)
        self.assertEqual(result['micro']['fp'], 1)
        self.assertNotIn('languages', result['by_field'])
        self.assertEqual(result['annotation_coverage']['tasks'],
                         {'annotated_pages': 1, 'positive_pages': 0, 'negative_pages': 1, 'gold_facts': 0})

    def test_sizes_ignore_grouping_but_preserve_scope_bounds_and_units(self):
        key = lambda v: self.scorer.key('dataset_size', v)
        self.assertEqual(key('4,464 records'), key('4464 record'))
        self.assertEqual(key('4 464 records'), key('4464 records'))
        self.assertEqual(key('SQuAD 1.1: 100,000+ question-answer pairs'),
                         key('squad 1.1 : 100000+ question answer pairs'))
        for other in ['100000 records', '100000+ records', 'SQuAD 2.0: 100000+ question-answer pairs',
                      '100000+ question-answer pairs', 'SQuAD 1.1: 100000 question-answer pairs']:
            self.assertNotEqual(key('SQuAD 1.1: 100,000+ question-answer pairs'), key(other))
        self.assertNotEqual(key('100 records'), key('100 examples'))
        self.assertNotEqual(key('1,50 records'), key('150 records'))

    def test_numeric_type_errors_are_not_hidden(self):
        self.assertNotEqual(self.scorer.key('parameters', 1), self.scorer.key('parameters', True))
        self.assertNotEqual(self.scorer.key('parameters', 124000000), self.scorer.key('parameters', '124000000'))

    def test_normalized_duplicates_and_rdf_values(self):
        pages = [{'url': 'a', 'reviewed': False, 'fields': {'licenses': {'values': ['cc-by-sa-4.0']},
                                                         'languages': {'values': ['en']}}}]
        from ontology_population.rdf.repository import LANGUAGES
        runs = {'a': {'values': {'licenses': ['CC BY-SA 4.0', 'cc-by-sa-4.0'], 'languages': ['en']},
                      'rdf_values': {'licenses': ['cc-by-sa-4.0'], 'languages': [str(LANGUAGES['en'])]}}}
        for key in ['values', 'rdf_values']:
            r = self.scorer.score(pages, runs, key)
            self.assertEqual(r['micro']['tp'], 2)
            self.assertEqual(r['micro']['fp'], 0)
            self.assertTrue(r['provisional'])

    def test_failed_page_is_not_silently_removed(self):
        p = [{'url': 'a', 'reviewed': True, 'fields': {'parameters': {'values': [10]}}}]
        result = self.scorer.score(p, {'a': {'error': '503', 'values': {}}})
        self.assertFalse(result['complete'])
        self.assertEqual(result['micro']['fn'], 1)
        self.assertIsNone(result['micro']['f1'])

    def test_snapshot_and_review_guards(self):
        raw = b'<html><body>MIT license</body></html>'
        digest = hashlib.sha256(raw).hexdigest()
        page = {'url': 'a', 'group': 'a', 'split': 'dev', 'reviewed': False, 'sha256': digest,
                'fields': {'licenses': {'values': ['mit'], 'evidence': [{'value': 'mit', 'quote': 'MIT license'}]}}}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'gold.json'
            path.write_text(json.dumps({'pages': [page]}), encoding='utf-8')
            path.with_name('snapshots.json').write_text(json.dumps({'a': {'sha256': digest,
                'html_base64': base64.b64encode(raw).decode()}}), encoding='utf-8')
            dataset = BenchmarkDataset(path)
            with self.assertRaises(ValueError):
                dataset.select('dev')
            self.assertEqual(dataset.html(page), raw)
            page['fields']['licenses']['values'] = [False]
            with self.assertRaises(ValueError):
                dataset.html(page)
            page['fields']['licenses']['values'] = ['mit']
            page['sha256'] = 'wrong'
            with self.assertRaises(ValueError):
                dataset.html(page)

    def test_schema_receives_policy_but_not_gold_answers(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'gold.json'
            path.write_text(json.dumps({'pages': [{'url': 'a', 'split': 'dev', 'group': 'a', 'reviewed': False,
                'fields': {'dataset_size': {'values': ['secret-answer']}}}],
                'extraction_policy': {'dataset_size': 'Use record counts only.'}}), encoding='utf-8')
            dataset = BenchmarkDataset(path)
            repo = SimpleNamespace(extraction_schema=lambda kind: [{'field': 'dataset_size', 'instruction': 'Extract size.'}])
            schema = dataset.extraction_schema(repo, 'dataset')
            self.assertIn('Use record counts only.', schema[0]['instruction'])
            self.assertNotIn('secret-answer', json.dumps(schema))
