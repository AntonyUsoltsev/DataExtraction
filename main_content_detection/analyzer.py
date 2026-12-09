"""Обучение LR и выделение содержательных листьев DOM."""
import argparse
import hashlib
import sys
from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import requests
from bs4 import BeautifulSoup
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

if __package__ in {None, ''}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from main_content_detection.methods.logistic_regression import _build_xy_for_page
from main_content_detection.shared.dataset import load_pages, make_test_ids
from main_content_detection.shared.features import FEATURE_DIM, extract_leaf_features
from main_content_detection.shared.labels import LABEL_CONTENT

DEFAULT_MODEL = Path(__file__).with_name('content_model.joblib')


def train(model_path=DEFAULT_MODEL, max_pages=500):
    pages = load_pages(max_pages, seed=42)
    test_ids = make_test_ids(pages, test_fraction=0.2)
    train_pages = [p for p in pages if p['page_id'] not in test_ids]
    samples = [_build_xy_for_page(p['labeled_html'])[:2] for p in train_pages]
    samples = [(x, y) for x, y in samples if len(y)]
    if not samples:
        raise ValueError('Нет размеченных обучающих примеров')
    x = np.vstack([x for x, _ in samples])
    y = np.concatenate([y for _, y in samples])
    scaler = StandardScaler()
    classifier = LogisticRegression(max_iter=200, class_weight='balanced', solver='lbfgs')
    classifier.fit(scaler.fit_transform(x), y)
    training = {'dataset': 'williambrach/html-boilerplate-labeled', 'revision': None,
                'seed': 42, 'max_pages': max_pages, 'test_fraction': 0.2,
                'scikit-learn': version('scikit-learn'),
                'pages': [{'page_id': p['page_id'], 'source': p['source'],
                           'split': 'test' if p['page_id'] in test_ids else 'train',
                           'html_sha256': hashlib.sha256(p['html'].encode('utf-8')).hexdigest(),
                           'labeled_html_sha256': hashlib.sha256(p['labeled_html'].encode('utf-8')).hexdigest()}
                          for p in pages]}
    joblib.dump({'scaler': scaler, 'classifier': classifier, 'feature_dim': FEATURE_DIM,
                 'training': training}, model_path)
    print(f'Сохранена LR-модель: {model_path}; обучающих листьев: {len(y)}')


def analyze(html, model_path=DEFAULT_MODEL):
    """Возвращает исходный DOM и листья с метками контент/шаблон, сохраняя положение узлов."""
    if not Path(model_path).is_file():
        raise FileNotFoundError(f'Сначала обучите анализатор: python analyzer.py --train --model "{model_path}"')
    model = joblib.load(model_path)  # Только собственный локально обученный файл.
    if model['feature_dim'] != FEATURE_DIM:
        raise ValueError('Изменились DOM-признаки: нужно переобучить модель')
    soup = BeautifulSoup(html, 'lxml')
    leaves = extract_leaf_features(soup)
    if not leaves:
        return soup, []
    x = np.asarray([leaf.features for leaf in leaves])
    labels = model['classifier'].predict(model['scaler'].transform(x))
    return soup, [(leaf.text_node, int(label)) for leaf, label in zip(leaves, labels)]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--train', action='store_true')
    parser.add_argument('--max-pages', type=int, default=500)
    parser.add_argument('--model', type=Path, default=DEFAULT_MODEL)
    parser.add_argument('--url')
    args = parser.parse_args()
    if args.train:
        train(args.model, args.max_pages)
    if args.url:
        response = requests.get(args.url, timeout=30)
        response.raise_for_status()
        _, leaves = analyze(response.content, args.model)
        print('\n'.join(str(node).strip() for node, label in leaves if label == LABEL_CONTENT))
    if not args.train and not args.url:
        parser.error('Укажите --train или --url')
