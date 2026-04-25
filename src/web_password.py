"""Web password persistence and session token helpers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

PASSWORD_FILE_DIR = ".easydataset"
PASSWORD_FILE_NAME = "web_password.json"
TOKEN_MAX_AGE_SECONDS = 12 * 60 * 60


@dataclass(slots=True)
class WebPasswordRecord:
    password_hash: str
    salt: str
    token_secret: str


def get_password_file(data_root: Path) -> Path:
    root = data_root.expanduser().resolve()
    return root / PASSWORD_FILE_DIR / PASSWORD_FILE_NAME


def get_web_password_record(data_root: Path) -> WebPasswordRecord | None:
    password_file = get_password_file(data_root)
    if not password_file.exists():
        return None
    payload = json.loads(password_file.read_text(encoding="utf-8"))
    return WebPasswordRecord(
        password_hash=str(payload["password_hash"]),
        salt=str(payload["salt"]),
        token_secret=str(payload["token_secret"]),
    )


def set_web_password(data_root: Path, password: str) -> Path:
    normalized_password = password.strip()
    if not normalized_password:
        raise ValueError("Password must not be empty.")

    password_file = get_password_file(data_root)
    password_file.parent.mkdir(parents=True, exist_ok=True)
    salt = secrets.token_bytes(16)
    token_secret = secrets.token_bytes(32)
    payload = {
        "password_hash": _hash_password(normalized_password, salt),
        "salt": base64.urlsafe_b64encode(salt).decode("ascii"),
        "token_secret": base64.urlsafe_b64encode(token_secret).decode("ascii"),
    }
    password_file.write_text(json.dumps(payload, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
    return password_file


def clear_web_password(data_root: Path) -> bool:
    password_file = get_password_file(data_root)
    if not password_file.exists():
        return False
    password_file.unlink()
    return True


def verify_web_password(data_root: Path, password: str) -> bool:
    record = get_web_password_record(data_root)
    if record is None:
        return True
    salt = base64.urlsafe_b64decode(record.salt.encode("ascii"))
    expected_hash = _hash_password(password, salt)
    return hmac.compare_digest(expected_hash, record.password_hash)


def issue_web_token(data_root: Path) -> str:
    record = get_web_password_record(data_root)
    if record is None:
        raise ValueError("Web password is not configured.")

    timestamp = str(int(time.time()))
    nonce = secrets.token_hex(12)
    message = f"{timestamp}:{nonce}".encode("utf-8")
    secret = base64.urlsafe_b64decode(record.token_secret.encode("ascii"))
    signature = hmac.new(secret, message, hashlib.sha256).hexdigest()
    return f"{timestamp}.{nonce}.{signature}"


def verify_web_token(data_root: Path, token: str | None) -> bool:
    if not token:
        return False

    record = get_web_password_record(data_root)
    if record is None:
        return True

    try:
        timestamp_text, nonce, signature = token.split(".", 2)
        timestamp = int(timestamp_text)
    except (ValueError, TypeError):
        return False

    if time.time() - timestamp > TOKEN_MAX_AGE_SECONDS:
        return False

    message = f"{timestamp}:{nonce}".encode("utf-8")
    secret = base64.urlsafe_b64decode(record.token_secret.encode("ascii"))
    expected_signature = hmac.new(secret, message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature, expected_signature)


def _hash_password(password: str, salt: bytes) -> str:
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return base64.urlsafe_b64encode(derived).decode("ascii")
