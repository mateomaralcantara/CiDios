"""Contratos versionados: KnowledgePacket → ExperienceSpec → Renderer.

El KnowledgePacket contiene afirmaciones, evidencias, perspectivas, fechas y limitaciones verificadas.
El ExperienceSpec solo REFERENCIA afirmaciones del paquete (por id); nunca las reescribe.
Los esquemas JSON exportados viven en packages/contracts/.
"""
from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PACKET_VERSION = "1.5.0"
SPEC_VERSION = "1.0.0"


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DateInfo(_M):
    start: int | None = None
    end: int | None = None
    precision: str
    precision_label: str
    label: str


class Place(_M):
    name: str
    lat: float | None = None
    lon: float | None = None


class DocumentRef(_M):
    id: str
    title: str
    slug: str | None = None
    license_code: str
    review_status: str
    kind: str


class BibRef(_M):
    id: str
    slug: str
    authors: list[str]
    title: str
    container_title: str | None = None
    publisher: str | None = None
    year: int | None = None
    edition: str | None = None
    identifiers: dict[str, str] = {}
    identifier_check: str


class EvidenceItem(_M):
    id: str
    stance: Literal["supports", "challenges", "contextualizes", "qualifies"]
    fragment: str
    locator: str
    document: DocumentRef
    reference: BibRef | None = None
    verification: Literal["fragment_verified", "fragment_mismatch", "unverified", "reference_missing"]
    verification_notes: list[str] = []
    citation_key: int | None = None      # número de la referencia en la bibliografía del paquete
    tier: str | None = None              # procedencia de la fuente


class PerspectiveItem(_M):
    label: str
    tradition: str
    summary: str
    held_by: str = ""


class PacketClaim(_M):
    id: str
    slug: str
    statement: str
    statement_sha256: str
    asserted_by: str
    discipline: str
    category: str
    category_label: str
    is_event: bool
    date: DateInfo | None = None
    place: Place | None = None
    subject: str | None = None
    illustration_kind: str | None = None
    consensus_note: str = ""
    insufficient_evidence_note: str = ""
    future_research_note: str = ""
    review_status: str
    origin: Literal["curated", "llm_extracted"] = "curated"
    generated_by: dict = {}
    evidence: list[EvidenceItem]
    perspectives: list[PerspectiveItem] = []


class BibEntry(_M):
    key: int
    ref_id: str | None = None
    document_id: str | None = None
    authors: list[str] = []
    year: int | str | None = None
    title: str
    container_title: str | None = None
    publisher: str | None = None
    edition: str | None = None
    ref_type: str | None = None
    doi: str | None = None
    url: str | None = None
    tier: str
    tier_label: str
    identifier_check: str | None = None
    cited_by: int | None = None
    retracted: bool = False
    connector: str | None = None
    apa: str
    chicago: str


class AnswerPoint(_M):
    label: str = ""                      # de quién es la respuesta (vacío en la científica)
    datum: str = ""                      # el dato exacto; vacío si las fuentes no lo dan
    measures: str = ""                   # a qué se refiere el dato: «edad de los fósiles más antiguos de Homo sapiens»
    exact: bool = True                   # False: no es lo que se pregunta, sino lo más cercano que mide la ciencia
    explanation: str = ""
    certainty: Literal["high", "medium", "low", "none"] = "none"
    claim_ids: list[str] = []


class Answer(_M):
    """Respuesta directa a la pregunta. Cada punto se apoya en afirmaciones del paquete."""
    science: AnswerPoint
    others: list[AnswerPoint] = []
    text: str = ""                       # la respuesta contada de corrido, como la daría un buen profesor
    text_claim_ids: list[str] = []
    model: str | None = None             # None = elegida sin modelo de lenguaje


class CouncilMember(_M):
    code: str
    name: str                            # nombre propio del agente
    role: str
    claims: int = 0                      # afirmaciones del paquete que propuso
    found: int = 0                       # las que halló antes de unificar repetidas y verificar


class CouncilPoint(_M):
    text: str
    claim_ids: list[str] = []
    kind: str = ""                       # en las objeciones y tensiones, de qué clase es
    author: str = ""                     # código del agente que lo dice


class Council(_M):
    """Deliberación de los especialistas. Es un análisis hecho por IA sobre afirmaciones verificadas, no una fuente."""
    members: list[CouncilMember] = []
    views: list[CouncilPoint] = []       # qué aporta cada especialista, apoyado solo en sus afirmaciones
    agreements: list[CouncilPoint] = []
    tensions: list[CouncilPoint] = []
    objections: list[CouncilPoint] = []
    defenses: list[CouncilPoint] = []    # «kind» nombra la postura minoritaria que se defiende
    conclusion: CouncilPoint | None = None
    balance: dict = {}                   # medido por el sistema, sin IA
    model: str | None = None


class Story(_M):
    title: str
    paragraphs: list[CouncilPoint]


class GraphNode(_M):
    id: str
    kind: Literal["lugar", "nombre"]
    claim_ids: list[str]


class GraphEdge(_M):
    a: str
    b: str
    claim_ids: list[str]


class AtlasPlace(_M):
    name: str
    lat: float
    lon: float
    claim_ids: list[str]


class GameItem(_M):
    text: str
    claim_id: str
    answer: str


class Game(_M):
    id: str
    title: str
    instructions: str
    options: list[str]
    items: list[GameItem]


class FreeImage(_M):
    """Fotografía de archivo con licencia libre: ambienta, no prueba nada."""
    url: str
    page_url: str
    title: str
    author: str
    license: str
    license_url: str = ""
    subject: str
    claim_ids: list[str]


class Scene(_M):
    text: str
    claim_ids: list[str] = []


class PersonRecord(_M):
    """Ficha pública de Wikidata (CC0). No es un hecho comprobado de la investigación."""
    who: str = ""
    born: str = ""
    died: str = ""
    url: str
    article: str = ""


class Person(_M):
    name: str
    who: str = ""
    text: str = ""
    claim_ids: list[str]
    record: PersonRecord | None = None


class Review(_M):
    verdict: str
    headline: CouncilPoint | None = None
    missing: list[str] = []
    by_ai: bool = False


class Studio(_M):
    """Lo que el taller hace con los hechos verificados. Todo remite a afirmaciones del paquete."""
    story: Story | None = None
    nodes: list[GraphNode] = []
    edges: list[GraphEdge] = []
    atlas: list[AtlasPlace] = []
    games: list[Game] = []
    images: list[FreeImage] = []
    people: list[Person] = []
    narration: list[Scene] = []
    language: dict = {}                  # lectura fácil, inglés y nivel de lectura del texto final
    review: Review | None = None


class KnowledgePacket(_M):
    packet_version: str = PACKET_VERSION
    run_id: str
    question: str
    topic: str | None
    generated_at: str
    answer: Answer | None = None
    council: Council | None = None
    studio: Studio | None = None
    claims: list[PacketClaim]
    excluded_claims: list[dict] = []
    uncertainties: list[str] = []
    limitations: list[str] = []
    coverage: dict = {}
    bibliography: list[BibEntry] = []
    bibliography_metrics: dict = {}
    dimensions: dict = {}                # resumen de las 3 dimensiones de búsqueda
    sha256: str = ""


def canonical_sha256(obj: object) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def packet_hash(packet: KnowledgePacket) -> str:
    data = packet.model_dump(exclude={"sha256"})
    if data["answer"] is None:           # los paquetes anteriores a la versión 1.2 conservan su hash
        del data["answer"]
    elif not data["answer"]["text"]:     # ídem con los anteriores a la 1.5
        del data["answer"]["text"], data["answer"]["text_claim_ids"]
    if data["council"] is None:          # ídem con los anteriores a la 1.3
        del data["council"]
    elif not data["council"]["defenses"]:
        del data["council"]["defenses"]
    if data["studio"] is None:           # ídem con los anteriores a la 1.4
        del data["studio"]
    elif not data["studio"]["people"]:
        del data["studio"]["people"]
    return canonical_sha256(data)


# ---------------------------------------------------------------- ExperienceSpec
class Provenance(_M):
    creator: str
    kind: Literal["schematic_illustration", "photograph", "facsimile", "map", "reconstruction"]
    license: str
    is_reconstruction: bool
    notice: str
    source_url: str | None = None


class Illustration(_M):
    kind: str
    alt: str
    provenance: Provenance


class TimelineEvent(_M):
    claim_id: str
    title: str
    sort_key: float
    date_label: str
    precision: str
    stage_id: str
    narration: str  # debe coincidir literalmente con la afirmación del paquete
    illustration: Illustration
    place_name: str | None = None


class Question(_M):
    id: str
    claim_id: str
    kind: Literal["dating", "place", "epistemic_category", "evidence"]
    prompt: str
    options: list[str] = Field(min_length=2)
    correct_index: int
    explanation: str


class Mission(_M):
    id: str
    title: str
    objective: str
    questions: list[Question] = Field(min_length=1)
    pass_threshold: float = 0.5


class Stage(_M):
    id: str
    index: int
    title: str
    range_label: str
    intro: str
    event_claim_ids: list[str]
    mission: Mission | None = None


class MapPoint(_M):
    name: str
    lat: float
    lon: float
    claim_ids: list[str]


class MapSpec(_M):
    kind: Literal["schematic"] = "schematic"
    notice: str
    bounds: dict[str, float]
    points: list[MapPoint]


class ArticleSection(_M):
    heading: str
    intro: str = ""
    claim_ids: list[str]


class ExperienceSpec(_M):
    spec_version: str = SPEC_VERSION
    modality: Literal["article", "comparison_matrix", "timeline", "gamified_timeline"]
    title: str
    language: str = "es"
    packet_sha256: str
    gamified: bool = False
    academic_mode_available: bool = True
    narration: dict = {}
    stages: list[Stage] = []
    events: list[TimelineEvent] = []
    map: MapSpec | None = None
    sections: list[ArticleSection] = []
    notices: list[str] = []
