"""Fetch one openly licensed photograph per library food from Wikimedia, with its credit."""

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
CREDITS = ROOT / "data" / "foods" / "photo-credits.json"
AGENT = {"User-Agent": "Parakh/0.1 (food photo fetch)"}
# Wikipedia article whose lead picture shows the food.
ARTICLES = {  # the first choice; poorly matching pictures were replaced by hand from Commons search
    "vegetable-oats": "Rolled oats", "vegetable-dalia": "Bulgur", "vegetable-poha": "Poha (rice)", "dal-brown-rice": "Dal",
    "oats-porridge": "Porridge", "chana-chaat": "Chaat", "moong-chaat": "Mung bean", "roasted-chana": "Chana dal",
    "roasted-makhana": "Euryale ferox", "plain-popcorn": "Popcorn", "roasted-peanuts": "Peanut", "almonds": "Almond",
    "walnuts": "Walnut", "apple": "Honeycrisp", "banana": "Banana", "guava": "Guava", "orange": "Orange (fruit)",
    "crunchy-vegetables": "Crudités", "sweet-potato": "Sweet potato", "plain-curd": "Dahi (curd)", "hung-curd": "Strained yogurt",
    "tofu": "Tofu", "hummus": "Hummus", "low-fat-milk": "Milk", "soy-milk": "Soy milk", "chaas": "Chaas", "water": "Drinking water",
    "lemon-water": "Lemonade", "coconut-water": "Coconut water",
}


def get(url: str) -> bytes:
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=30) as response:
                return response.read()
        except OSError:
            time.sleep(5 * (attempt + 1))
    raise OSError(url)


def api(site: str, **params: str) -> dict:
    query = urllib.parse.urlencode({"action": "query", "format": "json", "redirects": "1", **params})
    return next(iter(json.loads(get(f"https://{site}/w/api.php?{query}"))["query"]["pages"].values()))


def main() -> int:
    PHOTOS.mkdir(parents=True, exist_ok=True)
    credits = json.loads(CREDITS.read_text(encoding="utf-8")) if CREDITS.exists() else {}
    for key, article in ARTICLES.items():
        target = PHOTOS / f"{key}.jpg"
        if target.exists() and key in credits:
            continue
        try:
            file = api("en.wikipedia.org", titles=article, prop="pageimages", piprop="name").get("pageimage")
            if not file:
                print("no picture:", key)
                continue
            info = api("commons.wikimedia.org", titles=f"File:{file}", prop="imageinfo", iiprop="url|extmetadata", iiurlwidth="640")["imageinfo"][0]
            meta = info["extmetadata"]
            licence = meta.get("LicenseShortName", {}).get("value", "")
            if not re.search(r"CC|public domain", licence, re.IGNORECASE):
                print("licence not open:", key, licence)
                continue
            picture = Image.open(io.BytesIO(get(info["thumburl"]))).convert("RGB")
            ImageOps.fit(picture, (480, 320), Image.LANCZOS).save(target, quality=84)
            author = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "Unknown")).strip()[:120]
            credits[key] = {"author": author, "license": licence, "source": info["descriptionurl"]}
        except (OSError, KeyError) as exc:
            print("failed:", key, exc)
        time.sleep(1.5)
    CREDITS.write_text(json.dumps(credits, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(credits)} of {len(ARTICLES)} photos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
