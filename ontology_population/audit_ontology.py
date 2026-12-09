"""Сводка структуры онтологии."""
import argparse
import json
from pathlib import Path
import sys

if __package__ in {None, ''}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ontology_population.rdf.repository import OntologyRepository


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ontology', type=Path, required=True)
    parser.add_argument('--out', type=Path, help='Необязательный путь к новому JSON-файлу')
    args = parser.parse_args()
    repository = OntologyRepository(args.ontology)
    report = json.dumps(repository.audit(), ensure_ascii=False, indent=2)
    if args.out:
        repository.check_output(args.out)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report + '\n', encoding='utf-8')
    print(report)


if __name__ == '__main__':
    main()
