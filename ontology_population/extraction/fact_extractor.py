from urllib.parse import urlparse

from .default_fact_extractor import DefaultFactExtractor
from .huggingface_fact_extractor import HuggingFaceFactExtractor
from .kaggle_fact_extractor import KaggleFactExtractor


class FactExtractor:
    """Выбирает обработчик правил извлечения по сайту."""

    def __init__(self):
        self.default = DefaultFactExtractor()
        self.kaggle = KaggleFactExtractor()
        self.huggingface = HuggingFaceFactExtractor()

    def extract(self, page):
        host = urlparse(page.url).hostname
        if host == 'huggingface.co':
            return self.huggingface.extract(page)
        if host in {'kaggle.com', 'www.kaggle.com'}:
            return self.kaggle.extract(page)
        return self.default.extract(page)
