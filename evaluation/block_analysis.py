from ontology_population.analysis.content_preprocessor import ContentPreprocessor
from ontology_population.rdf.repository import OntologyRepository


class BlockCoverageAnalyzer:
    """Измеряет покрытие цитат после отбора, не передавая эталон ранжированию."""

    STAGES = ('source_scope', 'lr_blocks', 'candidates', 'selected_lr', 'selected_no_lr')

    def __init__(self, dataset, analyzer, config):
        self.dataset = dataset
        self.analyzer = analyzer
        self.repository = OntologyRepository(config.ontology)
        limits = {key: config.extraction[key] for key in ('max_chars', 'max_blocks', 'max_block_chars')
                  if key in config.extraction}
        self.with_lr = ContentPreprocessor(**limits, use_lr=True)
        self.without_lr = ContentPreprocessor(**limits, use_lr=False)

    def run(self, pages):
        rows = []
        for entry in pages:
            page = self.analyzer.analyze_html(entry['url'], self.dataset.html(entry))
            schema = self.dataset.extraction_schema(self.repository, page.kind)
            candidates = self.with_lr.candidates(page)
            selected = self.with_lr.select(page, schema, candidates)
            no_lr = self.without_lr.select(page, schema, candidates)
            texts = {'source_scope': [ContentPreprocessor.source_root(page).get_text(' ', strip=True)],
                     'lr_blocks': [b.text for b in page.blocks],
                     'candidates': [b.text for b in candidates],
                     'selected_lr': [b.text for b in selected],
                     'selected_no_lr': [b.text for b in no_lr]}
            coverage = {stage: {'matched': 0, 'total': 0} for stage in self.STAGES}
            missing = []
            for field, annotation in entry['fields'].items():
                for value in dict.fromkeys(annotation['values']):
                    quotes = [e['quote'] for e in annotation['evidence'] if e['value'] == value]
                    absent = []
                    for stage in self.STAGES:
                        found = self.contains_quote(texts[stage], quotes)
                        coverage[stage]['total'] += 1
                        coverage[stage]['matched'] += found
                        if not found:
                            absent.append(stage)
                    if absent:
                        missing.append({'field': field, 'value': value, 'quotes': quotes, 'absent_from': absent})
            rows.append({'url': page.url, 'coverage': coverage, 'missing': missing,
                         'candidates': len(candidates), 'blocks_lr': len(selected), 'blocks_no_lr': len(no_lr),
                         'budget_lr': sum(len(b.section) + len(b.text) for b in selected),
                         'budget_no_lr': sum(len(b.section) + len(b.text) for b in no_lr),
                         'shared_blocks': len({(b.selector, b.text) for b in selected}
                                              & {(b.selector, b.text) for b in no_lr})})
        total = {stage: {'matched': sum(r['coverage'][stage]['matched'] for r in rows),
                         'total': sum(r['coverage'][stage]['total'] for r in rows)} for stage in self.STAGES}
        return {'provisional': any(not p['reviewed'] for p in pages), 'coverage': total, 'pages': rows,
                'limits': {'max_chars': self.with_lr.max_chars, 'max_blocks': self.with_lr.max_blocks,
                           'max_block_chars': self.with_lr.max_block_chars},
                'unit': 'Annotated positive fact with at least one full evidence quote in a single block; whitespace normalized.',
                'note': 'Quote coverage is not fact recall or content precision. A quote spanning headings or blocks may be unmatched even when its value is present. LR comparison disables only its ranking bonus, not HTML analysis.'}

    @staticmethod
    def contains_quote(texts, quotes):
        return any(' '.join(quote.split()) in ' '.join(text.split())
                   for quote in quotes if quote.strip() for text in texts)

    @classmethod
    def show(cls, result):
        if result['provisional']:
            print('ЧЕРНОВОЙ ЭТАЛОН: покрытие требует независимой проверки разметки.')
        print('Полные цитаты: область HTML / блоки LR / кандидаты / отбор с LR / отбор без бонуса LR')
        for row in result['pages']:
            counts = ' / '.join(str(row['coverage'][s]['matched']) for s in cls.STAGES)
            total = row['coverage']['source_scope']['total']
            print(f'{row["url"]}: {counts} из {total}; кандидатов {row["candidates"]}; '
                  f'блоков {row["blocks_lr"]}/{row["blocks_no_lr"]}; '
                  f'бюджет {row["budget_lr"]}/{row["budget_no_lr"]} символов')
            for item in row['missing']:
                if 'selected_lr' in item['absent_from']:
                    print(f'  Цитата {item["field"]} не найдена целиком в одном выбранном блоке.')
        print('ИТОГО:', ' / '.join(str(result['coverage'][s]['matched']) for s in cls.STAGES),
              'из', result['coverage']['source_scope']['total'])
        print('Это покрытие цитат, не F1 извлечения. Отключается только бонус LR при ранжировании.')
