"""Fotos de los agentes que debaten, creadas con IA (Gemini). Son personas inventadas: no retratan a nadie real.

Uso:  python -m cdd.portraits [--prueba] [--rehacer CODIGO ...] [--si]
Pide confirmación con el precio antes de gastar. Las fotos que ya existen no se repiten.
La clave se lee de apps/api/.env. Las fotos quedan en apps/web/public/agentes y la web las usa al recargar.
"""
from __future__ import annotations

import base64
import io
import sys
import time
from pathlib import Path

import httpx

from .config import get_settings
from .harness.registry import BY_CODE
from .net import http_client
from .paths import repo_root

SIZE = 512
STYLE = ("Photorealistic editorial portrait photograph of a fictional person who does not resemble any real or famous individual. {who}. Setting: {where}. "
         "Head and shoulders, face centred and fully visible, looking at the camera with a warm, intelligent expression, natural skin texture, soft window light, "
         "85mm lens, shallow depth of field, elegant muted background with warm tones. Square composition. No text, no letters, no logos, no watermark.")
# Quién es y dónde está cada uno. Edades, orígenes y oficios variados; nada de caricaturas.
PEOPLE: dict[str, tuple[str, str]] = {
    "hebrew_specialist": ("A 58-year-old woman with short grey curly hair, round glasses and a navy cardigan", "a study with unrolled facsimile scrolls"),
    "hellenist_textual_critic": ("A 46-year-old Greek man with dark wavy hair, short beard and a linen jacket", "a manuscript reading room"),
    "biblical_historian": ("A 63-year-old Latin American man with silver hair, trimmed beard, glasses and a brown tweed jacket", "a library of old books"),
    "comparative_theologian": ("A 52-year-old Black woman with short natural hair and a deep green blouse", "a quiet cloister with arches"),
    "philosopher_of_religion": ("A 44-year-old Mediterranean woman with long dark hair and a burgundy turtleneck", "a study with a classical bust far behind"),
    "cosmologist": ("A 39-year-old Chilean woman with dark hair tied back and a dark blue jacket", "an observatory dome at dusk with a telescope"),
    "fundamental_physicist": ("A 41-year-old Indian man with short black hair, thin glasses and a grey sweater", "a physics laboratory with optical equipment"),
    "evolutionary_biologist": ("A 48-year-old Brazilian man with curly brown hair, a light beard and an olive field shirt", "a greenhouse full of ferns"),
    "archaeologist": ("A 50-year-old Jordanian woman with sun-touched skin, dark hair under a light scarf worn loosely and a khaki shirt", "a sandstone excavation site"),
    "neuro_psychologist": ("A 45-year-old Japanese man with neat black hair, glasses and a charcoal jacket", "a neuroscience laboratory with softly blurred screens"),
    "psychologist": ("A 37-year-old Argentine woman with shoulder-length auburn hair and a cream sweater", "a calm consulting room with plants"),
    "psychiatrist": ("A 55-year-old Nigerian woman with braided hair in a low bun, small earrings and a plum blazer", "a warm office with bookshelves"),
    "physician": ("A 60-year-old Spanish man with white hair, a kind face and a white coat over a blue shirt", "a hospital corridor with daylight"),
    "historian": ("A 47-year-old Italian woman with chestnut hair in a loose bun and a terracotta jacket", "an archive with leather-bound volumes"),
    "church_historian": ("A 66-year-old Irish man with receding white hair and a dark green waistcoat", "a stone abbey library"),
    "judaism_scholar": ("A 42-year-old Israeli woman with dark curly hair, glasses and a slate blue blouse", "a study lined with Hebrew books, spines out of focus"),
    "islam_scholar": ("A 53-year-old Moroccan man with a short grey beard and a sand-coloured jacket", "a courtyard with geometric tilework out of focus"),
    "asian_religions_scholar": ("A 57-year-old Vietnamese woman with short black and silver hair and a saffron scarf over a dark jacket", "a wooden temple garden"),
    "anthropologist": ("A 49-year-old Indigenous Andean man with long dark hair tied back and a woven-collar shirt", "a museum of world cultures"),
    "geneticist": ("A 36-year-old Kenyan man with short hair, a friendly smile and a lab coat", "a genetics laboratory"),
    "geologist": ("A 51-year-old Icelandic woman with wind-blown blonde hair and a red outdoor jacket", "a layered rock cliff"),
    "chemist": ("A 40-year-old Mexican woman with black hair in a ponytail, safety glasses pushed up on her head and a lab coat", "a chemistry laboratory with glassware"),
    "mathematician": ("A 34-year-old Iranian man with dark curly hair and a plain black shirt", "a room with a blurred blackboard, nothing legible"),
    "statistician": ("A 43-year-old Korean woman with a neat bob haircut and a light grey blazer", "a modern office with large windows"),
    "artificial_intelligence_expert": ("A 33-year-old Estonian man with light brown hair, clear-framed glasses and a dark hoodie under a blazer", "a server room with soft blue light"),
    "ethicist": ("A 59-year-old Senegalese man with grey hair, a calm gaze and a beige suit", "a university garden"),
    "jurist": ("A 54-year-old Colombian woman with dark straight hair and a black suit", "a law library with wood panelling"),
    "philosopher_of_science": ("A 61-year-old Austrian woman with short white hair, bold glasses and a mustard jacket", "a study combining books and scientific instruments"),
    "historian_of_science": ("A 56-year-old Turkish man with salt-and-pepper hair, a moustache and a brown corduroy jacket", "a museum room with a brass astrolabe"),
    "linguist": ("A 38-year-old Lebanese woman with wavy brown hair and a teal shirt", "a recording studio with a microphone out of focus"),
    "arts_scholar": ("A 45-year-old French-Caribbean man with short dreadlocks and a dark patterned shirt", "an art gallery with blurred paintings"),
    "catholic_theologian": ("A 62-year-old Filipino man with grey hair and a black suit with a clerical collar", "a Romanesque church nave"),
    "orthodox_theologian": ("A 58-year-old Serbian man with a long grey beard, hair tied back and a simple black cassock", "a chapel lit by candles, icons out of focus"),
    "protestant_theologian": ("A 50-year-old Guatemalan man with short dark hair, clean-shaven, with a light blue shirt and navy blazer", "a bright, plain wooden chapel"),
    "patristics_scholar": ("A 68-year-old Egyptian man with a white beard, reading glasses and a dark cardigan", "a monastery library with old codices"),
    "christian_apologist": ("A 44-year-old Dominican man with brown skin, a short beard and a dark blue suit without a tie", "a stone amphitheatre with morning light"),
    "muslim_apologist": ("A 40-year-old Pakistani man with a well-trimmed black beard, glasses and a grey jacket", "a bright library with an arched window"),
    "jewish_apologist": ("A 55-year-old man with a greying beard, a dark kippah, glasses and a navy jacket", "a study with a wooden desk and books"),
    "naturalist_critic": ("A 49-year-old Scottish woman with short red hair, a sharp gaze and a charcoal shirt", "a minimalist study with a window"),
    "methodological_skeptic": ("A 52-year-old Polish man with a shaved head, thick glasses and a dark sweater", "a desk with a magnifying glass and folders"),
    "logic_analyst": ("A 35-year-old Chinese woman with long straight black hair and a white shirt", "a sober office with geometric light and shadow"),
    "hypothesis_advocate": ("A 46-year-old South African man with short grey-flecked hair and a burgundy jacket", "a debating hall with wooden benches"),
}
TRIAL = ("biblical_historian", "cosmologist", "christian_apologist")


def folder() -> Path:
    return repo_root() / "apps" / "web" / "public" / "agentes"


def prompt_for(code: str) -> str:
    who, where = PEOPLE[code]
    return STYLE.format(who=who, where=where)


class Stop(Exception):
    """No tiene sentido seguir con las demás: clave, saldo o modelo."""


def create(client: httpx.Client, code: str) -> bytes | None:
    """Los bytes de la foto o None si el modelo no quiso crearla. Lanza Stop si fallarían todas."""
    s = get_settings()
    body = {"contents": [{"role": "user", "parts": [{"text": prompt_for(code)}]}], "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "1:1"}}}
    for attempt in range(3):
        r = client.post(f"{s.gemini_base_url}/models/{s.gemini_image_model}:generateContent", json=body)
        if r.status_code in (429, 500, 503) and attempt < 2:
            time.sleep(15 * (attempt + 1))
            continue
        break
    if r.status_code != 200:
        try:
            reason = str(r.json()["error"]["message"])[:300]
        except (ValueError, KeyError, TypeError):
            reason = "sin explicación"
        raise Stop(f"Google respondió {r.status_code}: {reason}")
    for candidate in r.json().get("candidates") or []:
        for part in (candidate.get("content") or {}).get("parts") or []:
            data = (part.get("inlineData") or {}).get("data")
            if data:
                return base64.b64decode(data)
    return None


def save(raw: bytes, path: Path) -> None:
    from PIL import Image, ImageOps
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".tmp")
    ImageOps.fit(Image.open(io.BytesIO(raw)).convert("RGB"), (SIZE, SIZE)).save(draft, "WEBP", quality=86)
    draft.replace(path)


def main(argv: list[str]) -> int:
    s = get_settings()
    if not s.gemini_api_key:
        print("Falta la clave de Gemini en apps/api/.env (CDD_GEMINI_API_KEY).")
        return 1
    again: list[str] = []
    if "--rehacer" in argv:
        tags = {a.tag: a.code for a in BY_CODE.values()}
        for x in argv[argv.index("--rehacer") + 1:]:
            if x.startswith("--"):
                break
            code = tags.get(x.upper(), x)
            if code not in PEOPLE:
                print(f"No conozco el código «{x}». Ejemplo: EMA-015")
                return 1
            again.append(code)
        if not again:
            print("Di qué fotos rehacer. Ejemplo: --rehacer EMA-015")
            return 1
    wanted = again or [c for c in (TRIAL if "--prueba" in argv else PEOPLE) if not (folder() / f"{c}.webp").exists()]
    if not wanted:
        print("Todas esas fotos ya existen. Para repetir alguna: --rehacer EMA-015")
        return 0
    price = s.gemini_image_usd
    print(f"Fotos por crear: {len(wanted)}, con {s.gemini_image_model}.\nCoste aproximado: {len(wanted) * price:.2f} USD, con cargo a tu clave de Gemini.")
    if "--si" not in argv and input("¿Las creo? (s/N) ").strip().lower() not in ("s", "si", "sí"):
        print("No se ha creado ni gastado nada.")
        return 0
    made = 0
    missing: list[str] = []
    with http_client(timeout=120, headers={"x-goog-api-key": s.gemini_api_key}) as client:
        for i, code in enumerate(wanted, 1):
            name = BY_CODE[code].nick
            try:
                raw = create(client, code)
            except (Stop, httpx.HTTPError) as e:
                print(f"Me detengo en {name}. {e or type(e).__name__}\nLo ya creado se conserva: repite la orden para seguir donde quedó.")
                break
            if raw is None:
                missing.append(name)
                print(f"[{i}/{len(wanted)}] {name}: el modelo no la creó")
                continue
            save(raw, folder() / f"{code}.webp")
            made += 1
            print(f"[{i}/{len(wanted)}] {name}", flush=True)
    print(f"\n{made} fotos creadas (unos {made * price:.2f} USD) en {folder()}")
    if missing:
        print(f"Sin foto: {', '.join(missing)}. Conservan su dibujo; repite la orden para intentarlo otra vez.")
    return 0 if made == len(wanted) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
