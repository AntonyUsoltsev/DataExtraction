"""CLI: URL -> анализ страницы -> факты -> онтология."""
import argparse
from pathlib import Path
import sys

# Прямой запуск файла из любой рабочей папки.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ontology_population.configuration import AppConfig
from ontology_population.population_service import PopulationService


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=Path(__file__).with_name('config.json'))
    parser.add_argument('--url', nargs='+')
    parser.add_argument('--ontology', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--model', type=Path)
    parser.add_argument('--preview', action='store_true', help='Показать запрос к LLM без API и записи TTL')
    parser.add_argument('--show-sources', action=argparse.BooleanOptionalAction, default=None,
                        help='Показать фрагменты и HTML-элементы источников')
    args = parser.parse_args()
    try:
        config = AppConfig.load(args.config, urls=args.url, ontology=args.ontology,
                                out=args.out, model=args.model, show_sources=args.show_sources)
        PopulationService(config).run(preview_only=args.preview)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
