"""Lightweight, zero-dependency Authentication & RBAC helper for AATHMIYA.

Uses Python stdlib `hashlib.scrypt` with random salt and `hmac.compare_digest`
for password verification, plus cryptographically random Bearer session tokens
stored in SQLite. Never stores plaintext passwords or leaks password hashes.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from typing import Any, Dict, Optional

from fastapi import Depends, Header, HTTPException

from database import get_user_by_token


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt_b64, dk_b64 = stored_hash.split("$", 2)
        if algo != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=len(expected))
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def generate_token() -> str:
    return secrets.token_urlsafe(32)


def public_user(u: Dict[str, Any]) -> Dict[str, Any]:
    """Strip secret hash before returning user to the frontend."""
    return {
        "user_id": u["user_id"],
        "email": u["email"],
        "display_name": u["display_name"],
        "telugu_label": u.get("telugu_label") or u["display_name"],
        "relation": u.get("relation") or "Family Member",
        "birth_year": u.get("birth_year"),
        "role": u.get("role", "member"),
        "bio": u.get("bio") or "",
        "allow_ai_processing": bool(u.get("allow_ai_processing", 1)),
        "linked_speaker_id": u.get("linked_speaker_id"),
        "family_id": u.get("family_id") or "FAM-DEMO",
        "created_at": u.get("created_at"),
    }


def _extract_bearer(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


def get_optional_user(authorization: Optional[str] = Header(default=None)) -> Optional[Dict[str, Any]]:
    token = _extract_bearer(authorization)
    if not token:
        return None
    user = get_user_by_token(token)
    return public_user(user) if user else None


def require_user(user: Optional[Dict[str, Any]] = Depends(get_optional_user)) -> Dict[str, Any]:
    if not user:
        raise HTTPException(status_code=401, detail="Please sign in to perform this action.")
    return user


def require_admin(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin (Family Archivist) access required.")
    return user
