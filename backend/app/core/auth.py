"""Password, signed session, and API-key helpers for workspace access."""

import base64
import hashlib
import hmac
import json
import secrets
import time

from app.core.config import settings


def hash_password(password: str) -> str:
    """Hash a password with scrypt and a per-password random salt."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, salt_hex, digest_hex = stored.split("$", 2)
        if algorithm != "scrypt":
            return False
        digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1)
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def sign_session(user_id: int, tenant_id: int) -> str:
    if len(settings.auth_token_secret) < 32 or any(marker in settings.auth_token_secret for marker in ("change-this", "replace-with", "development-only")):
        raise RuntimeError("AUTH_TOKEN_SECRET must be a unique random secret with at least 32 characters")
    expires = int(time.time()) + settings.auth_token_ttl_minutes * 60
    payload = base64.urlsafe_b64encode(json.dumps({"uid": user_id, "tid": tenant_id, "exp": expires}, separators=(",", ":")).encode()).decode().rstrip("=")
    signature = hmac.new(settings.auth_token_secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def read_session(token: str) -> dict[str, int] | None:
    if len(settings.auth_token_secret) < 32 or any(marker in settings.auth_token_secret for marker in ("change-this", "replace-with", "development-only")):
        return None
    try:
        payload, signature = token.split(".", 1)
        expected = hmac.new(settings.auth_token_secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return None
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if int(data["exp"]) <= int(time.time()):
            return None
        return {"user_id": int(data["uid"]), "tenant_id": int(data["tid"])}
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


def new_api_key() -> str:
    return "ga_live_" + secrets.token_urlsafe(32)


def api_key_digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()
