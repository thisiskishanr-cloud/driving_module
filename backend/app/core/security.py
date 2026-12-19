"""Password hashing and JWT encoding."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta

import bcrypt
import jwt

from app.core.config import settings
from app.core.errors import AuthError


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt(rounds=settings.bcrypt_rounds)).decode()


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(*, user_id: uuid.UUID, role: str, branch_id: uuid.UUID, now: datetime) -> str:
    payload = {
        "sub": str(user_id),
        "role": role,
        "branch_id": str(branch_id),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_ttl_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError:
        raise AuthError("AUTH_TOKEN_EXPIRED", "Session expired; please log in again.") from None
    except jwt.PyJWTError:
        raise AuthError("AUTH_TOKEN_INVALID", "Invalid authentication token.") from None
