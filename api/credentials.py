from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet


CRED_REF_PATTERN = re.compile(r"\{\{\s*cred\.([a-zA-Z0-9_\-\.]+)\s*\}\}")
SENSITIVE_KEYS = {"api_key", "token", "password", "secret", "smtp_password", "webhook_url"}


def _key_file(data_dir: Path) -> Path:
    return data_dir / ".secret.key"


def _creds_file(data_dir: Path) -> Path:
    return data_dir / "credentials.json"


def _get_fernet(data_dir: Path) -> Fernet:
    data_dir.mkdir(parents=True, exist_ok=True)
    kf = _key_file(data_dir)
    if not kf.exists():
        kf.write_bytes(Fernet.generate_key())
    return Fernet(kf.read_bytes().strip())


def _read_store(data_dir: Path) -> list[dict[str, Any]]:
    cf = _creds_file(data_dir)
    if not cf.exists():
        return []
    try:
        data = json.loads(cf.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


def _write_store(data_dir: Path, items: list[dict[str, Any]]) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    _creds_file(data_dir).write_text(json.dumps(items, indent=2), encoding="utf-8")


def list_credentials(data_dir: Path) -> list[dict[str, Any]]:
    """Return credential metadata only — never plaintext secrets."""
    return [
        {
            "id": item.get("id"),
            "name": item.get("name"),
            "provider": item.get("provider", "generic"),
            "created_at": item.get("created_at"),
        }
        for item in _read_store(data_dir)
    ]


def save_credential(data_dir: Path, name: str, provider: str, secret: str) -> dict[str, Any]:
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Credential name is required")
    fernet = _get_fernet(data_dir)
    encrypted = fernet.encrypt(secret.encode("utf-8")).decode("utf-8")
    items = _read_store(data_dir)
    existing = next((c for c in items if c.get("name") == clean_name), None)
    record = {
        "id": existing["id"] if existing else f"cred_{uuid.uuid4().hex[:8]}",
        "name": clean_name,
        "provider": (provider or "generic").strip(),
        "encrypted_data": encrypted,
        "created_at": int(time.time()),
    }
    items = [c for c in items if c.get("id") != record["id"]]
    items.append(record)
    _write_store(data_dir, items)
    return {
        "id": record["id"],
        "name": record["name"],
        "provider": record["provider"],
        "created_at": record["created_at"],
    }


def delete_credential(data_dir: Path, cred_id: str) -> bool:
    items = _read_store(data_dir)
    remaining = [c for c in items if c.get("id") != cred_id and c.get("name") != cred_id]
    if len(remaining) == len(items):
        return False
    _write_store(data_dir, remaining)
    return True


def get_credential_secret(data_dir: Path, name_or_id: str) -> str | None:
    if not name_or_id:
        return None
    items = _read_store(data_dir)
    match = next(
        (c for c in items if c.get("name") == name_or_id or c.get("id") == name_or_id),
        None,
    )
    if not match or not match.get("encrypted_data"):
        return None
    fernet = _get_fernet(data_dir)
    return fernet.decrypt(str(match["encrypted_data"]).encode("utf-8")).decode("utf-8")


def resolve_secret_value(data_dir: Path, raw_value: str | None, credential_ref: str | None = None) -> str:
    """Resolve an explicit credential reference or {{cred.NAME}} placeholder."""
    if credential_ref:
        resolved = get_credential_secret(data_dir, credential_ref.strip())
        if resolved is not None:
            return resolved
    text = str(raw_value or "")
    if not text:
        return ""

    def _replace(match: re.Match[str]) -> str:
        secret = get_credential_secret(data_dir, match.group(1))
        return secret if secret is not None else match.group(0)

    return CRED_REF_PATTERN.sub(_replace, text)


def redact_params(params: dict[str, Any]) -> dict[str, Any]:
    """Strip sensitive values before writing step details to execution logs."""
    safe: dict[str, Any] = {}
    for key, val in (params or {}).items():
        if key.lower() in SENSITIVE_KEYS and val:
            safe[key] = "***"
        else:
            safe[key] = val
    return safe
