class ConsoleReporter:
    """Показывает факты, источники и предупреждения в консоли."""

    def show(self, page, facts, warnings, show_sources=False):
        print(f'\n{facts.url}\nБлоков после LR и правил сайта: {len(page.blocks)}')
        print('Извлечённые сведения:')
        for field, value in facts.values().items():
            print(f'{field}: {value}')
            if show_sources:
                for evidence in facts.evidence.get(field, []):
                    quote = evidence.quote
                    preview = quote[:180] + '…' if len(quote) > 180 else quote
                    print(f'  Источник ({evidence.origin}): [{evidence.block.section}] {preview}')
                    if evidence.block.selector:
                        print(f'  HTML: {evidence.block.selector}')
        if show_sources:
            print(f'HTML SHA256: {facts.source_sha256}')
        for warning in warnings:
            print(f'Предупреждение: {warning}')
