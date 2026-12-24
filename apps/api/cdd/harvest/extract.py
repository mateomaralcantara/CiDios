"""Del archivo descargado al texto: cuerpo principal con sus secciones, licencia declarada y enlaces."""
from __future__ import annotations

import io
import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urlsplit

from .fetch import Page, canonical

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
DROP = {"script", "style", "nav", "aside", "form", "noscript", "template", "svg", "button", "iframe", "select", "footer", "math", "figure", "sup", "audio", "video", "canvas"}
BLOCK = {"p", "div", "section", "article", "main", "li", "ul", "ol", "dl", "dd", "dt", "blockquote", "pre", "table", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6",
         "header", "br", "hr", "body", "center", "address"}
CONTAINER = {"div", "section", "article", "main", "table", "tbody", "tr", "td", "center"}
HEADINGS = {"h1", "h2", "h3", "h4"}
# Partes de la página que no son la obra. Se comparan nombres de clase enteros, no trozos
NOISE = re.compile(r"(?:^|[\s_-])(?:nav|navbar|navbox|menu|sidebar|comments?|share|social|cookies?|breadcrumbs?|footer|adverts?|ads?|promo|related|newsletter|noprint|"
                   r"editsection|headertemplate|footertemplate|catlinks|toc|noexport|pagenum|references|printfooter|jump-link|skip-link|metadata)(?:$|[\s_-])", re.I)
CHAPTER = re.compile(r"(cap[ií]tulo|libro|chapter|book|art[ií]culo|cuesti[oó]n|secci[oó]n|salmo)\s+([ivxlcdm]+|\d+|primer[oa]|[uú]nico|segund[oa]|tercer[oa])\s*(?:[.:—–-]|$)", re.I)
MAX_DEPTH = 300
PARAGRAPH = 800


@dataclass
class Node:
    tag: str
    attrs: dict[str, str]
    parent: Node | None = None
    items: list[Node | str] = field(default_factory=list)


@dataclass
class Text:
    title: str = ""
    body: str = ""
    language: str = ""
    author: str = ""
    license_url: str = ""
    links: list[str] = field(default_factory=list)
    forbids_use: bool = False           # la página pide no ser indexada ni usada por máquinas
    needs_browser: bool = False


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = self.at = Node("root", {})
        self.depth = 0
        self.all: list[Node] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("p", "li", "tr", "td", "dd", "dt") and self.at.tag == tag:       # etiquetas que se dejan sin cerrar
            self.handle_endtag(tag)
        node = Node(tag, {k: v or "" for k, v in attrs}, self.at)
        self.at.items.append(node)
        self.all.append(node)
        if tag not in VOID and self.depth < MAX_DEPTH:
            self.at, self.depth = node, self.depth + 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        node, up = self.at, 0
        while node.parent and node.tag != tag:
            node, up = node.parent, up + 1
        if node.parent:
            self.at, self.depth = node.parent, self.depth - up - 1

    def handle_data(self, data: str) -> None:
        self.at.items.append(data)


def _hidden(n: Node) -> bool:
    style = n.attrs.get("style", "").replace(" ", "").lower()
    return "hidden" in n.attrs or n.attrs.get("aria-hidden") == "true" or "display:none" in style or "visibility:hidden" in style or "font-size:0" in style


def _noise(n: Node) -> bool:
    return n.tag in DROP or _hidden(n) or n.attrs.get("role") in ("navigation", "banner", "contentinfo", "search") \
        or (n.tag not in ("body", "html", "main", "article") and bool(NOISE.search(f"{n.attrs.get('class', '')} {n.attrs.get('id', '')}")))


def _render(node: Node) -> list[str]:
    """Párrafos en orden; los títulos llevan ``## ``."""
    out: list[str] = []
    line: list[str] = []
    linked: list[str] = []

    def flush(prefix: str = "") -> None:
        text = re.sub(r"\s+", " ", "".join(line)).strip()
        inside = len(re.sub(r"\s+", " ", "".join(linked)).strip())
        line.clear()
        linked.clear()
        # Un renglón corto que solo es un enlace pertenece a un índice o a un botón, no a la obra
        if text and (prefix or len(text) > 300 or inside < 0.8 * len(text)):
            out.append(prefix + (text if prefix else re.sub(r"^#+\s*", "", text)))      # un «#» del texto no debe pasar por título

    def walk(n: Node, link: bool = False) -> None:
        for x in n.items:
            if isinstance(x, str):
                line.append(x)
                if link:
                    linked.append(x)
            elif not _noise(x):
                block = x.tag in BLOCK
                if block:
                    flush()
                walk(x, link or x.tag == "a" and "href" in x.attrs)
                if block:
                    flush("## " if x.tag in HEADINGS else "")
    walk(node)
    flush()
    return out


def _weight(blocks: list[str]) -> int:
    return sum(len(b) for b in blocks if len(b) > 60)


def _main(tree: _Tree) -> list[str]:
    marked = [n for n in tree.all if n.attrs.get("id") in ("mw-content-text", "bodyContent", "main-content", "content") or n.tag in ("article", "main") or n.attrs.get("role") == "main"]
    body = next((n for n in tree.all if n.tag == "body"), tree.root)
    whole = _render(body)
    best = max((_render(n) for n in marked[:20]), key=_weight, default=[])
    if _weight(best) >= 0.4 * _weight(whole):
        return best
    # Sin marcas: el bloque más pequeño que contiene casi todo el texto largo
    node, blocks = body, whole
    for _ in range(25):
        children = [(c, _render(c)) for c in node.items if isinstance(c, Node) and c.tag in CONTAINER and not _noise(c)]
        step = max(children, key=lambda x: _weight(x[1]), default=None)
        if not step or _weight(step[1]) < 0.8 * _weight(whole) or not _weight(whole):
            return blocks
        node, blocks = step
    return blocks


def _chapter(block: str) -> str:
    """En muchas ediciones digitales el título del capítulo es un párrafo más: reconocerlo permite citar por capítulo."""
    return f"## {block}" if len(block) < 260 and CHAPTER.match(block) else block


def split_long(text: str) -> list[str]:
    """Parte los párrafos muy largos por frases, para que cada cita tenga su fragmento."""
    if len(text) <= PARAGRAPH:
        return [text]
    out, line = [], ""
    for sentence in re.split(r"(?<=[.!?;:])\s+", text):
        while len(sentence) > PARAGRAPH:
            cut = sentence.rfind(" ", 0, PARAGRAPH)
            cut = cut if cut > 0 else PARAGRAPH
            out, line, sentence = [*out, *([line] if line else []), sentence[:cut]], "", sentence[cut:].strip()
        if line and len(line) + len(sentence) > PARAGRAPH:
            out, line = [*out, line], ""
        line = f"{line} {sentence}".strip()
    return [*out, line] if line else out


def _json_license(raw: str) -> str:
    try:
        data = json.loads(raw)
    except ValueError:
        return ""
    for item in (data if isinstance(data, list) else [data])[:10]:
        value = item.get("license") if isinstance(item, dict) else None
        if isinstance(value, dict):
            value = value.get("url") or value.get("@id")
        if isinstance(value, str):
            return value
    return ""


def html(page: Page) -> Text:
    tree = _Tree()
    tree.feed(page.text())
    tree.close()
    out = Text()
    meta: dict[str, str] = {}
    base = page.url
    for n in tree.all:
        rel = n.attrs.get("rel", "").lower().split()
        if n.tag == "meta":
            meta.setdefault((n.attrs.get("name") or n.attrs.get("property") or "").lower(), n.attrs.get("content", ""))
        elif n.tag == "html":
            out.language = n.attrs.get("lang", "")[:2].lower()
        elif n.tag == "title" and not out.title:
            out.title = re.sub(r"\s+", " ", "".join(x for x in n.items if isinstance(x, str))).strip()
        elif n.tag == "base" and n.attrs.get("href"):
            base = canonical(n.attrs["href"], page.url) or page.url
        elif n.tag == "script" and n.attrs.get("type") == "application/ld+json" and not out.license_url:
            out.license_url = _json_license("".join(x for x in n.items if isinstance(x, str)))
        if n.tag in ("link", "a") and "license" in rel and n.attrs.get("href"):
            out.license_url = n.attrs["href"]
    robots = f"{meta.get('robots', '')},{meta.get('cienciaydios', '')},{page.headers.get('x-robots-tag', '')}".lower()
    flags = {x.strip() for x in robots.split(",")}
    reserved = page.headers.get("tdm-reservation") == "1" or meta.get("tdm-reservation") == "1"
    out.forbids_use = bool(flags & {"noindex", "none", "noai"}) or reserved
    if not flags & {"nofollow", "none"}:
        out.links = list(dict.fromkeys(u for n in tree.all if n.tag == "a" and n.attrs.get("href") and "nofollow" not in n.attrs.get("rel", "").lower()
                                       and (u := canonical(n.attrs["href"], base))))
    out.license_url = out.license_url or next((meta[k] for k in ("dcterms.license", "dc.rights", "dcterms.rights", "license") if meta.get(k)), "")
    out.author = (meta.get("citation_author") or meta.get("dc.creator") or meta.get("author") or "")[:200]
    out.title = meta.get("citation_title") or meta.get("og:title") or out.title
    out.body = "\n\n".join(p for b in map(_chapter, _main(tree)) for p in ([b] if b.startswith("## ") else split_long(b)))
    site = meta.get("og:site_name") or urlsplit(page.url).hostname or ""
    head, _, tail = out.title.rpartition(" - ")
    if head and re.sub(r"\W", "", tail.split(",")[0]).lower() in re.sub(r"\W", "", site).lower():        # «Libro I - Wikisource» → «Libro I»
        out.title = head
    out.needs_browser = len(out.body) < 200 and len(out.links) < 10 and sum(n.tag == "script" for n in tree.all) > 2
    return out


def pdf(page: Page) -> Text:
    try:
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError
    except ImportError as e:
        raise ValueError("Falta el lector de PDF: pip install pypdf") from e
    try:
        reader = PdfReader(io.BytesIO(page.body))
        if reader.is_encrypted and not reader.decrypt(""):
            raise ValueError("El PDF está protegido")
        parts = []
        for i, sheet in enumerate(reader.pages[:1500], 1):
            text = re.sub(r"-\n(?=[a-záéíóúñü])", "", sheet.extract_text() or "")       # palabras partidas al final de línea
            text = re.sub(r"(?<!\n)\n(?!\n)", " ", text).strip()
            if text:
                parts += [f"## Página {i}", *(s for b in re.split(r"\n\s*\n", text) for s in split_long(re.sub(r"\s+", " ", b).strip()) if s)]
        info = reader.metadata
        return Text(title=str((info and info.title) or ""), author=str((info and info.author) or "")[:200], body="\n\n".join(parts))
    except (PyPdfError, RecursionError, KeyError, TypeError, AttributeError, OSError) as e:
        raise ValueError("El PDF está dañado o no se puede leer") from e


def plain(page: Page) -> Text:
    blocks = (re.sub(r"\s+", " ", b).strip() for b in re.split(r"\n\s*\n", page.text().replace("\r\n", "\n")))
    return Text(body="\n\n".join(s for b in blocks if b for s in split_long(b)))


def read(page: Page) -> Text:
    """ValueError si el formato no se admite o está dañado."""
    if page.kind in ("text/html", "application/xhtml+xml"):
        text = html(page)
    elif page.kind == "application/pdf" or page.body[:5] == b"%PDF-":
        text = pdf(page)
    elif page.kind == "text/plain":
        text = plain(page)
    else:
        raise ValueError(f"Formato que no se lee: {page.kind or 'desconocido'}")
    text.title = re.sub(r"\s+", " ", text.title).strip()[:300] or canonical(page.url).rsplit("/", 1)[-1][:300] or page.url      # type: ignore[union-attr]
    text.body = text.body.replace("\x00", "")
    return text


def license_of(url: str) -> tuple[str, str] | None:
    """(código, nombre) si es una licencia abierta conocida."""
    m = re.search(r"creativecommons\.org/(licenses|publicdomain)/([a-z-]+)(?:/(\d\.\d))?", url.lower())
    if not m:
        return None
    if m[1] == "publicdomain":
        return ("CC0-1.0", "Creative Commons CC0 1.0") if m[2] == "zero" else ("PUBLIC-DOMAIN", "Dominio público")
    if not re.fullmatch(r"by(-nc)?(-sa|-nd)?", m[2]):
        return None
    version = m[3] or "4.0"
    return f"CC-{m[2].upper()}-{version}", f"Creative Commons {m[2].upper()} {version}"
