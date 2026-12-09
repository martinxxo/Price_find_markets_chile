"""Strict quality and official-seller filters to eliminate noise and accessories."""

from __future__ import annotations

import re
import unicodedata

from src.models import ProductSnapshot

BLOCKED_KEYWORDS = (
    "funda",
    "fundas",
    "carcasa",
    "carcasas",
    "mica",
    "micas",
    "vidrio templado",
    "lamina",
    "laminas",
    "protector de pantalla",
    "cable",
    "cables",
    "adaptador",
    "adaptadores",
    "cargador",
    "cargadores",
    "soporte",
    "soportes",
    "estuche",
    "estuches",
    "bolso",
    "bolsos",
    "mochila",
    "correa",
    "correas",
    "reacondicionado",
    "reacondicionada",
    "reacondicionados",
    "refurbished",
    "usado",
    "usada",
    "usados",
    "semi nuevo",
    "seminuevo",
    "open box",
    "openbox",
    "repuesto",
    "repuestos",
    "bateria para",
    "baterias para",
    "pantalla tactil para",
    "pantalla para",
    "pantalla lcd para",
    "display para",
    "teclado para notebook",
    "teclado de repuesto",
    "bisagra",
    "bisagras",
    "ventilador para notebook",
    "tapa trasera",
    "control remoto",
    "hub usb",
    "docking",
    "base enfriadora",
    "cooling pad",
    "pasta termica",
    "lector de tarjetas",
    "candado notebook",
    "limpiador de pantalla",
    "control ps5",
    "control gamer ps5",
    "control inalambrico ps5",
    "control wireless",
    "pro controller",
    "controller",
    "joystick",
    "gamepad",
    "mando ps5",
    "mando ps4",
    "mando xbox",
    "mando switch",
    "mando inalambrico",
    "dualsense",
    "joy-con",
    "joycon",
    "estacion de carga",
    "estacion playstation",
    "base de carga",
    "reproductor remoto",
    "playstation portal",
    "unidad de disco",
    "racing wheel",
    "volante",
    "videojuego",
    "videojuegos",
    "juego ps5",
    "juego ps4",
    "juego nintendo switch",
    "juego switch",
    "juego xbox",
    "formato fisico",
    "medios fisicos",
    "ea sports fc",
    "fifa 2",
    "mario kart",
    "god of war",
    "last of us",
    "gran turismo",
    "zelda",
    "super mario",
    "pokemon",
    "splatoon",
    "wolverine",
    "split fiction",
    "grand theft auto",
    "gta vi",
    "gta 6",
    "final fantasy",
    "ghost of yotei",
    "death stranding",
    "elden ring",
    "call of duty",
    "black ops",
    "hogwarts legacy",
    "resident evil",
    "assassins creed",
    "silent hill",
    "cyberpunk",
    "astro bot",
    "mortal kombat",
    "street fighter",
    "tekken",
    "monster hunter",
    "mujer",
    "mujeres",
    "femenina",
    "femenino",
    "dama",
    "damas",
    "nina",
    "ninas",
    "nino",
    "ninos",
    "infantil",
    "infantiles",
    "bebe",
    "bebes",
    "kids",
    "junior",
    "juniors",
    "escolar",
    "coche",
    "coches",
    "cuna",
    "cunas",
    "silla de auto",
    "silla nido",
    "panal",
    "panales",
    "mamadera",
    "chupete",
    "mudador",
    "enterito",
    "lavadora",
    "lavadoras",
    "lavadora-secadora",
    "secadora",
    "secadoras",
    "hielera",
    "hieleras",
    "refrigerador",
    "refrigeradores",
    "freezer",
    "congelador",
    "frigobar",
    "vestido",
    "vestidos",
    "falda",
    "faldas",
    "blusa",
    "blusas",
    "cartera",
    "carteras",
    "tacones",
    "botines",
    "brasier",
    "sosten",
    "lenceria",
    "maquillaje",
    "labial",
    "rimel",
    "for her",
    "pour femme",
    "femme",
    "lady million",
    "good girl",
    "la vie est belle",
    "miss dior",
    "olympea",
    "black opium",
    "yes i am",
    "libre ysl",
    "aguja",
    "agujas",
    "mouse pad",
    "mousepad",
    "alfombrilla",
    "camara de seguridad",
    "camara ip",
    "camara espia",
    "gafas de camara",
    "ptz",
    "dahua",
    "hikvision",
    "ezviz",
    "imou",
    "hdcvi",
    "cctv",
    "parlante ninos",
    "parlante infantil",
    "solo con cmr",
    "exclusivo cmr",
    "solo tarjeta",
    "exclusivo tarjeta",
    "con tarjeta cencosud",
    "con tarjeta ripley",
)

_BLOCKED_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(word) for word in BLOCKED_KEYWORDS) + r")\b",
    flags=re.IGNORECASE,
)


_MAIN_DEVICE_PREFIX_RE = re.compile(
    r"^(?:notebook|macbook|laptop|smartphone|celular|iphone|tablet|ipad|consola|camara|monitor|smart\s+tv)\b",
    flags=re.IGNORECASE,
)
_BUNDLE_ACCESSORY_RE = re.compile(
    r"\+\s*(?:[^+]*\b)?(?:funda|carcasa|mica|lamina|cable|adaptador|cargador|soporte|estuche|bolso|mochila|correa|mouse\s*pad|mousepad)\b",
    flags=re.IGNORECASE,
)


def _strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


_CONSOLE_MENTION_RE = re.compile(
    r"\b(?:ps5|ps4|playstation\s*[45]|xbox\s*(?:series|one)|nintendo\s*switch|nsw)\b",
    flags=re.IGNORECASE,
)
_CONSOLE_HARDWARE_RE = re.compile(
    r"\b(?:consola|consolas|slim|oled|\d+\s*(?:gb|tb)|audifono|audifonos|auricular|headset|monitor|tv|televisor|ssd|nvme)\b",
    flags=re.IGNORECASE,
)


def contains_blocked_keyword(title: str) -> bool:
    """Return True if the product title indicates an accessory or used/refurbished item."""
    if not title:
        return True
    clean_title = _strip_accents(title).lower().strip()
    # If the product is clearly a main device with a '+ accessory' bundle (e.g. 'Notebook Lenovo + Bolso'),
    # strip the trailing bundle accessory clause before checking blocked accessory keywords.
    if _MAIN_DEVICE_PREFIX_RE.match(clean_title) and "+" in clean_title:
        clean_title = _BUNDLE_ACCESSORY_RE.sub("", clean_title)
    if _BLOCKED_PATTERN.search(clean_title):
        return True
    # Standalone PS5/PS4/Switch/Xbox mentions without console hardware markers are games or console accessories
    if _CONSOLE_MENTION_RE.search(clean_title) and not _CONSOLE_HARDWARE_RE.search(clean_title):
        return True
    return False


def is_valid_official_tech_product(
    snapshot: ProductSnapshot,
    official_seller_only: bool = True,
) -> bool:
    """Filter out out-of-stock items, third-party sellers, and accessories/refurbished goods."""
    if not snapshot.in_stock:
        return False
    if snapshot.effective_price <= 1000:
        return False
    if official_seller_only and not snapshot.is_official_seller:
        return False
    if contains_blocked_keyword(snapshot.title):
        return False
    return True
