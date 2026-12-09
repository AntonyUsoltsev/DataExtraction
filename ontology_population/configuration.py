import json
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MODEL = Path(__file__).resolve().parents[1] / 'main_content_detection/content_model.joblib'


@dataclass
class AppConfig:
    """Настройки запуска: проверяет JSON и разрешает пути относительно файла конфигурации."""

    path: Path
    urls: list[str]
    ontology: Path
    out: Path
    model: Path
    show_sources: bool
    profiles: dict
    extraction: dict

    @classmethod
    def load(cls, path, *, urls=None, ontology=None, out=None, model=None, show_sources=None):
        path = Path(path).resolve()
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(data, dict):
            raise ValueError('Конфиг должен быть JSON-объектом')
        unknown = data.keys() - {'urls', 'ontology', 'out', 'model', 'show_sources', 'profiles', 'extraction'}
        if unknown:
            raise ValueError('Неизвестные параметры конфига: ' + ', '.join(sorted(unknown)))
        urls = urls if urls is not None else data.get('urls')
        if not isinstance(urls, list) or not urls or any(not isinstance(u, str) or not u.strip() for u in urls):
            raise ValueError('urls должен быть непустым списком ссылок')
        show_sources = show_sources if show_sources is not None else data.get('show_sources', False)
        if not isinstance(show_sources, bool):
            raise ValueError('show_sources должен быть true или false')
        profiles = data.get('profiles', {})
        extraction = data.get('extraction', {'engine': 'rules'})
        cls._validate_profiles(profiles)
        cls._validate_extraction(extraction)

        def resolve(name, override, default=None):
            if override is not None:
                return Path(override)
            value = data.get(name)
            if value is None and default is not None:
                return default
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f'Укажите путь {name} в конфиге или аргументах')
            return (path.parent / value).resolve()

        return cls(path, urls, resolve('ontology', ontology), resolve('out', out),
                   resolve('model', model, DEFAULT_MODEL), show_sources, profiles, extraction)

    @staticmethod
    def _validate_profiles(profiles):
        if not isinstance(profiles, dict) or profiles.keys() - {'default', 'kaggle'}:
            raise ValueError('profiles должен содержать только default и kaggle')
        for profile in profiles.values():
            if not isinstance(profile, dict) or profile.keys() - {'kind', 'content_selector', 'title_selector', 'render_js'}:
                raise ValueError('Профиль поддерживает kind, content_selector, title_selector, render_js')
            if not isinstance(profile.get('render_js', False), bool):
                raise ValueError('render_js должен быть true или false')
            if profile.get('kind', 'unknown') not in {'unknown', 'model', 'dataset'}:
                raise ValueError('kind должен быть unknown, model или dataset')
            for key in ('content_selector', 'title_selector'):
                if key in profile and (not isinstance(profile[key], str) or not profile[key].strip()):
                    raise ValueError(f'{key} должен быть непустой строкой CSS')

    @staticmethod
    def _validate_extraction(extraction):
        keys = {'engine', 'model', 'base_url', 'max_tokens', 'max_chars', 'max_blocks', 'max_block_chars', 'use_lr'}
        if not isinstance(extraction, dict) or extraction.keys() - keys:
            raise ValueError('Неизвестные параметры extraction')
        if extraction.get('engine', 'rules') not in {'rules', 'routerai'}:
            raise ValueError('extraction.engine должен быть rules или routerai')
        if not isinstance(extraction.get('use_lr', True), bool):
            raise ValueError('extraction.use_lr должен быть true или false')
        for key in ('model', 'base_url'):
            if key in extraction and not isinstance(extraction[key], str):
                raise ValueError(f'extraction.{key} должен быть строкой')
        for key, lower, upper in [('max_tokens', 128, 16000), ('max_chars', 500, 100000),
                                  ('max_blocks', 1, 200), ('max_block_chars', 100, 10000)]:
            if key in extraction and (type(extraction[key]) is not int or not lower <= extraction[key] <= upper):
                raise ValueError(f'extraction.{key}: целое число от {lower} до {upper}')
