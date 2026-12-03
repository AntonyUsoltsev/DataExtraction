"""Метаданные эксперимента, сохранение и вывод одного отчёта."""
import hashlib
import json
from importlib.metadata import version
from pathlib import Path


class BenchmarkReport:
    def __init__(self, dataset, config):
        self.dataset = dataset
        self.config = config
        self.root = Path(__file__).resolve().parents[1]

    def check_output(self, path):
        inputs = [self.dataset.path, self.dataset.cache_path, self.config.ontology,
                  self.config.path, self.config.model]
        path = Path(path)
        if any(path.resolve() == p.resolve() or (path.exists() and p.exists() and path.samefile(p)) for p in inputs):
            raise ValueError('Нельзя записывать отчёт поверх входных файлов')

    @staticmethod
    def _hash(path):
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()

    def save(self, path, split, pages, results):
        self.check_output(path)
        report = {'split': split, 'ontology_sha256': self._hash(self.config.ontology),
                  'lr_sha256': self._hash(self.config.model), 'gold_sha256': self._hash(self.dataset.path),
                  'snapshot_sha256': {p['url']: p['sha256'] for p in pages},
                  'extraction_policy': self.dataset.data.get('extraction_policy', {}),
                  'profiles': self.config.profiles,
                  'source_sha256': {str(p.relative_to(self.root)): self._hash(p)
                                    for p in sorted(self.root.rglob('*.py')) if '__pycache__' not in p.parts},
                  'settings': {k: v for k, v in self.config.extraction.items() if k in {
                      'model', 'base_url', 'max_tokens', 'max_chars', 'max_blocks', 'max_block_chars'}},
                  'versions': {p: version(p) for p in ['scikit-learn', 'openai', 'rdflib']}, 'results': results}
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

    @staticmethod
    def show(path, results):
        for engine, result in results.items():
            if result['extraction']['provisional']:
                print('ЧЕРНОВОЙ ЭТАЛОН: метрики предварительные, ручная проверка не завершена.')
            if not result['extraction']['complete']:
                print('НЕПОЛНЫЙ ПРОГОН: есть ошибки выполнения; сравнение качества моделей недостоверно.')
            print(engine, json.dumps({k: result[k] for k in ['extraction', 'rdf']}, ensure_ascii=False, indent=2))
        print(f'Подробности и цитаты: {path}')
