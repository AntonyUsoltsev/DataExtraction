# main_content_detection

Бинарная классификация текстовых листьев DOM: **основной контент / шаблон (boilerplate)**.

Для применения прежнего метода к отдельной странице добавлен `analyzer.py`: `python analyzer.py --train` сохраняет модель, `python analyzer.py --url https://huggingface.co/ai-forever/ruRoberta-large` печатает выделенный текст. Используются те же признаки и LR, что в эксперименте. Сквозное наполнение онтологии по URL — в `../ontology_population/from_url.py`.

## Связь с page_block_classifier

| | main_content_detection | page_block_classifier |
|---|---|---|
| Задача | content / boilerplate | 7 функциональных классов (FC) |
| Датасет | html-boilerplate-labeled | WebClasSeg-25 |

## Установка

```powershell
cd main_content_detection
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
npm install
```

## Запуск

```powershell
python run_experiments.py --max-pages 500 --test-fraction 0.2 --seed 42
```

| Параметр | Смысл |
|----------|--------|
| `--max-pages` | Число страниц (500) |
| `--test-fraction` | Доля тестовых страниц (0.2) |
| `--methods` | `lr`, `trafilatura`, `readability` |

## Методы

- **LR + DOM-признаки** — обучаемая логистическая регрессия
- **Trafilatura / Readability** — baseline extractors

## Утилиты

```powershell
python tools/discover_labels.py --max-pages 100
```
