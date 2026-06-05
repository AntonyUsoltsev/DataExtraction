from selectolax.parser import HTMLParser
from .base_parser import BaseParser


class SelectolaxParser(BaseParser):
    name = "Selectolax"

    def parse(self):
        tree = HTMLParser(self.fetch())
        results = []

        for item in tree.css(".news-item-wrapper"):
            title_node = item.css_first(".news-title a")
            date_node = item.css_first(".news-date time")
            ext_node = item.css_first(".news-image a")

            results.append({
                "title": title_node.text(strip=True) if title_node else None,
                "date": date_node.text(strip=True) if date_node else None,
                "page_link": "https://www.iis.nsk.su" + title_node.attributes.get("href") if title_node else None,
                "external_link": ext_node.attributes.get("href") if ext_node else None,
            })

        return results
