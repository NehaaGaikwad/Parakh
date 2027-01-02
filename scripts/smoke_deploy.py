"""End-to-end check of a running Parakh site: python scripts/smoke_deploy.py https://your-site

Signs up a temporary account, uses the main features and deletes the account again.
"""

from __future__ import annotations

import io
import secrets
import sys
from datetime import date

import httpx
from PIL import Image, ImageDraw, ImageFont


def label() -> bytes:
    """A phone-camera sized photo of a nutrition table."""
    image = Image.new("RGB", (1200, 1000), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=56)
    for row, text in enumerate(["NUTRITION INFORMATION", "Per 100 g", "Energy 450 kcal", "Protein 8.2 g", "Total Fat 18 g", "Sodium 820 mg"]):
        draw.text((60, 60 + row * 140), text, font=font, fill="black")
    buffer = io.BytesIO()
    image.resize((3600, 3000)).save(buffer, "JPEG")
    return buffer.getvalue()


def main(site: str) -> None:
    site = site.rstrip("/")
    client = httpx.Client(base_url=site, timeout=300, headers={"Origin": site})

    def check(name: str, response: httpx.Response, status: int = 200) -> httpx.Response:
        print(f"{'ok  ' if response.status_code == status else 'FAIL'} {name} ({response.status_code})")
        if response.status_code != status:
            sys.exit(response.text[:600])
        return response

    check("website", client.get("/"))
    check("page address", client.get("/diet"))
    check("database", client.get("/api/health/ready"))
    check("search", client.get("/api/products/search", params={"q": "maggi"}))
    check("alternatives", client.get("/api/products/barcode/8901058017793/swaps"))
    check("news", client.get("/api/insights/news"))
    email, password = f"smoke-{secrets.token_hex(6)}@example.com", secrets.token_urlsafe(18)
    account = check("sign up", client.post("/api/auth/register", json={"email": email, "password": password}), 201).json()
    client.headers["X-CSRF-Token"] = account["csrf_token"]
    if site.startswith("http://"):  # a trial run without TLS: send the Secure cookie by hand
        client.headers["Cookie"] = "; ".join(f"{cookie.name}={cookie.value}" for cookie in client.cookies.jar)
    try:
        check("signed in", client.get("/api/auth/me"))
        words = check("label reading", client.post("/api/extractions/nutrition", files={"image": ("label.jpg", label(), "image/jpeg")})).json()
        print("     read:", ", ".join(words["nutrients"]) or "nothing")
        if not words["nutrients"]:
            sys.exit("The label reader returned no nutrients.")
        profile = {"age": 30, "height_cm": 165, "weight_kg": 62, "consent": True}
        photo = {"image": ("label.jpg", label(), "image/jpeg")}
        scan = check("save a scan", client.post("/api/scans", json={}), 201).json()
        saved = check("save its photo", client.post(f"/api/scans/{scan['id']}/images", files=photo), 201).json()
        check("view the photo", client.get(f"/api/scans/{scan['id']}/images/{saved['id']}/content"))
        check("diet details", client.put("/api/diet/profile", json=profile))
        check("diet plan", client.post("/api/diet/plan", json={"start": date.today().isoformat()}), 201)
        check("notification key", client.get("/api/diet/push/key"))
    finally:
        check("delete account", client.request("DELETE", "/api/me", json={"password": password}), 202)
        client.close()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000")
