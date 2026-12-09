import hashlib
import json
from copy import deepcopy

from .report import BenchmarkReport


class TestProtocol:
    """Фиксирует метод до итогового test и отклоняет запуск после изменения метода."""

    def __init__(self, dataset, config):
        self.dataset = dataset
        self.config = config

    def fingerprint(self):
        report = BenchmarkReport(self.dataset, self.config)
        sources = {path: digest for path, digest in report._source_hashes().items()
                   if '/tests/' not in path and not path.startswith('evaluation/templates/')}
        return {'source_sha256': sources,
                'ontology_sha256': report._hash(self.config.ontology),
                'lr_sha256': report._hash(self.config.model),
                'extraction': deepcopy(self.config.extraction), 'profiles': deepcopy(self.config.profiles),
                'extraction_policy': deepcopy(self.dataset.data.get('extraction_policy', {}))}

    @staticmethod
    def digest(value):
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True).encode('utf-8')
        return hashlib.sha256(raw).hexdigest()

    def freeze(self, date):
        selection = [{'url': p['url'], 'group': p['group']} for p in self.dataset.data['pages'] if p['split'] == 'test']
        method = self.fingerprint()
        return {'date': date, 'status': 'awaiting_human_annotations',
                'method': method, 'method_sha256': self.digest(method),
                'selection': selection, 'selection_sha256': self.digest(selection),
                'snapshot_sha256': {p['url']: p['sha256'] for p in self.dataset.data['pages']
                                    if p['split'] == 'test' and p.get('sha256')},
                'selection_basis': 'Three resources per platform/type category; URLs selected before extraction results. No LLM results were used to select or reject pages.',
                'exposure': 'Candidate URLs were checked for availability, so discovery text was visible to the developer. This is a new-resource holdout, not a fully unseen dataset or an external expert study.'}

    def verify(self, pages):
        if not any(page['split'] == 'test' for page in pages):
            return
        if any(not page['reviewed'] for page in pages):
            raise ValueError('Перед запуском test нужна подтверждённая ручная разметка; --allow-draft предназначен для dev')
        saved = self.dataset.data.get('test_protocol')
        if not saved:
            raise ValueError('Для итогового test сначала зафиксируйте протокол и версию метода')
        if (saved.get('method_sha256') != self.digest(saved.get('method'))
                or saved.get('method_sha256') != self.digest(self.fingerprint())):
            raise ValueError('Метод изменился после фиксации test: сначала разберите изменения и зафиксируйте новый протокол')
        selection = [{'url': p['url'], 'group': p['group']} for p in self.dataset.data['pages'] if p['split'] == 'test']
        if (saved.get('selection_sha256') != self.digest(saved.get('selection'))
                or saved.get('selection_sha256') != self.digest(selection)):
            raise ValueError('Состав test изменился после фиксации протокола')
        if saved.get('snapshot_sha256') != {p['url']: p.get('sha256') for p in self.dataset.data['pages'] if p['split'] == 'test'}:
            raise ValueError('Снимки test не зафиксированы полностью или отличаются от протокола')
