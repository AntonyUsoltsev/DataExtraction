from parsers.bs4_parser import BS4Parser
from parsers.lxml_parser import LXMLParser
from parsers.selectolax_parser import SelectolaxParser
from parsers.selenium_parser import SeleniumParser
from utils.saver import save_json

class ParserRunner:
    def __init__(self):
        """List of parsers to be run"""
        self.parsers = [
            BS4Parser(),
            LXMLParser(),
            SelectolaxParser(),
            SeleniumParser(),
        ]

    def run_all(self):
        print("\n===== STARTING ALL PARSERS =====\n")

        for parser in self.parsers:
            print(f"\n--- {parser.name} ---")
            try:
                data = parser.parse()
                print(f"Extracted {len(data)} items")

                # Save results to JSON
                filename = f"{parser.name.lower().replace(' ', '_')}.json"
                save_json(data, filename)

            except Exception as e:
                print(f"Error in {parser.name}: {e}")

        print("\n===== DONE =====\n")
