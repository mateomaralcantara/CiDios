"""Las bibliotecas que abre Puente: DOAJ (revistas de acceso abierto), HAL (humanidades y ciencias, Francia), DataCite (tesis, informes y
repositorios) y Wikisource (textos clásicos en español)."""
from __future__ import annotations

import re
from typing import Any

from ..net import patient_get
from .base import Author, Candidate, Connector, clean_doi, strip_markup


def _year(raw: Any) -> int | None:
    m = re.match(r"\d{4}", str(raw or ""))
    return int(m[0]) if m else None


def _first(raw: Any) -> Any:
    return (raw[0] if raw else None) if isinstance(raw, list) else raw


class DoajConnector(Connector):
    name = "doaj"

    def _search(self, query: str, limit: int) -> list[Candidate]:
        # La consulta va en la ruta: hay que quitar lo que su buscador entiende como operadores
        r = self.client().get("https://doaj.org/api/search/articles/" + re.sub(r"[^\w\s-]", " ", query).strip(), params={"pageSize": limit})
        r.raise_for_status()
        data = r.json()
        self.last_total = data.get("total")
        return [self._candidate(x) for x in data["results"]]

    @staticmethod
    def _candidate(x: dict[str, Any]) -> Candidate:
        b = x["bibjson"]
        journal = b.get("journal") or {}
        doi = clean_doi(next((i.get("id") for i in b.get("identifier") or [] if (i.get("type") or "").lower() == "doi"), None))
        return Candidate(source="doaj", title=strip_markup(b.get("title")) or "", year=_year(b.get("year")), abstract=strip_markup(b.get("abstract")),
                         authors=[Author(name=a.get("name") or "", institution=a.get("affiliation")) for a in b.get("author") or []],
                         doi=doi, url=f"https://doaj.org/article/{x['id']}", venue=journal.get("title"), venue_type="journal", work_type="article",
                         language=(_first(journal.get("language")) or "").lower()[:2] or None, is_oa=True,
                         tier="peer_reviewed", raw_id=x["id"])        # DOAJ solo admite revistas con revisión por pares


class HalConnector(Connector):
    name = "hal"
    FIELDS = "halId_s,title_s,abstract_s,authFullName_s,producedDateY_i,doiId_s,uri_s,journalTitle_s,docType_s,language_s"

    def _search(self, query: str, limit: int) -> list[Candidate]:
        r = self.client().get("https://api.archives-ouvertes.fr/search/", params={"q": re.sub(r"[^\w\s-]", " ", query).strip(), "rows": limit, "wt": "json",
                                                                                 "fq": "abstract_s:[* TO *]", "fl": self.FIELDS})
        r.raise_for_status()
        found = r.json()["response"]
        self.last_total = found.get("numFound")
        kinds = {"ART": "article", "OUV": "book", "COUV": "book-chapter", "THESE": "thesis"}
        # HAL no dice si un artículo pasó revisión por pares: se declara «publicado»
        return [Candidate(source="hal", title=strip_markup(_first(d.get("title_s"))) or "", authors=[Author(name=n) for n in d.get("authFullName_s") or []],
                          year=d.get("producedDateY_i"), abstract=strip_markup(_first(d.get("abstract_s"))), doi=clean_doi(d.get("doiId_s")), url=d.get("uri_s"),
                          venue=d.get("journalTitle_s"), venue_type="journal" if d.get("docType_s") == "ART" else "repository",
                          work_type=kinds.get(d.get("docType_s"), "other"), language=_first(d.get("language_s")), is_oa=True,
                          tier="published" if d.get("docType_s") in kinds else "preprint", raw_id=d.get("halId_s")) for d in found["docs"]]


class DataCiteConnector(Connector):
    name = "datacite"

    def _search(self, query: str, limit: int) -> list[Candidate]:
        # Sin este filtro entran borradores sueltos que cualquiera sube, a veces con varias versiones repetidas
        words = re.sub(r"[^\w\s-]", " ", query).strip()
        kinds = "types.resourceTypeGeneral:(Dissertation OR Book OR BookChapter OR JournalArticle OR Report)"
        r = self.client().get("https://api.datacite.org/dois", params={"query": f"({words}) AND {kinds}", "page[size]": limit})
        r.raise_for_status()
        data = r.json()
        self.last_total = (data.get("meta") or {}).get("total")
        found = [self._candidate(x) for x in data["data"]]
        return list({c.title.lower(): c for c in reversed(found)}.values())[::-1]      # cada versión tiene su DOI: se queda la primera

    @staticmethod
    def _candidate(x: dict[str, Any]) -> Candidate:
        a = x["attributes"]
        kind = ((a.get("types") or {}).get("resourceTypeGeneral") or "").lower()
        publisher = a.get("publisher")
        publisher = publisher.get("name") if isinstance(publisher, dict) else publisher
        anyone = re.search(r"zenodo|figshare|osf|open science framework", publisher or "", re.I)       # allí publica quien quiera
        abstract = next((d.get("description") for d in a.get("descriptions") or [] if d.get("descriptionType") == "Abstract"), None)
        return Candidate(source="datacite", title=strip_markup((_first(a.get("titles")) or {}).get("title")) or "", year=a.get("publicationYear"),
                         authors=[Author(name=c.get("name") or "") for c in a.get("creators") or []], abstract=strip_markup(abstract), doi=clean_doi(a.get("doi")),
                         url=a.get("url"), venue=publisher, venue_type="repository",
                         work_type={"journalarticle": "article", "book": "book", "bookchapter": "book-chapter", "dissertation": "thesis"}.get(kind, "other"),
                         language=(a.get("language") or "")[:2] or None,
                         tier="preprint" if anyone or kind not in ("journalarticle", "book", "bookchapter", "dissertation") else "published", raw_id=a.get("doi"))


class WikisourceConnector(Connector):
    """Obras clásicas en español. Se usa el comienzo de cada texto; el autor consta en la propia página."""
    name = "wikisource"
    SITE = "https://es.wikisource.org"

    def _search(self, query: str, limit: int) -> list[Candidate]:
        r = patient_get(self.client(), f"{self.SITE}/w/api.php", {
            "action": "query", "format": "json", "generator": "search", "gsrsearch": query, "gsrnamespace": 0, "gsrlimit": min(limit, 20),
            "prop": "extracts|info", "explaintext": 1, "exchars": 1200, "exlimit": 20, "inprop": "url"})
        r.raise_for_status()
        pages = sorted(((r.json().get("query") or {}).get("pages") or {}).values(), key=lambda p: p.get("index", 99))
        return [Candidate(source="wikisource", title=p["title"], authors=[], year=None, abstract=strip_markup(p.get("extract")), url=p.get("fullurl"),
                          venue="Wikisource", venue_type="digital_library", work_type="book", language="es", is_oa=True, tier="published",
                          raw_id=str(p["pageid"])) for p in pages]
