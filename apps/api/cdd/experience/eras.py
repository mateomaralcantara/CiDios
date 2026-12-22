"""Épocas de las líneas de tiempo. Las del área bíblica son propias; el resto usa una escala universal."""
from __future__ import annotations

from typing import NamedTuple


class Era(NamedTuple):
    id: str
    title: str
    lo: int
    hi: int
    range_label: str
    intro: str


UNIVERSAL: list[Era] = [
    Era("cosmos", "El origen del universo", -20_000_000_000, -4_600_000_001, "hace más de 4600 millones de años",
        "Los primeros instantes, la formación de los átomos, las estrellas y las galaxias, según las fuentes reunidas."),
    Era("tierra-vida", "La Tierra y la primera vida", -4_600_000_000, -541_000_001, "hace 4600 – 541 millones de años",
        "La formación del planeta y los indicios más antiguos de vida. Las dataciones tienen márgenes amplios."),
    Era("vida-compleja", "La vida compleja", -541_000_000, -7_000_001, "hace 541 – 7 millones de años",
        "La diversificación de los seres vivos y las grandes extinciones."),
    Era("origen-humano", "El origen humano", -7_000_000, -10_001, "hace 7 millones de años – 10 000 a. e. c.",
        "Homininos, primeras herramientas y las huellas más antiguas de pensamiento simbólico."),
    Era("civilizaciones", "Primeras civilizaciones", -10_000, -1_001, "10 000 – 1000 a. e. c.",
        "Agricultura, ciudades, escritura y los primeros textos y templos."),
    Era("antiguedad", "La Antigüedad", -1_000, 0, "1000 a. e. c. – cambio de era",
        "Pensadores, profetas y tradiciones que marcaron las preguntas posteriores."),
    Era("primeros-siglos", "Los primeros siglos", 1, 499, "s. I – V", "La Antigüedad tardía y la formación de nuevas tradiciones."),
    Era("edad-media", "La Edad Media", 500, 1499, "s. VI – XV", "Escuelas, traducciones y grandes síntesis."),
    Era("edad-moderna", "La Edad Moderna", 1500, 1799, "s. XVI – XVIII", "Reformas, revolución científica e Ilustración."),
    Era("siglo-xix", "El siglo XIX", 1800, 1899, "s. XIX", "Nuevas ciencias, nuevas críticas y nuevos métodos."),
    Era("siglo-xx-1", "1900 – 1949", 1900, 1949, "1900 – 1949", "Cambios de paradigma en la primera mitad del siglo XX."),
    Era("siglo-xx-2", "1950 – 1999", 1950, 1999, "1950 – 1999", "La investigación en la segunda mitad del siglo XX."),
    Era("siglo-xxi", "El siglo XXI", 2000, 2100, "2000 – hoy", "Los resultados y debates más recientes."),
]

BIBLE: list[Era] = [
    Era("antiguedad", "Antigüedad: los primeros testimonios", -10_000, 0, "hasta el s. I a. e. c.",
        "Antes de los códices: amuletos, papiros y rollos. Aquí verás qué se conserva y qué se discute de su datación."),
    Era("papiros-codices", "Papiros y grandes códices", 1, 499, "s. I – V e. c.",
        "Los textos cristianos se copian en códices de papiro y luego de pergamino. La datación paleográfica tiene márgenes amplios."),
    Era("edad-media", "Masoretas, Vulgata y Edad Media", 500, 1399, "s. VI – XIV",
        "Escribas judíos fijan vocales y acentos; la Biblia latina se difunde. Aparecen los códices hebreos completos más antiguos."),
    Era("imprenta", "La imprenta y las primeras ediciones", 1400, 1799, "s. XV – XVIII",
        "La imprenta multiplica el texto. Las primeras ediciones se basan en pocos manuscritos tardíos."),
    Era("ediciones-criticas", "Descubrimientos y ediciones críticas", 1800, 3000, "s. XIX – hoy",
        "Grandes hallazgos y ediciones críticas que comparan miles de testimonios. Los autógrafos no se conservan."),
]


def eras_for(topic: str | None) -> list[Era]:
    return BIBLE if topic == "biblia-manuscritos-critica-textual" else UNIVERSAL


def era_of(year: int, eras: list[Era]) -> Era:
    """Época de un año; los que quedan fuera de la escala van a la primera o a la última."""
    return next((e for e in reversed(eras) if e.lo <= year), eras[0])
