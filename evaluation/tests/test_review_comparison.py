import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from evaluation.dataset import BenchmarkDataset
from evaluation.review_comparison import ReviewComparison
from ontology_population.rdf.repository import OntologyRepository


class ReviewComparisonTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        root = Path(self.folder.name)
        self.repository = OntologyRepository(Path(__file__).resolve().parents[2] / 'ontology/ml_2025-actual.ttl')
        self.url = 'https://huggingface.co/datasets/example/synthetic'
        raw = b'<main><p>Number of rows: 916</p><p>CC BY 4.0</p><p>Classification</p></main>'
        digest = hashlib.sha256(raw).hexdigest()
        page = {'url': self.url, 'group': 'synthetic', 'split': 'dev', 'reviewed': False, 'sha256': digest,
                'fields': {'dataset_size': {'values': ['916 rows'], 'evidence': [
                    {'value': '916 rows', 'quote': 'Number of rows: 916'}]},
                    'licenses': {'values': ['cc-by-4.0'], 'evidence': [{'value': 'cc-by-4.0', 'quote': 'CC BY 4.0'}]},
                    'tasks': {'values': ['classification'], 'evidence': [{'value': 'classification', 'quote': 'Classification'}]},
                    'languages': {'values': [], 'evidence': []}}}
        path = root / 'versions/gold.json'
        path.parent.mkdir()
        path.write_text(json.dumps({'pages': [page]}), encoding='utf-8')
        snapshots = root / 'snapshots.json'
        snapshots.write_text(json.dumps({self.url: {'sha256': digest,
            'html_base64': base64.b64encode(raw).decode()}}), encoding='utf-8')
        self.dataset = BenchmarkDataset(path, snapshots)
        self.review_path = root / 'human.json'
        present = lambda value, quote: {'status': 'present', 'entries': [{'value': value, 'quote': quote}], 'note': ''}
        self.review = {'format': 'ontology-blind-review-v1', 'reviewer': 'Synthetic reviewer',
            'gold_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'ontology_sha256': hashlib.sha256(self.repository.path.read_bytes()).hexdigest(),
            'pages': [{'url': self.url, 'sha256': digest, 'split': 'dev', 'fields': {
                'dataset_size': present('916', 'Number of rows:\n916'),
                'licenses': present('Attribution 4.0 International (CC BY 4.0)', 'CC BY 4.0'),
                'tasks': present('classification', 'Classification'),
                'languages': {'status': 'absent', 'entries': [], 'note': 'Not declared'}}}]}

    def compare(self):
        self.review_path.write_text(json.dumps(self.review), encoding='utf-8')
        return ReviewComparison(self.dataset, self.repository).compare(self.review_path, self.dataset.select('dev', True))

    def test_formats_and_duplicate_evidence_do_not_create_disagreements_or_modify_inputs(self):
        field = self.review['pages'][0]['fields']['tasks']
        field['entries'].append(dict(field['entries'][0]))
        before = self.dataset.path.read_bytes(), self.dataset.cache_path.read_bytes()
        report = self.compare()
        self.assertEqual(report['summary']['by_status'], {'agreed': 4})
        self.assertEqual((self.dataset.path.read_bytes(), self.dataset.cache_path.read_bytes()), before)
        self.assertNotIn('reviewed', self.review['pages'][0])

    def test_uncertainty_and_incomplete_work_do_not_become_negative_annotations(self):
        fields = self.review['pages'][0]['fields']
        fields['languages']['status'] = 'uncertain'
        fields['tasks']['status'] = 'pending'
        result = {field['field']: field for field in self.compare()['fields']}
        self.assertEqual(result['languages']['comparison'], 'uncertain')
        self.assertEqual(result['tasks']['comparison'], 'pending')
        self.assertNotEqual(result['languages']['comparison'], 'agreed')

    def test_changed_provenance_is_rejected_and_missing_quote_is_visible(self):
        for field in ['gold_sha256', 'ontology_sha256']:
            old = self.review[field]
            self.review[field] = 'different'
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.compare()
            self.review[field] = old
        self.review['pages'][0]['fields']['dataset_size']['entries'][0]['quote'] = 'Unseen source'
        report = self.compare()
        self.assertEqual(report['fields'][0]['comparison'], 'needs_check')

    def test_multiple_scalar_claims_remain_conflicting(self):
        comparison = ReviewComparison(self.dataset, self.repository)
        annotation = {'status': 'present', 'entries': [{'value': '731', 'quote': '731 parameters'},
            {'value': '900', 'quote': '900 parameters'}], 'note': ''}
        result = comparison._field('parameters', annotation, {'values': [731]}, '731 parameters and 900 parameters')
        self.assertEqual(result['comparison'], 'scalar_conflict')
        self.assertEqual(result['normalized_values'], [731, 900])
