from bs4 import BeautifulSoup
from .base_parser import BaseParser


class BS4Parser(BaseParser):
    name = "BeautifulSoup"

    def parse(self):
        soup = BeautifulSoup(self.fetch(), "html.parser")
        conferences = []

        for item in soup.select(".news-item-wrapper"):
            title_el = item.select_one(".news-title a")
            date_el = item.select_one(".news-date time")
            ext_link_el = item.select_one(".news-image a")
            body_el = item.select_one(".news-body")

            conferences.append({
                "title": title_el.text.strip() if title_el else None,
                "date": date_el.text.strip() if date_el else None,
                "page_link": "https://www.iis.nsk.su" + title_el["href"] if title_el else None,
                "external_link": ext_link_el["href"] if ext_link_el else None,
                "body": body_el.text.strip() if body_el else None,
            })
        return conferences
