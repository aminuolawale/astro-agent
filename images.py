"""
Fetches Wikipedia article pages and thumbnail image URLs for Messier objects.

Uses the Wikipedia REST summary API, which returns the lead image for each
article as a stable Wikimedia Commons URL. Requests are made concurrently
so the full set of visible objects resolves in one round-trip time.
"""
import concurrent.futures
from urllib.parse import quote

import requests

_USER_AGENT = "astro-agent/1.0 (astrophotography planning; https://github.com)"
_TIMEOUT = 8


def _wiki_title(obj: dict) -> str:
    """Derives the Wikipedia article title from the object's common name or Messier ID."""
    if obj.get("name"):
        return obj["name"].replace(" ", "_")
    num = obj["id"].replace("M", "")
    return f"Messier_{num}"


def _fetch_one(obj: dict) -> tuple[str, dict]:
    title = _wiki_title(obj)
    fallback_page = f"https://en.wikipedia.org/wiki/{quote(title)}"
    try:
        url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(title)}"
        resp = requests.get(url, timeout=_TIMEOUT, headers={"User-Agent": _USER_AGENT})
        if resp.status_code == 200:
            data = resp.json()
            # Prefer full-resolution original; fall back to resized thumbnail
            thumbnail = (
                data.get("originalimage", {}).get("source")
                or data.get("thumbnail", {}).get("source", "")
            )
            page = (
                data.get("content_urls", {})
                .get("desktop", {})
                .get("page", fallback_page)
            )
            return obj["id"], {"page_url": page, "image_url": thumbnail}
    except Exception:
        pass
    return obj["id"], {"page_url": fallback_page, "image_url": ""}


def fetch_image_urls(objects: list[dict]) -> dict[str, dict]:
    """
    Returns a dict keyed by object ID, each value being:
      {"page_url": str, "image_url": str}
    image_url is empty string when Wikipedia has no lead image for that article.
    Network errors are silently swallowed — callers should treat empty strings as absent.
    """
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(_fetch_one, objects))
    return dict(results)
