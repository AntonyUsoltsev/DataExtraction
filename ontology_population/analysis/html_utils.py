"""Позиционный CSS-путь к узлу исходного DOM."""


def css_selector(tag) -> str:
    parts = []
    while tag is not None and tag.name != '[document]':
        position = len(tag.find_previous_siblings(tag.name)) + 1
        parts.append(f'{tag.name}:nth-of-type({position})')
        tag = tag.parent
    return ' > '.join(reversed(parts))
