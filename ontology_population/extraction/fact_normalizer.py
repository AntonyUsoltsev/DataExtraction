import re
from .dataset_size_normalizer import DatasetSizeNormalizer


class FactNormalizer:
    """Приводит лицензии, задачи и размеры к поддержанным значениям с подтверждением цитатой."""

    LICENSES = (
        (r'cc[\s-]*by[\s-]*nc[\s-]*sa[\s-]*4\.0', 'cc-by-nc-sa-4.0'),
        (r'cc[\s-]*by[\s-]*sa[\s-]*4\.0', 'cc-by-sa-4.0'),
        (r'cc[\s-]*by[\s-]*4\.0', 'cc-by-4.0'),
        (r'cc0(?:[\s-]*1\.0)?(?::?\s*public domain)?', 'cc0-1.0'),
        (r'apache(?: license)?(?:,? version)?[\s-]*2\.0', 'apache-2.0'),
        (r'mit(?: license)?', 'mit'),
    )
    def license(self, value: str, quote: str) -> str:
        def identifiers(text):
            found = set()
            for pattern, identifier in self.LICENSES:
                # Для совпадающих CC-лицензий полное название предотвращает укорочение.
                if re.fullmatch(pattern, text.strip(), re.I):
                    found.add(identifier)
            return found
        values = identifiers(value)
        for pattern, identifier in self.LICENSES:
            if identifier in values and re.search(r'(?<![\w-])' + pattern + r'(?![\w-])', quote, re.I):
                return identifier
        if not values and value.casefold() in quote.casefold():
            return value.strip()  # Неизвестные лицензии сохраняем буквально.
        raise ValueError('лицензия не подтверждена цитатой')

    def dataset_size(self, value: str, quote: str, scope=None) -> str:
        return DatasetSizeNormalizer().normalize(value, quote, scope)

    def task(self, value: str, quote: str, choices: list[dict]) -> str:
        key = value.strip().casefold()
        for choice in choices:
            aliases = [choice['value'], *choice['labels'], *choice.get('aliases', [])]
            if key in {a.casefold() for a in aliases}:
                # Упоминание только названия теста не подтверждает задачу.
                terms = [re.escape(a) for a in aliases]
                terms.extend(choice.get('evidence_patterns', []))
                if not any(re.search(r'(?<!\w)(?:' + term + r')(?!\w)', quote, re.I) for term in terms):
                    raise ValueError('задача не подтверждена цитатой; название бенчмарка недостаточно')
                return choice['value']
        raise ValueError('задача отсутствует в словаре онтологии')
