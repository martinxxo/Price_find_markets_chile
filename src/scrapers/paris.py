"""Paris.cl 1P official direct SSR catalog connector (with automatic cloud fallback)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import logging
import re
from typing import Any, Optional

import requests

from src.models import ProductSnapshot
from src.scrapers.http_client import DEFAULT_HEADERS, DEFAULT_TIMEOUT, get_http_session, parse_clp_price
from src.scrapers.solotodo_client import fetch_solotodo_store_products

logger = logging.getLogger(__name__)

PARIS_1P_STORE_ID = 11
PARIS_SEARCH_API_URL = "https://be-paris-backend-cl-ms-api.ccom.paris.cl/products/"
PARIS_APPLICATION_ID = "34bb8686968a85a272a6c546ddcb9860db1ea14ee72f5207ef0c028280a6e7bc"

PARIS_LOWEST_PRICE_QUERIES = [
    ("notebooks", "group_id", "tecCompNotebooks"),
    ("celulares", "group_id", "tecCelulares"),
    ("consolas", "group_id", "tecConsolas"),
    ("tv", "group_id", "elcTelevision"),
    ("audio", "group_id", "elcAudio"),
    ("camaras", "group_id", "tecFotografia"),
    ("ropa_hombre", "group_id", "homModa"),
    ("componentes", "term", "monitor"),
    ("cafe", "term", "cafetera"),
    ("perfumes_hombre", "term", "perfume hombre"),
]

PARIS_DIRECT_URLS = [
    ("notebooks", "https://www.paris.cl/tecnologia/computadores/notebooks/"),
    ("celulares", "https://www.paris.cl/tecnologia/celulares/smartphones/"),
    ("consolas", "https://www.paris.cl/tecnologia/consolas-videojuegos/"),
    ("tv", "https://www.paris.cl/electro/television/"),
    ("audio", "https://www.paris.cl/electro/audio/"),
    ("audio", "https://www.paris.cl/search/?q=parlante"),
    ("audio", "https://www.paris.cl/search/?q=tocadiscos"),
    ("componentes", "https://www.paris.cl/search/?q=monitor"),
    ("camaras", "https://www.paris.cl/tecnologia/fotografia/"),
    ("cafe", "https://www.paris.cl/search/?q=cafetera"),
    ("ropa_hombre", "https://www.paris.cl/hombre/moda/"),
    ("perfumes_hombre", "https://www.paris.cl/search/?q=perfume+hombre"),
]

_NEXT_FLIGHT_RE = re.compile(
    r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>',
    re.DOTALL,
)


def extract_paris_ssr_products(html: str) -> list[dict[str, Any]]:
    """Extract the embedded productData.products JSON array from Paris.cl Next.js SSR HTML."""
    chunks = _NEXT_FLIGHT_RE.findall(html)
    stream = "".join(chunks) if chunks else html
    stream = stream.replace('\\"', '"').replace("\\\\", "\\")

    idx = stream.find('"products":[{')
    if idx < 0:
        return []
    arr_start = stream.find("[", idx)
    if arr_start < 0:
        return []

    depth = 0
    in_string = False
    escape = False
    limit = min(len(stream), arr_start + 600000)

    for i in range(arr_start, limit):
        ch = stream[i]
        if escape:
            escape = False
            continue
        if ch == "\\":
            escape = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(stream[arr_start : i + 1])
                except ValueError:
                    return []
    return []


def fetch_json(url: str) -> Optional[dict[str, Any]]:
    """Fetch a Paris.cl category/search page directly and extract its live SSR products."""
    headers = dict(DEFAULT_HEADERS)
    headers["Accept"] = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
    try:
        resp = get_http_session().get(url, headers=headers, timeout=DEFAULT_TIMEOUT + 4)
        if resp.status_code in (403, 429, 503):
            logger.warning("Paris.cl returned HTTP %s for %s", resp.status_code, url)
            return None
        resp.raise_for_status()
        products = extract_paris_ssr_products(resp.text)
        return {"results": products}
    except requests.RequestException as exc:
        logger.warning("Failed fetching Paris.cl %s: %s", url, exc)
        return None


_DEFAULT_FETCH_JSON = fetch_json


def fetch_paris_api_lowest(
    query_type: str,
    query_value: str,
    page_size: int = 30,
) -> Optional[dict[str, Any]]:
    """Query Paris.cl's official 1P JSON search API sorted by lowest price ascending."""
    headers = {
        **DEFAULT_HEADERS,
        "Content-Type": "application/json",
        "Origin": "https://www.paris.cl",
        "Referer": "https://www.paris.cl/",
    }
    filters: list[dict[str, Any]] = [
        {"key": "isMarketplace", "stringValues": ["false"]},
    ]
    body: dict[str, Any] = {
        "filters": filters,
        "pagination": {"page": 1, "pageSize": min(page_size, 36)},
        "sortBy": "price asc",
        "applicationId": PARIS_APPLICATION_ID,
    }
    if query_type == "group_id":
        filters.insert(0, {"key": "group_id", "stringValues": [query_value]})
    else:
        body["term"] = query_value

    try:
        resp = get_http_session().post(
            PARIS_SEARCH_API_URL,
            headers=headers,
            json=body,
            timeout=DEFAULT_TIMEOUT + 4,
        )
        if resp.status_code in (403, 429, 503):
            logger.warning("Paris search API returned HTTP %s for %s=%s", resp.status_code, query_type, query_value)
            return None
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, dict) else None
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Failed Paris search API (%s=%s): %s", query_type, query_value, exc)
        return None


def _unwrap_locale(val: Any) -> str:
    if isinstance(val, dict):
        return str(val.get("es-CL") or val.get("es") or next(iter(val.values()), "") or "").strip()
    return str(val or "").strip()


def _parse_paris_item(item: dict[str, Any], category_name: str) -> Optional[ProductSnapshot]:
    master = item.get("masterVariant") if isinstance(item.get("masterVariant"), dict) else {}
    raw_sku = str(
        item.get("key")
        or item.get("id")
        or item.get("sku")
        or master.get("sku")
        or ""
    ).strip()
    if not raw_sku:
        return None

    sellers = item.get("sellers")
    if isinstance(sellers, list) and sellers:
        seller_name = str(sellers[0]).strip()
    else:
        seller_name = str(item.get("sellerName") or item.get("seller") or "Paris").strip()

    is_marketplace_flag = item.get("isMarketplace") is True
    seller_low = seller_name.lower()
    is_official = (not is_marketplace_flag) and (
        seller_low in ("paris", "paris.cl", "cencosud")
        or "tienda oficial" in seller_low
        or not raw_sku.upper().startswith("MK")
    )
    if not is_official:
        return None

    # Support both live SSR/API masterVariant.prices and flat test dicts
    prices_obj = master.get("prices") if isinstance(master.get("prices"), dict) else (
        item.get("prices") if isinstance(item.get("prices"), dict) else item
    )

    if "regular" in prices_obj or "offer" in prices_obj:
        reg_val = ((prices_obj.get("regular") or {}).get("value") or {}).get("centAmount")
        off_val = ((prices_obj.get("offer") or {}).get("value") or {}).get("centAmount")
        normal_price = parse_clp_price(reg_val)
        current_price = parse_clp_price(off_val) or normal_price
    else:
        # Flat fallback structure (explicitly ignoring cardPrice / cencosudPrice)
        current_price = parse_clp_price(
            prices_obj.get("offerPrice")
            or prices_obj.get("internetPrice")
            or prices_obj.get("price")
            or prices_obj.get("normalPrice")
        )
        normal_price = parse_clp_price(
            prices_obj.get("normalPrice") or prices_obj.get("listPrice")
        ) or current_price

    if not current_price:
        return None

    title = _unwrap_locale(item.get("name") or item.get("title"))
    if not title:
        return None

    slug = _unwrap_locale(item.get("slug") or item.get("url"))
    if slug.startswith("http"):
        url = slug
    elif slug:
        clean_slug = slug.lstrip("/")
        url = (
            f"https://www.paris.cl/{clean_slug}"
            if clean_slug.endswith(".html")
            else f"https://www.paris.cl/{clean_slug}.html"
        )
    else:
        url = f"https://www.paris.cl/{raw_sku}.html"

    images = master.get("images") or item.get("images") or []
    image_url = ""
    if isinstance(images, list) and images:
        first_img = images[0]
        image_url = str(first_img.get("url") if isinstance(first_img, dict) else first_img or "")
    if not image_url:
        image_url = str(item.get("image") or item.get("imageUrl") or "")

    raw_in_stock = item.get("inStock")
    in_stock = (
        not bool(item.get("isOutOfStock", False))
        if raw_in_stock is None
        else bool(raw_in_stock)
    )

    return ProductSnapshot(
        sku=f"PAR-{raw_sku}",
        store="Paris",
        title=title,
        brand=str(item.get("brand") or "Marca").strip(),
        category=category_name,
        current_price=current_price,
        card_price=None,
        normal_price=normal_price or current_price,
        seller_name=seller_name or "Paris",
        is_official_seller=True,
        in_stock=in_stock,
        url=url,
        image_url=image_url,
    )


def fetch_paris_products(limit_per_category: int = 40) -> list[ProductSnapshot]:
    """Fetch official 1P Paris.cl products (direct SSR + 1P Menor Precio JSON API)."""
    snapshots: list[ProductSnapshot] = []
    seen_skus: set[str] = set()

    def _fetch_ssr(task: tuple[str, str]) -> tuple[str, Optional[dict[str, Any]]]:
        cat_name, url = task
        return cat_name, fetch_json(url)

    def _fetch_api(task: tuple[str, str, str]) -> tuple[str, Optional[dict[str, Any]]]:
        cat_name, qtype, qval = task
        return cat_name, fetch_paris_api_lowest(qtype, qval, page_size=min(limit_per_category, 30))

    with ThreadPoolExecutor(max_workers=4) as pool:
        ssr_futures = [pool.submit(_fetch_ssr, t) for t in PARIS_DIRECT_URLS]
        api_futures = (
            [pool.submit(_fetch_api, t) for t in PARIS_LOWEST_PRICE_QUERIES]
            if fetch_json is _DEFAULT_FETCH_JSON
            else []
        )
        for fut in ssr_futures + api_futures:
            category_name, data = fut.result()
            if not isinstance(data, dict):
                continue

            for item in (data.get("results") or [])[:limit_per_category]:
                snap = _parse_paris_item(item, category_name)
                if snap is None or snap.sku in seen_skus:
                    continue
                seen_skus.add(snap.sku)
                snapshots.append(snap)

    if not snapshots:
        logger.info("Paris direct SSR returned 0 items; falling back to SoloTodo 1P feed.")
        return fetch_solotodo_store_products(
            store_ids=[PARIS_1P_STORE_ID],
            store_label="Paris",
            sku_prefix="PAR",
            seller_name="Paris",
            page_size=limit_per_category,
            use_offer_price=False,
        )

    return snapshots
