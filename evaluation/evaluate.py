"""CLI: сравнение извлечения на сохранённых HTML-снимках."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

if __package__ in {None, ''}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ontology_population.configuration import AppConfig
from evaluation.dataset import BenchmarkDataset
from evaluation.runner import BenchmarkRunner
from evaluation.report import BenchmarkReport
from evaluation.review import BenchmarkReviewer
from evaluation.review_form import BlindReviewForm
from evaluation.review_comparison import ReviewComparison
from evaluation.protocol import TestProtocol
from evaluation.block_analysis import BlockCoverageAnalyzer
from ontology_population.rdf.repository import OntologyRepository


def main():
    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gold', type=Path, default=root / 'gold.json')
    parser.add_argument('--snapshots', type=Path, help='HTML-снимки, если лежат отдельно от --gold')
    parser.add_argument('--config', type=Path, default=root.parent / 'ontology_population/config.json')
    parser.add_argument('--split', choices=['dev', 'test'], default='dev')
    parser.add_argument('--engine', choices=['rules', 'routerai', 'both'], default='rules')
    parser.add_argument('--allow-draft', action='store_true')
    parser.add_argument('--review', action='store_true', help='Показать эталон и цитаты, без API')
    parser.add_argument('--compare-review', type=Path, help='Сравнить JSON ручной разметки с его версией эталона, без API')
    parser.add_argument('--url', help='Выбрать одну страницу для --review')
    parser.add_argument('--source', action='store_true', help='С --review показать полный текст области источника без отсечения блоков')
    parser.add_argument('--capture', action='store_true', help='Скачать отсутствующие снимки выбранного split и связать новые пустые страницы с SHA256')
    parser.add_argument('--blocks', action='store_true', help='Проверить покрытие цитат и вклад бонуса LR, без API')
    parser.add_argument('--compare-lr', action='store_true', help='С --engine routerai/both: два платных прогона, с бонусом LR и без')
    parser.add_argument('--replay', type=Path, help='Повторить локальную проверку ответов из отчёта, без API; требуется отдельный --out')
    parser.add_argument('--out', type=Path, help='Путь JSON; с --review создаёт автономную HTML-форму без ответов')
    args = parser.parse_args()
    try:
        if sum([args.capture, args.review, args.blocks, bool(args.compare_review)]) > 1:
            raise ValueError('--capture, --review, --compare-review и --blocks используются отдельно')
        if (args.blocks or args.review or args.compare_review or args.capture) and args.engine != 'rules':
            raise ValueError('Этот режим не вызывает LLM; --engine routerai/both здесь не используется')
        if args.compare_lr and (args.engine == 'rules' or args.blocks or args.review or args.compare_review or args.capture):
            raise ValueError('--compare-lr используется только при оценке --engine routerai/both')
        if args.replay and (args.blocks or args.review or args.compare_review or args.capture or args.compare_lr or args.engine != 'rules'):
            raise ValueError('--replay используется отдельно от режимов загрузки и обращения к LLM')
        if args.replay and (args.out is None or args.out.resolve() == args.replay.resolve()
                           or (args.out.exists() and args.out.samefile(args.replay))):
            raise ValueError('Для --replay укажите --out, отличный от исходного отчёта')
        if (args.url or args.source) and not args.review:
            raise ValueError('--url и --source используются только вместе с --review')
        config = AppConfig.load(args.config)
        dataset = BenchmarkDataset(args.gold, args.snapshots)
        runner = BenchmarkRunner(dataset, config)
        if args.capture:
            dataset.capture(runner.analyzer, args.split)
            return
        pages = dataset.select(args.split, args.allow_draft or args.review or bool(args.compare_review))
        if args.compare_review:
            if args.out:
                BenchmarkReport(dataset, config).check_output(args.out)
                if (args.out.resolve() == args.compare_review.resolve()
                        or (args.out.exists() and args.out.samefile(args.compare_review))):
                    raise ValueError('Нельзя записывать сравнение поверх ручной разметки')
            comparison = ReviewComparison(dataset, OntologyRepository(config.ontology))
            result = comparison.compare(args.compare_review, pages)
            comparison.show(result)
            if args.out:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
                print(f'Сравнение разметки: {args.out}')
            return
        if args.review:
            if args.out:
                if args.url:
                    pages = [page for page in pages if page['url'] == args.url]
                    if not pages:
                        raise ValueError('URL не найден в выбранном split')
                BenchmarkReport(dataset, config).check_output(args.out)
                BlindReviewForm(dataset, OntologyRepository(config.ontology)).save(pages, args.out)
                print(f'Форма без эталонных ответов: {args.out}')
            else:
                BenchmarkReviewer(dataset, runner.analyzer).show(pages, args.url, args.source)
            return
        report = BenchmarkReport(dataset, config)
        out = args.out or (None if args.blocks else root.parent / 'output/evaluation_result.json')
        if out is not None:
            report.check_output(out)
        for page in pages:
            dataset.html(page)
        if args.replay:
            source_report = json.loads(args.replay.read_text(encoding='utf-8'))
            if source_report['split'] != args.split:
                raise ValueError('Split не совпадает с сохранённым прогоном')
            results = runner.replay(pages, source_report)
            origin = {'path': str(args.replay.resolve()),
                      'sha256': hashlib.sha256(args.replay.read_bytes()).hexdigest(),
                      'source_sha256': source_report['source_sha256'], 'settings': source_report['settings']}
            report.save(out, args.split, pages, results, replay_of=origin)
            report.show(out, results)
            return
        if args.blocks:
            TestProtocol(dataset, config).verify(pages)
            coverage = BlockCoverageAnalyzer(dataset, runner.analyzer, config).run(pages)
            BlockCoverageAnalyzer.show(coverage)
            if out is not None:
                report.save(out, args.split, pages, {'block_analysis': coverage})
                print(f'Диагностика блоков: {out}')
            return
        engines = ['rules', 'routerai'] if args.engine == 'both' else [args.engine]
        results = runner.run(pages, engines, args.compare_lr)
        report.save(out, args.split, pages, results)
        report.show(out, results)
    except (ValueError, KeyError, OSError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
