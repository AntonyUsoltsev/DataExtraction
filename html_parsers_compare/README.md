# html_parsers_compare

Практика 1 семестра: извлечение данных о конференциях с сайта ИСИ СО РАН (`/conferences`) с помощью разных HTML-парсеров.

Сравниваются четыре подхода; результаты сохраняются в `output/*.json`.

## Связь с другими модулями

| Этап | Модуль | Подход |
|------|--------|--------|
| 1 семестр | `html_parsers_compare/` | парсинг по DOM / селекторам |
| 2 семестр | `main_content_detection/` | content vs boilerplate |
| 2 семестр | `page_block_classifier/` | 7 функциональных классов FC |

## Структура

```text
html_parsers_compare/
  main.py
  parsers/
  utils/
  output/
```

## Установка и запуск

```powershell
cd html_parsers_compare
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

Для Selenium нужен Chrome и ChromeDriver.

## Источник

URL в `parsers/base_parser.py`: раздел «Конференции» на сайте ИСИ СО РАН.
