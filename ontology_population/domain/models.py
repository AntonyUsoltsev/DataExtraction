"""Данные страницы и извлечённые сведения."""
from dataclasses import dataclass, field


@dataclass
class ContentBlock:
    section: str
    text: str
    is_paragraph: bool
    selector: str = ''


@dataclass
class FieldEvidence:
    value: str | int
    block: ContentBlock
    start: int
    end: int
    origin: str = 'html'

    def __post_init__(self):
        if not 0 <= self.start < self.end <= len(self.block.text):
            raise ValueError('Фрагмент источника выходит за границы текста блока')

    @property
    def quote(self) -> str:
        return self.block.text[self.start:self.end]


@dataclass
class AnalyzedPage:
    url: str
    kind: str
    title: str
    blocks: list[ContentBlock]
    title_block: ContentBlock | None = None
    html: str | bytes = b''
    html_sha256: str = ''
    content_selector: str = ''
    resource_context: dict[str, str] = field(default_factory=dict)


@dataclass
class ResourceFacts:
    url: str
    kind: str
    name: str
    description: str | None = None
    parameters: int | None = None
    languages: list[str] = field(default_factory=list)
    licenses: list[str] = field(default_factory=list)
    tasks: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    evidence: dict[str, list[FieldEvidence]] = field(default_factory=dict)
    source_sha256: str = ''
    dataset_size: str | None = None

    def add_evidence(self, name: str, value: str | int, block: ContentBlock,
                     start: int = 0, end: int | None = None, origin: str = 'html') -> None:
        evidence = FieldEvidence(value, block, start, len(block.text) if end is None else end, origin)
        items = self.evidence.setdefault(name, [])
        if evidence not in items:
            items.append(evidence)

    def values(self) -> dict[str, object]:
        """Найденные предметные поля."""
        values = {'name': self.name, 'url': self.url}
        for name in ('description', 'parameters', 'dataset_size', 'languages', 'licenses', 'tasks'):
            value = getattr(self, name)
            if value is not None and value != []:
                values[name] = value
        return values
