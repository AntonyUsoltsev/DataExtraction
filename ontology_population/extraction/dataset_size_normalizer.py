import re
from decimal import Decimal


class DatasetSizeNormalizer:
    """Сопоставляет количество и единицы с цитатой, сохраняя приблизительность и scope."""

    NUMBER = r'(?:\d{1,3}(?:[, ]\d{3})+|\d+)(?:\.\d+)?'
    PREFIX = r'(?:(?:more than|over|about|approximately|around|at least)\s+)?'
    QUANTITY = PREFIX + NUMBER + r'\s*(?:[KMBT](?![a-z]))?\s*\+?'
    UNITS = (r'question[- ]answer pairs?|records?|responses?|examples?|samples?|rows?|'
             r'documents?|images?|books?|words?|tokens?|[KMGT]?i?B|bytes?|запис\w*|пример\w*')
    MODIFIERS = (r'(?:\d+\s*[x×]\s*\d+(?:\s*[x×]\s*\d+)?\s+)?'
                 r'(?:(?:train(?:ing)?|validation|test|dev|colour|color|grayscale|greyscale|rgb)\s+){0,3}')
    FORWARD = re.compile(r'(?<![\w.,+-])(?P<number>' + QUANTITY + r')\s*' + MODIFIERS
                         + r'(?P<unit>' + UNITS + r')\b', re.I)
    REVERSE = re.compile(r'\b(?P<unit>' + UNITS + r')\s*[:=]\s*(?P<number>' + QUANTITY + r')(?![\w.,])', re.I)
    BARE = re.compile(r'\s*(?P<number>' + QUANTITY + r')\s*', re.I)

    def normalize(self, value: str, quote: str, scope: str | None = None) -> str:
        proposed = self._quantities(value)
        if not proposed:
            bare = self.BARE.fullmatch(value)
            if bare:
                proposed = [(bare['number'].strip(), None)]
        supported = [quantity for quantity in self._quantities(quote)
                     if any(self._matches(quantity, candidate) for candidate in proposed)]
        unique = {(self._number(number), self._unit(unit)) for number, unit in supported}
        if len(unique) != 1:
            raise ValueError('размер должен однозначно содержать подтверждённые число и единицы без количества признаков')
        number, unit = supported[0]
        unit = unit.strip() if re.fullmatch(r'[KMGT]?i?B', unit, re.I) else unit.strip().casefold()
        size = f'{self._render_number(number)} {unit}'
        if scope is not None:
            if not isinstance(scope, str) or not scope.strip() or scope not in quote:
                raise ValueError('версия или часть датасета не подтверждена цитатой')
            return f'{scope}: {size}'
        if (re.search(r'\b(?:train(?:ing)?|validation|test|dev|version)\b|\bv\d', quote, re.I)
                or re.search(r'\b[A-Z][\w-]*\s+\d+\.\d+\b', quote)):
            raise ValueError('для размера версии или части датасета необходимо поле scope')
        return size

    @classmethod
    def _matches(cls, source, proposed):
        number, unit = source
        other_number, other_unit = proposed
        same_unit = other_unit is None or cls._unit(unit) == cls._unit(other_unit)
        return same_unit and cls._same_number(number, other_number)

    @classmethod
    def _quantities(cls, text):
        return [(m['number'].strip(), m['unit']) for pattern in (cls.FORWARD, cls.REVERSE)
                for m in pattern.finditer(text)]

    @staticmethod
    def _number(text):
        match = re.fullmatch(r'(?P<prefix>[^\d]*)(?P<number>[\d,. ]+?)\s*(?P<scale>[KMBT]?)\s*(?P<plus>\+?)', text, re.I)
        number = Decimal(match['number'].replace(',', '').replace(' ', ''))
        number *= {'': 1, 'K': 10**3, 'M': 10**6, 'B': 10**9, 'T': 10**12}[match['scale'].upper()]
        return number, match['prefix'].strip().casefold(), bool(match['plus'])

    @classmethod
    def _same_number(cls, source, proposed):
        source_number, source_prefix, source_plus = cls._number(source)
        value_number, value_prefix, value_plus = cls._number(proposed)
        return (source_number == value_number and (not value_prefix or source_prefix == value_prefix)
                and (not value_plus or source_plus))

    @classmethod
    def _render_number(cls, text):
        if not re.search(r'[KMBT]\s*\+?$', text, re.I):
            return text.strip()
        number, prefix, plus = cls._number(text)
        rendered = str(int(number)) if number == number.to_integral_value() else format(number.normalize(), 'f')
        return (prefix + ' ' if prefix else '') + rendered + ('+' if plus else '')

    @staticmethod
    def _unit(text):
        return text.casefold().replace('-', ' ').rstrip('s')
