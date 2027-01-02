"""Web Push delivery (VAPID). Without keys, reminders are shown in the app only."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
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


def _derived(secret: str) -> tuple[str, str]:
    """A stable key pair made from the server's signing secret, so restarts keep subscriptions valid."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    order = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551  # of curve P-256
    value = int.from_bytes(hmac.new(secret.encode(), b"parakh-vapid-v1", hashlib.sha512).digest(), "big") % (order - 1) + 1
    key = ec.derive_private_key(value, ec.SECP256R1())
    point = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return _b64(value.to_bytes(32, "big")), _b64(point)


@lru_cache(maxsize=1)
def keys() -> tuple[str, str] | None:
    """(private, public) as URL-safe base64, from the environment or else derived from a server secret."""
    private, public = os.getenv("PARAKH_VAPID_PRIVATE_KEY", "").strip(), os.getenv("PARAKH_VAPID_PUBLIC_KEY", "").strip()
    if private and public:
        return private, public
    secret = os.getenv("PARAKH_STORAGE_SIGNING_KEY", "").strip()
    if os.getenv("PARAKH_ENV", "development") == "production":
        return _derived(secret) if secret else None
    path = Path(__file__).resolve().parents[4] / ".local" / "vapid.json"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        private, public = _derived(secrets.token_urlsafe(48))
        path.write_text(json.dumps({"private": private, "public": public}), encoding="utf-8")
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
