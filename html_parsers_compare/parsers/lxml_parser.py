import requests
from lxml import html
from .base_parser import BaseParser


class LXMLParser(BaseParser):
    name = "LXML"

    def parse(self):
        page = requests.get(self.URL).content
        tree = html.fromstring(page)

        blocks = tree.xpath('//div[contains(@class, "news-item-wrapper")]')
        results = []

        for b in blocks:
            title = b.xpath('.//div[contains(@class,"news-title")]//a/text()')
            title = title[0].strip() if title else None

            page_link = b.xpath('.//div[contains(@class,"news-title")]//a/@href')
            page_link = "https://www.iis.nsk.su" + page_link[0] if page_link else None

            date = b.xpath('.//div[contains(@class,"news-date")]//time/text()')
            date = date[0].strip() if date else None

            ext_link = b.xpath('.//div[contains(@class,"news-image")]//a/@href')
            ext_link = ext_link[0] if ext_link else None

            results.append({
                "title": title,
                "date": date,
                "page_link": page_link,
                "external_link": ext_link,
            })
        return results
