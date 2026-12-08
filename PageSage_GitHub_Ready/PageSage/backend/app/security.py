from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from typing import Any

from .config import settings


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310_000)
    return "pbkdf2_sha256$310000$" + base64.urlsafe_b64encode(salt).decode() + "$" + base64.urlsafe_b64encode(derived).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, rounds, salt_b64, expected_b64 = stored.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.urlsafe_b64decode(salt_b64.encode())
        expected = base64.urlsafe_b64decode(expected_b64.encode())
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(rounds))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _secret() -> bytes:
    configured = settings.secret_key
    if not configured:
        # Development convenience only. Production validation refuses this fallback.
        configured = "pagesage-local-development-key-change-before-deploy"
    return configured.encode("utf-8")


def create_access_token(user_id: int, lifetime_seconds: int = 60 * 60 * 24 * 7) -> str:
    expiry = int(time.time()) + lifetime_seconds
    payload = f"{user_id}.{expiry}"
    signature = hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()
    return payload + "." + signature


def decode_access_token(token: str) -> int | None:
    try:
        user_part, expiry_part, supplied_sig = token.split(".", 2)
        payload = f"{user_part}.{expiry_part}"
        expected_sig = hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected_sig, supplied_sig):
            return None
        if int(expiry_part) < int(time.time()):
            return None
        user_id = int(user_part)
        return user_id if user_id > 0 else None
    except (ValueError, TypeError):
        return None
