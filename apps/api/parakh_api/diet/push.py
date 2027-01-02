"""Web Push delivery (VAPID). Without keys, reminders are shown in the app only."""

from __future__ import annotations

import base64
import json
import logging
import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

logger = logging.getLogger("parakh.diet.push")

# The server calls whatever address a subscription names, so only real push services are accepted.
_HOSTS = ("fcm.googleapis.com", ".push.services.mozilla.com", ".notify.windows.com", "web.push.apple.com")


def allowed_endpoint(endpoint: str) -> bool:
    parts = urlsplit(endpoint)
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and parts.port in (None, 443) and any(host == name or (name.startswith(".") and host.endswith(name)) for name in _HOSTS)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


@lru_cache(maxsize=1)
def keys() -> tuple[str, str] | None:
    """(private, public) as URL-safe base64, from the environment or else made once and kept in a file."""
    private, public = os.getenv("PARAKH_VAPID_PRIVATE_KEY", "").strip(), os.getenv("PARAKH_VAPID_PUBLIC_KEY", "").strip()
    if private and public:
        return private, public
    storage = os.getenv("PARAKH_STORAGE_DIR", "").strip()
    if os.getenv("PARAKH_ENV", "development") != "production":
        path = Path(__file__).resolve().parents[4] / ".local" / "vapid.json"
    elif storage:
        path = Path(storage).parent / "vapid.json"  # beside the photos, on the persistent disk
    else:
        return None
    if not path.exists():
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec

        key = ec.generate_private_key(ec.SECP256R1())
        number = key.private_numbers().private_value.to_bytes(32, "big")
        point = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"private": _b64(number), "public": _b64(point)}), encoding="utf-8")
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["private"], data["public"]


def send(endpoint: str, p256dh: str, auth: str, payload: dict) -> str:
    """"sent", "gone" (the subscription should be removed) or "failed"."""
    pair = keys()
    if not pair or not allowed_endpoint(endpoint):
        return "failed"
    from pywebpush import WebPushException, webpush

    try:
        webpush(
            subscription_info={"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}}, data=json.dumps(payload),
            vapid_private_key=pair[0], vapid_claims={"sub": os.getenv("PARAKH_VAPID_SUBJECT") or os.getenv("RENDER_EXTERNAL_URL") or "mailto:admin@example.invalid"},
            ttl=3600, timeout=10,
        )
    except WebPushException as error:
        status = getattr(error.response, "status_code", None)
        if status in (404, 410):
            return "gone"
        logger.warning("push.failed status=%s", status)
        return "failed"
    except Exception as error:  # a malformed key must not stop the other reminders
        logger.warning("push.failed error=%s", type(error).__name__)
        return "failed"
    return "sent"
