"""Fetch an openly licensed photograph for each library food from Wikimedia, with its credit.

The first choice is the lead picture of the food's Wikipedia article, then its other
photographs. Pictures that show the wrong thing are replaced by hand; existing files are kept.
"""

from __future__ import annotations

import io
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
PHOTOS = ROOT / "apps" / "web" / "public" / "assets" / "foods"
LIBRARY = ROOT / "data" / "foods" / "alternatives.json"
CREDITS = ROOT / "data" / "foods" / "photo-credits.json"
DISHES = ROOT / "data" / "foods" / "indian-dishes.json"
AGENT = {"User-Agent": "Parakh/0.1 (food photo fetch)"}
OPEN = re.compile(r"^(CC0|CC BY(-SA)? \d|Public domain)", re.IGNORECASE)


def get(url: str) -> bytes:
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=40) as response:
                return response.read()
        except OSError:
            time.sleep(6 * (attempt + 1))
    raise OSError(url)


def api(site: str, **params: str) -> list[dict]:
    query = urllib.parse.urlencode({"action": "query", "format": "json", **params})
    for attempt in range(6):
        reply = json.loads(get(f"https://{site}/w/api.php?{query}"))
        if "error" not in reply:
            return sorted(reply.get("query", {}).get("pages", {}).values(), key=lambda page: page.get("index", 0))
        time.sleep(8 + 5 * attempt)
    raise OSError(f"{site} refused the request")


INFO = {"prop": "imageinfo", "iiprop": "url|extmetadata|size", "iiurlwidth": "960"}


def lead_pictures(articles: list[str]) -> dict[str, dict]:
    """The lead picture of each article, asked for in batches to stay within rate limits."""
    files: dict[str, str] = {}
    for start in range(0, len(articles), 40):
        wanted = articles[start:start + 40]
        query = urllib.parse.urlencode({
            "action": "query", "format": "json", "titles": "|".join(wanted), "prop": "pageimages", "piprop": "name", "redirects": "1", "pilimit": "50",
        })
        reply = json.loads(get(f"https://en.wikipedia.org/w/api.php?{query}")).get("query", {})
        renamed = {item["from"]: item["to"] for key in ("normalized", "redirects") for item in reply.get(key, [])}
        images = {page["title"]: page["pageimage"] for page in reply.get("pages", {}).values() if page.get("pageimage")}
        for title in wanted:
            final = renamed.get(title, title)
            final = renamed.get(final, final)
            if final in images:
                files[title] = "File:" + images[final].replace("_", " ")
        time.sleep(2)
    info: dict[str, dict] = {}
    names = sorted(set(files.values()))
    for start in range(0, len(names), 40):
        for page in api("commons.wikimedia.org", titles="|".join(names[start:start + 40]), **INFO):
            info[page["title"]] = page
        time.sleep(2)
    return {article: info[name] for article, name in files.items() if name in info}


def candidates(lead: dict | None, article: str, search: str | None):
    """The article's lead picture, for a dish a search by its name, then the article's other photographs."""
    if lead:
        yield lead
    if search:
        yield from api("commons.wikimedia.org", generator="search", gsrsearch=f"filetype:bitmap {search}", gsrnamespace="6", gsrlimit="12", **INFO)
    # Listing an article's images needs no search, which Commons often refuses as too busy.
    yield from api("en.wikipedia.org", titles=article, redirects="1", generator="images", gimlimit="30", **INFO)


def main() -> int:
    PHOTOS.mkdir(parents=True, exist_ok=True)
    foods = json.loads(LIBRARY.read_text(encoding="utf-8"))["foods"]
    if DISHES.exists():
        foods += json.loads(DISHES.read_text(encoding="utf-8"))["dishes"]
    credits = json.loads(CREDITS.read_text(encoding="utf-8")) if CREDITS.exists() else {}
    missing = [item for item in foods if item["id"] not in credits or not (PHOTOS / f"{item['id']}.jpg").exists()]
    leads = lead_pictures([item["article"] for item in missing])
    for item in missing:
        key, target = item["id"], PHOTOS / f"{item['id']}.jpg"
        try:
            search = re.sub(r"\(.*?\)|,.*| with .*", "", item["name"]).strip() if "kind" in item else None
            used = {credit["source"] for credit in credits.values()}
            for page in candidates(leads.get(item["article"]), item["article"], search):
                info = (page.get("imageinfo") or [None])[0]
                if not info or info.get("width", 0) < 600:
                    continue
                if "kind" in item and info["descriptionurl"] in used:
                    continue
                meta = info["extmetadata"]
                licence = meta.get("LicenseShortName", {}).get("value", "")
                if not OPEN.search(licence) or "NC" in licence or not re.search(r"\.jpe?g$", info["url"].split("?")[0], re.IGNORECASE):
                    continue
                picture = Image.open(io.BytesIO(get(info["thumburl"]))).convert("RGB")
                ImageOps.fit(picture, (480, 320), Image.LANCZOS).save(target, quality=84)
                author = " ".join(re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "Unknown")).split())[:100]
                credits[key] = {"author": author, "license": licence, "source": info["descriptionurl"]}
                CREDITS.write_text(json.dumps(credits, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
                print("ok", key, flush=True)
                break
            else:
                print("no picture:", key, flush=True)
        except (OSError, KeyError) as exc:
            print("failed:", key, str(exc)[:80], flush=True)
        time.sleep(1.5)
    print(f"{sum(1 for item in foods if item['id'] in credits)} of {len(foods)} foods have a photo")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
