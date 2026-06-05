# page_block_classifier

Функциональная сегментация веб-страниц (7 классов FC) на датасете WebClasSeg-25.

Классы: `Title`, `Header`, `Navigation`, `Main content`, `Footer`, `Advertisement`, `Image`.

## Связь с main_content_detection

| Этап | Модуль | Результат |
|------|--------|-----------|
| main_content_detection | content vs boilerplate | фильтр шума |
| page_block_classifier | 7 FC-классов | структура для ОПИВ/ИНИР |

## Данные

- DOI: [10.5281/zenodo.14881792](https://doi.org/10.5281/zenodo.14881792)
- В `data_zenodo/`: `annotations.json`, `mhtml.zip`, `train_test_split.csv`

## Установка

```powershell
cd page_block_classifier
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Шаг 1. Подготовка

```powershell
python prepare_data.py --zenodo-dir .\data_zenodo --out .\data_prepared --max-pages 0
```

## Шаг 2. Эксперимент

```powershell
python run_experiments.py --data-root .\data_prepared --max-pages 0
```

| Параметр | Смысл |
|----------|--------|
| `--data-root` | Корень с page_id/dom.html |
| `--max-pages` | 0 = все страницы |
| `--methods` | `lr` |
