"""Shared HTTP helpers and price parsing utilities for store connectors."""

from __future__ import annotations

import logging
import re
from typing import Any, Optional

import requests
from requests.adapters import HTTPAdapter

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 12
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/129.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-CL,es;q=0.9,en;q=0.8",
}

_SHARED_SESSION: Optional[requests.Session] = None


def get_http_session() -> requests.Session:
    """Return a shared connection-pooled Session for fast keep-alive TLS reuse across threads."""
    global _SHARED_SESSION
    if _SHARED_SESSION is None:
        sess = requests.Session()
        adapter = HTTPAdapter(pool_connections=32, pool_maxsize=32)
        sess.mount("https://", adapter)
        sess.mount("http://", adapter)
        _SHARED_SESSION = sess
    return _SHARED_SESSION


def fetch_json(
    url: str,
    params: Optional[dict[str, Any]] = None,
    headers: Optional[dict[str, str]] = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> Optional[dict[str, Any] | list[Any]]:
    """Fetch JSON safely without crashing the full scan on store blocks or timeouts."""
    merged_headers = dict(DEFAULT_HEADERS)
    if headers:
        merged_headers.update(headers)

    try:
        response = get_http_session().get(
            url,
            params=params,
            headers=merged_headers,
            timeout=timeout,
        )
        if response.status_code in (403, 429, 503):
            logger.warning("Store returned HTTP %s for %s", response.status_code, url)
            return None
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Failed fetching %s: %s", url, exc)
        return None


def parse_clp_price(raw_value: Any) -> Optional[int]:
    """Parse Chilean peso strings or numeric values (e.g. '$ 199.990', '699990.00', 199990) to int."""
    if raw_value is None or isinstance(raw_value, bool):
        return None
    if isinstance(raw_value, (int, float)):
        val = int(round(raw_value))
        return val if val > 0 else None
    text = str(raw_value).strip()
    if not text:
        return None
    # Handle API decimal strings like "699990.00" or "8990.50" (not Chilean thousands "199.990")
    if re.fullmatch(r"\d+\.\d{1,2}", text):
        val = int(round(float(text)))
        return val if val > 0 else None
    digits = re.sub(r"[^\d]", "", text)
    if not digits:
        return None
    val = int(digits)
    return val if val > 0 else None


_OUT_OF_STOCK_PATTERNS = re.compile(
    r'(?:"availability"\s*:\s*"https?://schema\.org/(?:OutOfStock|SoldOut|Discontinued)"'
    r'|"isOutOfStock"\s*:\s*true'
    r'|"availabilityStatus"\s*:\s*"OUTOFSTOCK")',
    re.IGNORECASE,
)
_IN_STOCK_PATTERNS = re.compile(
    r'(?:"availability"\s*:\s*"https?://schema\.org/InStock"'
    r'|"isOutOfStock"\s*:\s*false'
    r'|"availabilityStatus"\s*:\s*"INSTOCK")',
    re.IGNORECASE,
)


def verify_live_product_in_stock(url: str, timeout: int = 5) -> bool:
    """
    Fast live product-page stock check for high-priority GLITCH alerts.
    Returns False ONLY when the product page definitively indicates 404/410 or OutOfStock.
    Fails open (True) on WAF/timeouts so real glitches are never dropped by anti-bot blocks.
    """
    if not url or not url.startswith("http"):
        return True
    headers = dict(DEFAULT_HEADERS)
    headers["Accept"] = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
    try:
        resp = get_http_session().get(url, headers=headers, timeout=timeout, allow_redirects=True)
        if resp.status_code in (404, 410):
            logger.info("Discarding phantom GLITCH (HTTP %s): %s", resp.status_code, url)
            return False
        if resp.status_code != 200:
            return True
        body = resp.text
        if _OUT_OF_STOCK_PATTERNS.search(body) and not _IN_STOCK_PATTERNS.search(body):
            logger.info("Discarding out-of-stock phantom GLITCH: %s", url)
            return False
        return True
    except requests.RequestException:
        return True
