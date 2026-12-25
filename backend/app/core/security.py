"""Password / PIN hashing and access tokens."""
from __future__ import annotations

from datetime import timedelta

import jwt
from pwdlib import PasswordHash

from .config import get_settings
from .db import utcnow

_hasher = PasswordHash.recommended()  # Argon2id


def hash_secret(secret: str) -> str:
    return _hasher.hash(secret)


def verify_secret(secret: str, hashed: str) -> bool:
    try:
        return _hasher.verify(secret, hashed)
    except Exception:
        return False


def create_token(user_id: str, role: str) -> str:
    s = get_settings()
    now = utcnow()
    payload = {"sub": user_id, "role": role, "iat": now, "exp": now + timedelta(minutes=s.access_token_minutes)}
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> dict:
    return jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
