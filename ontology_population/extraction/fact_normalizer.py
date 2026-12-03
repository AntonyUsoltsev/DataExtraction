"""Нормализация значений без сети и RDF."""
import re


class FactNormalizer:
    LICENSES = (
        (r'cc[\s-]*by[\s-]*nc[\s-]*sa[\s-]*4\.0', 'cc-by-nc-sa-4.0'),
        (r'cc[\s-]*by[\s-]*sa[\s-]*4\.0', 'cc-by-sa-4.0'),
        (r'cc[\s-]*by[\s-]*4\.0', 'cc-by-4.0'),
        (r'cc0(?:[\s-]*1\.0)?(?::?\s*public domain)?', 'cc0-1.0'),
        (r'apache(?: license)?(?:,? version)?[\s-]*2\.0', 'apache-2.0'),
        (r'mit(?: license)?', 'mit'),
    )
    SIZE = re.compile(
        r'(?<![\w.,])(?:(?:more than|over|about|approximately|around|at least)\s+)?'
        r'\d[\d,]*(?:\.\d+)?\s*\+?\s*(?:(?:train(?:ing)?|validation|test|dev)\s+)?'
        r'(?:question[- ]answer pairs?|records?|responses?|examples?|samples?|rows?|'
        r'documents?|images?|books?|words?|tokens?|[KMGT]?i?B|bytes?|запис\w*|пример\w*)\b', re.I)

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
        matches = [m.group().strip() for m in self.SIZE.finditer(quote)]
        matches = [m for m in matches if value in m or m in value]
        if len(set(matches)) != 1:
            raise ValueError('размер должен однозначно содержать число и единицы без количества признаков')
        size = matches[0]
        if scope is not None:
            if not isinstance(scope, str) or not scope.strip() or scope not in quote:
                raise ValueError('версия или часть датасета не подтверждена цитатой')
            return f'{scope}: {size}'
        # Версионные/частичные размеры нельзя выдать за размер всего репозитория.
        if (re.search(r'\b(?:train(?:ing)?|validation|test|dev|version)\b|\bv\d', quote, re.I)
                or re.search(r'\b[A-Z][\w-]*\s+\d+\.\d+\b', quote)):
            raise ValueError('для размера версии или части датасета необходимо поле scope')
        return size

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
