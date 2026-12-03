"""CLI: сравнение извлечения на сохранённых HTML-снимках."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ontology_population.configuration import AppConfig
from ontology_population.evaluation.dataset import BenchmarkDataset
from ontology_population.evaluation.runner import BenchmarkRunner
from ontology_population.evaluation.report import BenchmarkReport
from ontology_population.evaluation.review import BenchmarkReviewer


def main():
    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gold', type=Path, default=root / 'evaluation/gold.json')
    parser.add_argument('--config', type=Path, default=root / 'config.json')
    parser.add_argument('--split', choices=['dev', 'test'], default='dev')
    parser.add_argument('--engine', choices=['rules', 'routerai', 'both'], default='rules')
    parser.add_argument('--allow-draft', action='store_true')
    parser.add_argument('--review', action='store_true', help='Показать эталон и цитаты, без API')
    parser.add_argument('--url', help='Выбрать одну страницу для --review')
    parser.add_argument('--source', action='store_true', help='С --review показать полный текст области источника без отсечения блоков')
    parser.add_argument('--capture', action='store_true', help='Скачать только отсутствующие снимки')
    parser.add_argument('--out', type=Path, default=root / 'evaluation/result.json')
    args = parser.parse_args()
    try:
        if args.capture and args.review:
            raise ValueError('--capture и --review нельзя выполнять одновременно')
        if (args.url or args.source) and not args.review:
            raise ValueError('--url и --source используются только вместе с --review')
        config = AppConfig.load(args.config)
        dataset = BenchmarkDataset(args.gold)
        runner = BenchmarkRunner(dataset, config)
        if args.capture:
            dataset.capture(runner.analyzer)
            return
        pages = dataset.select(args.split, args.allow_draft or args.review)
        if args.review:
            BenchmarkReviewer(dataset, runner.analyzer).show(pages, args.url, args.source)
            return
        report = BenchmarkReport(dataset, config)
        report.check_output(args.out)
        for page in pages:
            dataset.html(page)
        engines = ['rules', 'routerai'] if args.engine == 'both' else [args.engine]
        results = runner.run(pages, engines)
        report.save(args.out, args.split, pages, results)
        report.show(args.out, results)
    except (ValueError, KeyError, OSError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
