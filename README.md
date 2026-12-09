# DataExtraction

Код анализа веб-страниц и извлечения сведений о моделях и датасетах в RDF-онтологию.

## Структура

| Каталог | Содержимое |
|---|---|
| [ontology_population](ontology_population/README.md) | Загрузка страниц Hugging Face и Kaggle, извлечение по правилам или через LLM, проверка фактов и запись RDF |
| [evaluation](evaluation/README.md) | Сохранённые страницы, эталон, ручная разметка, сравнение методов и метрики |
| [main_content_detection](main_content_detection/README.md) | Обучение и применение логистической регрессии для отделения содержательного текста от служебного; используется в `ontology_population` |
| [html_parsers_compare](html_parsers_compare/README.md) | Сравнение способов извлечения данных из HTML |
| [page_block_classifier](page_block_classifier/README.md) | Эксперименты с классификацией функциональных блоков страницы; в наполнение онтологии не подключены |
| [ontology](ontology/ml_2025-actual.ttl) | Исходная онтология, используемая конфигом и тестами |

`DataExtraction` - корень Git-репозитория. Соседние каталоги с документами и статьями для запуска не нужны.

## Запуск

Все команды выполняются из каталога `DataExtraction`. Для нового клона:

```powershell
python -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
& $python -m playwright install chromium
& $python .\ontology_population\from_url.py
```

Существующее окружение `main_content_detection/.venv` можно использовать без переноса: укажите его Python в `$python` или в IDE. Точка запуска - `ontology_population/from_url.py`.

Ссылки, пути и режим извлечения задаются в [config.json](ontology_population/config.json):

- `urls` - страницы для обработки;
- `ontology` и `out` - исходная онтология и файл результата;
- `extraction.engine` - `routerai` или `rules`;
- `extraction.model` - ID модели RouterAI.

Для `routerai` задайте `ROUTERAI_API_KEY` в переменных окружения IDE или терминала. Ключ в конфиг не записывается. В режиме `rules` LLM не вызывается, но страницы по-прежнему загружаются из интернета.

По умолчанию используется `ontology/ml_2025-actual.ttl`, результат записывается в `output/ontology.ttl`.
Существующий выходной файл перезаписывается. Исходная онтология защищена от перезаписи.

В репозиторий входят исходная онтология, код, небольшой обученный файл `main_content_detection/content_model.joblib`, эталон и HTML-снимки пилота. LR-модель совместима с закреплённой версией scikit-learn 1.8.0; повторное обучение для обычного запуска не нужно.
Окружения Python, ключи и рабочие результаты в `output/` исключены из Git. Первичные отчёты эксперимента хранятся в `evaluation/runs/`. Зависимости устанавливаются из `requirements.txt`; Chromium устанавливается отдельной командой выше.

## Проверки

Предварительная оценка правил на сохранённых HTML и запуск тестов не требуют сети:

```powershell
& $python .\evaluation\evaluate.py --engine rules --split dev
& $python .\evaluation\evaluate.py --blocks --split dev
& $python -m unittest discover -s .\ontology_population\tests -v
& $python -m unittest discover -s .\evaluation\tests -v
```

Dev и test содержат по 12 страниц с разметкой, согласованной автором проекта. На test правила получили F1 0,20, Qwen - 0,75 по поддерживаемым размеченным полям. Эталон, первичные отчёты и разбор ошибок описаны в [README оценки](evaluation/README.md). Форма для отдельной ручной проверки создаётся командой `evaluation/evaluate.py --review --split test --out output/test_review.html`.

`--allow-draft` разрешает предварительные метрики на dev. Для test нужны подтверждённая разметка и совпадение метода с зафиксированным протоколом. Для сравнения с LLM используется `--engine both`; это вызывает RouterAI.

`--blocks` показывает, на каком этапе теряются полные эталонные цитаты, и сравнивает отбор с бонусом LR и без него. API не вызывается, файлы по умолчанию не создаются. Это диагностика подготовки текста, а не качество извлечения фактов.

Установка зависимостей, подготовка Chromium, аудит онтологии и описание классов - в [README наполнения](ontology_population/README.md). Ручная проверка, версии эталона и воспроизведение результатов - в [README оценки](evaluation/README.md). Старый запуск `ontology_population/evaluate.py` также работает.
