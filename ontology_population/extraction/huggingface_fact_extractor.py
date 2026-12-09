import re

from .default_fact_extractor import DefaultFactExtractor


class HuggingFaceFactExtractor(DefaultFactExtractor):
    """Применяет правила к разделам карточки Hugging Face."""

    def resource_name(self, page):
        if page.kind == 'dataset':
            return re.sub(r'^Dataset Card for\s+', '', page.title, flags=re.I).strip("\"' ")
        return page.title

    def extract(self, page):
        return self._extract_fields(page)
