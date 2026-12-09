import hashlib
import json
import os
from importlib.metadata import version
from pathlib import Path

import joblib


class BenchmarkReport:
    """Сохраняет оценки, трассы и метаданные воспроизведения, защищая входные файлы от перезаписи."""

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

    def _source_hashes(self):
        sources = {}
        for package in ['evaluation', 'ontology_population', 'main_content_detection']:
            for folder, directories, files in os.walk(self.root / package):
                directories[:] = sorted(d for d in directories if d not in {'.venv', '__pycache__', 'node_modules'})
                for name in sorted(files):
                    path = Path(folder) / name
                    if path.suffix == '.py' or path == self.root / 'evaluation/templates/review.html':
                        sources[path.relative_to(self.root).as_posix()] = self._hash(path)
        return sources

    def save(self, path, split, pages, results, replay_of=None):
        self.check_output(path)
        report = {'split': split, 'ontology_sha256': self._hash(self.config.ontology),
                  'test_protocol': self.dataset.data.get('test_protocol') if split == 'test' else None,
                  'lr_sha256': self._hash(self.config.model), 'gold_sha256': self._hash(self.dataset.path),
                  'snapshot_sha256': {p['url']: p['sha256'] for p in pages},
                  'lr_training': joblib.load(self.config.model).get('training'),
                  'llm_pretraining_overlap': 'unknown',
                  'extraction_policy': self.dataset.data.get('extraction_policy', {}),
                  'profiles': self.config.profiles,
                  'source_sha256': self._source_hashes(),
                  'settings': {k: v for k, v in self.config.extraction.items() if k in {
                      'model', 'base_url', 'max_tokens', 'max_chars', 'max_blocks', 'max_block_chars', 'use_lr'}},
                  'versions': {p: version(p) for p in ['scikit-learn', 'openai', 'rdflib']}, 'results': results}
        if replay_of is not None:
            report['replay_of'] = replay_of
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
