from dataclasses import replace

from .default_fact_extractor import DefaultFactExtractor


class KaggleFactExtractor(DefaultFactExtractor):
    """Нормализует разделы Kaggle перед общим извлечением по правилам."""

    def extract(self, page):
        if page.kind == 'model':
            # Метаданные «Yes» и «Apache 2.0» не являются описанием модели.
            page = replace(page, blocks=[replace(b, is_paragraph=b.is_paragraph and len(b.text) >= 60)
                                         for b in page.blocks])
        return super().extract(page)

    def section_aliases(self, page):
        aliases = super().section_aliases(page)
        aliases.update({'about dataset': 'dataset summary', 'about this dataset': 'dataset summary'})
        if page.kind == 'model':
            aliases.update({'about variation': 'model description', 'model details': 'model description'})
        return aliases
