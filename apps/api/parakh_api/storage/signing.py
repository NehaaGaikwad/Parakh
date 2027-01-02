"""Short-lived access URLs, HMAC-signed and bound to a database object id."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import time

from .base import validate_key


class SignedLinks:
    def __init__(self, *, signing_key: str, clock=time.time) -> None:
        if len(signing_key) < 16:
            raise ValueError("The storage signing key is too short.")
        self._key = signing_key.encode()
        self._clock = clock

    # --- short-lived access URLs (HMAC-signed, bound to a database object id) ---
    def _sign(self, payload: bytes) -> str:
        return base64.urlsafe_b64encode(hmac.new(self._key, payload, hashlib.sha256).digest()).rstrip(b"=").decode()

    def access_url(self, key: str, *, subject: str, expires_in: int) -> str:
        validate_key(key)
        payload = json.dumps({"s": subject, "e": int(self._clock()) + int(expires_in)}, separators=(",", ":")).encode()
        body = base64.urlsafe_b64encode(payload).rstrip(b"=").decode()
        return f"/media/{body}.{self._sign(payload)}"

    def verify_access_token(self, token: str) -> str | None:
        try:
            body, signature = token.split(".", 1)
            payload = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
            if not hmac.compare_digest(self._sign(payload), signature):
                return None
            data = json.loads(payload)
            if not isinstance(data, dict) or int(data["e"]) < int(self._clock()):
                return None
            return str(data["s"])
        except (ValueError, KeyError, TypeError, binascii.Error):
            return None
