from .base_parser import BaseParser


class SeleniumParser(BaseParser):
    name = "Selenium"

    def parse(self):
        try:
            from selenium import webdriver
            from selenium.webdriver.common.by import By
        except ImportError:
            print("Selenium is not installed.")
            return []

        driver = webdriver.Chrome()
        driver.get(self.URL)

        items = driver.find_elements(By.CSS_SELECTOR, ".news-item-wrapper")
        results = []

        for item in items:
            title_el = item.find_element(By.CSS_SELECTOR, ".news-title a")
            date_el = item.find_element(By.CSS_SELECTOR, ".news-date time")

            results.append({
                "title": title_el.text,
                "date": date_el.text,
                "page_link": title_el.get_attribute("href")
            })

        driver.quit()
        return results
