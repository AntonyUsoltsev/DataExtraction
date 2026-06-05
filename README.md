# DataExtraction

Методы извлечения и структурного анализа данных с веб-страниц (практика / ВКР).

## Структура

```text
DataExtraction/
  html_parsers_compare/      практика 1 сем: сравнение HTML-парсеров
  main_content_detection/    content vs boilerplate (+ baseline)
  page_block_classifier/     7 функциональных классов блоков страницы
```

| Каталог | Задача | Источник |
|---------|--------|----------|
| `html_parsers_compare/` | BS4, lxml, Selectolax, Selenium | сайт ИСИ `/conferences` |
| `main_content_detection/` | бинарная классификация листьев DOM | [html-boilerplate-labeled](https://huggingface.co/datasets/williambrach/html-boilerplate-labeled) |
| `page_block_classifier/` | FC-сегментация (Title, Header, Navigation, …) | [WebClasSeg-25](https://doi.org/10.5281/zenodo.14881792) |

```text
HTML-страница
    ├─► html_parsers_compare/      парсеры / селекторы     → извлечение фактов
    ├─► main_content_detection/     content vs boilerplate  → фильтр шума
    └─► page_block_classifier/     7 FC-классов            → структура для ОПИВ / ИНИР
```

## Быстрый старт

### html_parsers_compare

```powershell
cd html_parsers_compare
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

### main_content_detection

```powershell
cd main_content_detection
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
npm install
python run_experiments.py --max-pages 500 --test-fraction 0.2 --seed 42
```

### page_block_classifier

```powershell
cd page_block_classifier
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python prepare_data.py --zenodo-dir .\data_zenodo --out .\data_prepared --max-pages 0
python run_experiments.py --data-root .\data_prepared --max-pages 0
```

Подробные инструкции — в README каждого каталога.

## Требования

- Python 3.10+
- Node.js (только для baseline Readability в `main_content_detection/`)

## Данные

- `main_content_detection/` — Hugging Face, загрузка при запуске
- `page_block_classifier/` — Zenodo в `data_zenodo/`, затем `prepare_data.py`

## GitHub

```powershell
cd DataExtraction
git init
git add .
git commit -m "Initial commit"
```
