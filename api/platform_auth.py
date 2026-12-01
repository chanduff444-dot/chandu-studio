from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
import uuid
from pathlib import Path
from typing import Any


VALID_ROLES = {"owner", "admin", "member"}


def _users_file(data_dir: Path) -> Path:
    return data_dir / "users.json"


def _tokens_file(data_dir: Path) -> Path:
    return data_dir / "tokens.json"


def _read_list(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


def _write_list(path: Path, items: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items, indent=2), encoding="utf-8")


def _hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    used_salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), used_salt.encode("utf-8"), 100_000).hex()
    return used_salt, digest


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def register_user(data_dir: Path, email: str, password: str, role: str | None = None) -> dict[str, Any]:
    clean_email = email.strip().lower()
    if not clean_email or "@" not in clean_email:
        raise ValueError("Valid email is required")
    if len(password or "") < 6:
        raise ValueError("Password must be at least 6 characters")

    users = _read_list(_users_file(data_dir))
    if any(u.get("email") == clean_email for u in users):
        raise ValueError("User already exists")

    assigned_role = (role or ("owner" if not users else "member")).strip().lower()
    if assigned_role not in VALID_ROLES:
        assigned_role = "member"

    salt, pw_hash = _hash_password(password)
    user = {
        "id": f"usr_{uuid.uuid4().hex[:8]}",
        "email": clean_email,
        "role": assigned_role,
        "salt": salt,
        "password_hash": pw_hash,
        "created_at": int(time.time()),
    }
    users.append(user)
    _write_list(_users_file(data_dir), users)
    return {"id": user["id"], "email": user["email"], "role": user["role"], "created_at": user["created_at"]}


def list_users(data_dir: Path) -> list[dict[str, Any]]:
    return [
        {"id": u.get("id"), "email": u.get("email"), "role": u.get("role"), "created_at": u.get("created_at")}
        for u in _read_list(_users_file(data_dir))
    ]


def authenticate_user(data_dir: Path, email: str, password: str) -> dict[str, Any] | None:
    clean_email = email.strip().lower()
    users = _read_list(_users_file(data_dir))
    user = next((u for u in users if u.get("email") == clean_email), None)
    if not user:
        return None
    _, check_hash = _hash_password(password, salt=str(user.get("salt", "")))
    if not hmac.compare_digest(check_hash, str(user.get("password_hash", ""))):
        return None
    return {"id": user["id"], "email": user["email"], "role": user["role"]}


def create_api_token(data_dir: Path, name: str, role: str = "admin", user_id: str | None = None) -> dict[str, Any]:
    clean_name = (name or "api-token").strip()
    raw_token = f"cs_{secrets.token_urlsafe(24)}"
    tokens = _read_list(_tokens_file(data_dir))
    record = {
        "id": f"tok_{uuid.uuid4().hex[:8]}",
        "name": clean_name,
        "role": role if role in VALID_ROLES else "member",
        "user_id": user_id,
        "token_hash": _hash_token(raw_token),
        "prefix": raw_token[:10],
        "created_at": int(time.time()),
    }
    tokens.append(record)
    _write_list(_tokens_file(data_dir), tokens)
    return {
        "id": record["id"],
        "name": record["name"],
        "role": record["role"],
        "prefix": record["prefix"],
        "token": raw_token,
        "created_at": record["created_at"],
    }


def list_api_tokens(data_dir: Path) -> list[dict[str, Any]]:
    return [
        {
            "id": t.get("id"),
            "name": t.get("name"),
            "role": t.get("role"),
            "prefix": t.get("prefix"),
            "created_at": t.get("created_at"),
        }
        for t in _read_list(_tokens_file(data_dir))
    ]


def delete_api_token(data_dir: Path, token_id: str) -> bool:
    tokens = _read_list(_tokens_file(data_dir))
    remaining = [t for t in tokens if t.get("id") != token_id]
    if len(remaining) == len(tokens):
        return False
    _write_list(_tokens_file(data_dir), remaining)
    return True


def verify_api_token(data_dir: Path, raw_token: str | None) -> dict[str, Any] | None:
    if not raw_token:
        return None
    hashed = _hash_token(raw_token.strip())
    for item in _read_list(_tokens_file(data_dir)):
        if hmac.compare_digest(str(item.get("token_hash", "")), hashed):
            return {"id": item.get("id"), "name": item.get("name"), "role": item.get("role"), "user_id": item.get("user_id")}
    return None


def auth_required() -> bool:
    return os.environ.get("CHANDU_REQUIRE_AUTH", "").strip().lower() in {"1", "true", "yes"}
