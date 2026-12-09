import hashlib
from pathlib import Path

from ..domain.models import ResourceFacts

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS, XSD

BASE = Namespace('http://www.iis.nsk.su/AI_Lab/INIR_BaseOntology#')
ML = Namespace('http://www.iis.nsk.su/AI_Lab/ML_Ontology#')
LANGUAGES = {'en': BASE['английский'], 'ru': BASE['русский']}


def resource_properties(kind):
    dataset = kind == 'dataset'
    return {'name': BASE['Thing_Название'], 'description': BASE['Thing_Описание'],
            'url': BASE['НаборДанных_URL'] if dataset else ML['МодельОбучения_URL'],
            'parameters': ML['МодельОбучения_КоличествоПараметров'],
            'dataset_size': BASE['НаборДанных_Размер'],
            'languages': ML['НаборДанных_Язык'], 'licenses': BASE['НаборДанных_Лицензия'],
            'tasks': ML['созданДля_НаборДанных_Задача'] if dataset else ML['решает_МодельМО_Задача']}


class OntologyRepository:
    """Читает TTL, предоставляет схему и справочники, сопоставляет факты с RDF и сохраняет граф."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.graph = Graph().parse(data=self.path.read_bytes(), format='turtle')
        self.initial_size = len(self.graph)
        self.task_choices = self._task_choices()
        self.tasks = {label.casefold(): URIRef(choice['iri']) for choice in self.task_choices
                      for label in [choice['value'], *choice['labels'], *choice.get('aliases', [])]}

    def _task_choices(self) -> list[dict]:
        choices = []
        for subject in sorted(set(self.graph.subjects(RDF.type, OWL.NamedIndividual)), key=str):
            if not isinstance(subject, URIRef) or not self._has_type(subject, BASE['Задача']):
                continue
            labels = list(self.graph.objects(subject, RDFS.label))
            english = next((str(v) for v in labels if v.language == 'en'), None)
            if not labels:
                continue
            value = (english or str(labels[0])).casefold()
            choice = {'value': value, 'iri': str(subject), 'labels': sorted({str(v) for v in labels}),
                      'comments': [str(v) for v in self.graph.objects(subject, RDFS.comment)]}
            if subject == BASE['АвтоматическаяКлассификацияТекста']:
                choice['aliases'] = ['text classification']
                choice['evidence_patterns'] = [r'classif(?:y|ication)\s+(?:of\s+)?text', r'text classification']
            if subject == BASE['Классификация']:
                choice['evidence_patterns'] = [r'classif(?:y|ies|ied|ication)', r'классификац\w*']
            if subject == BASE['ГенерацияТекста']:
                choice['evidence_patterns'] = [r'generat(?:e|ing|ion)\s+(?:of\s+)?text']
            choices.append(choice)
        return choices

    def __len__(self) -> int:
        return len(self.graph)

    def check_output(self, path: str | Path) -> None:
        path = Path(path)
        if path.resolve() == self.path.resolve() or (path.exists() and path.samefile(self.path)):
            raise ValueError('Выходной файл совпадает с исходной онтологией; укажите другой путь')

    def save(self, path: str | Path) -> None:
        self.check_output(path)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.graph.serialize(destination=path, format='turtle')

    def resource_values(self, url: str, kind: str) -> dict:
        """Значения объекта для оценки результата записи, без раскрытия RDF наружу."""
        properties = resource_properties(kind)
        subjects = {s for s, value in self.graph.subject_objects(properties['url']) if str(value) == url}
        return {field: [v.toPython() if isinstance(v, Literal) else str(v)
                        for subject in subjects for v in self.graph.objects(subject, predicate)]
                for field, predicate in properties.items()}

    def _has_type(self, subject: URIRef, expected: URIRef) -> bool:
        return any(expected in self.graph.transitive_objects(cls, RDFS.subClassOf)
                   for cls in self.graph.objects(subject, RDF.type))

    def clear_resource_facts(self, url: str, kind: str) -> None:
        """Убирает из графа в памяти прежние целевые факты для независимой оценки записи."""
        properties = resource_properties(kind)
        subjects = {s for s, value in self.graph.subject_objects(properties['url']) if str(value) == url}
        for subject in subjects:
            for field, predicate in properties.items():
                if field not in {'name', 'url'}:
                    self.graph.remove((subject, predicate, None))

    def extraction_schema(self, kind: str) -> list[dict]:
        """Подмножество свойств, для которых реализована проверка и запись."""
        if kind not in {'model', 'dataset'}:
            return []
        hints = {
            'description': 'Copy a concise descriptive passage about this resource verbatim. Do not summarize.',
            'parameters': 'Total parameter count of THIS model, not active parameters or a referenced base model. Return an integer.',
            'dataset_size': 'Number of records/examples or volume with units. Exclude feature/column counts and file previews. Copy the quantity with units. Include version or split in scope if stated; quote must include scope. Never merge sizes from different versions or splits.',
            'languages': 'Languages of the dataset content. Return en for English or ru for Russian, one fact per language.',
            'licenses': 'License of THIS dataset, normalized to its identifier, one fact per license.',
            'tasks': 'Choose only from choices by value. Prefer the most specific supported task justified by the source. Do not select text classification unless the classified objects are texts. Benchmark names, scores, reasoning effort and machine learning itself are not tasks. Omit if no exact supported choice.'}
        fields = ['description', 'dataset_size', 'languages', 'licenses', 'tasks'] if kind == 'dataset' else ['description', 'parameters', 'tasks']
        properties = resource_properties(kind)
        result = []
        for field in fields:
            prop = properties[field]
            prop_kind = OWL.ObjectProperty if field in {'languages', 'tasks'} else OWL.DatatypeProperty
            if (prop, RDF.type, prop_kind) not in self.graph:
                raise ValueError(f'Свойство отсутствует в схеме: {prop}')
            item = {'field': field, 'iri': str(prop), 'property_type': 'object' if prop_kind == OWL.ObjectProperty else 'data',
                    'labels': [str(v) for v in self.graph.objects(prop, RDFS.label)],
                    'comments': [str(v) for v in self.graph.objects(prop, RDFS.comment)],
                    'range': [str(v) for v in self.graph.objects(prop, RDFS.range)],
                    'value_type': 'integer' if field == 'parameters' else 'string',
                    'instruction': hints[field]}
            if field == 'languages':
                item['allowed_values'] = list(LANGUAGES)
            if field == 'tasks':
                item['choices'] = self.task_choices
                item['allowed_values'] = [c['value'] for c in self.task_choices]
            result.append(item)
        return result

    def add_resource(self, facts: ResourceFacts) -> list[str]:
        """Добавляет сведения о ресурсе и возвращает предупреждения."""
        if facts.kind not in {'model', 'dataset'} or not facts.name.strip() or not facts.url:
            raise ValueError('Нужны вид ресурса, название и URL')
        dataset = facts.kind == 'dataset'
        if dataset and facts.parameters is not None:
            raise ValueError('Число параметров относится к модели, не к датасету')
        if not dataset and (facts.languages or facts.licenses or facts.dataset_size is not None):
            raise ValueError('Свойства языка и лицензии датасета нельзя применять к модели')
        url_property = BASE['НаборДанных_URL'] if dataset else ML['МодельОбучения_URL']
        target_class = BASE['НаборДанных'] if dataset else BASE['МодельOбучения']
        properties = resource_properties(facts.kind)
        values = facts.values()
        for field in values:
            prop = properties[field]
            kind = OWL.ObjectProperty if field in {'languages', 'tasks'} else OWL.DatatypeProperty
            if (prop, RDF.type, kind) not in self.graph:
                raise ValueError(f'Свойство не найдено или имеет другой тип: {prop}')
        matches = {subject for subject, value in self.graph.subject_objects(url_property) if str(value) == facts.url}
        if len(matches) > 1:
            raise ValueError('URL соответствует нескольким объектам онтологии')
        subject = next(iter(matches)) if matches else URIRef('urn:master-practice:page:' + hashlib.sha256(facts.url.encode()).hexdigest())
        if matches and not self._has_type(subject, target_class):
            raise ValueError('Существующий объект имеет несовместимый тип')

        # Сначала готовим изменения; при ошибке в фактах граф остаётся прежним.
        additions = Graph()
        warnings = []
        additions.add((subject, RDF.type, target_class))
        additions.add((subject, RDF.type, OWL.NamedIndividual))
        if not list(self.graph.objects(subject, RDFS.label)):
            additions.add((subject, RDFS.label, Literal(facts.name)))
        additions.add((subject, RDFS.seeAlso, URIRef(facts.url)))
        for field, value in values.items():
            prop = properties[field]
            if field in {'languages', 'tasks'}:
                dictionary = LANGUAGES if field == 'languages' else self.tasks
                expected = BASE['Язык'] if field == 'languages' else BASE['Задача']
                for key in value:
                    if key not in dictionary:
                        warnings.append(f'Нет точного соответствия в онтологическом словаре: {field} = {key}; не внесено')
                        continue
                    target = dictionary[key]
                    if not self._has_type(target, expected):
                        raise ValueError(f'Справочное значение не соответствует типу онтологии: {target}')
                    additions.add((subject, prop, target))
                continue
            if field == 'licenses':
                for license_id in value:
                    additions.add((subject, prop, Literal(license_id)))
                continue
            if field == 'parameters':
                if type(value) is not int or not 0 <= value < 2**31:
                    warnings.append('Число параметров не помещается в xsd:int и не внесено')
                    continue
                existing = list(self.graph.objects(subject, prop))
                if existing:
                    if any(v.toPython() != value for v in existing):
                        warnings.append('Число параметров конфликтует с онтологией, новое значение не внесено')
                    continue
            datatype = XSD.anyURI if field == 'url' else XSD.int if field == 'parameters' else None
            additions.add((subject, prop, Literal(value, datatype=datatype)))
        self.graph += additions
        return warnings

    def audit(self) -> dict:
        """Сводка классов, свойств и экземпляров целевых классов."""
        kinds = {'classes': OWL.Class, 'object_properties': OWL.ObjectProperty,
                 'datatype_properties': OWL.DatatypeProperty, 'individuals': OWL.NamedIndividual}
        counts = {
            name: sum(isinstance(node, URIRef) for node in set(self.graph.subjects(RDF.type, kind)))
            for name, kind in kinds.items()
        }
        instances = {}
        for name, root in [('models', BASE['МодельOбучения']), ('datasets', BASE['НаборДанных'])]:
            classes = self.graph.transitive_subjects(RDFS.subClassOf, root)
            subjects = {subject for cls in classes for subject in self.graph.subjects(RDF.type, cls)
                        if isinstance(subject, URIRef)}
            instances[name] = len(subjects)
        return {'source': str(self.path), 'triples': len(self.graph), 'counts': counts, 'instances': instances}
