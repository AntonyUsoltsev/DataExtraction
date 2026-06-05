import requests


class BaseParser:
    URL = "https://www.iis.nsk.su/conferences"

    def fetch(self):
        """Load HTML from website."""
        return requests.get(self.URL).text

    def parse(self):
        """Override in subclasses."""
        raise NotImplementedError("Parse method must be implemented in subclass")
