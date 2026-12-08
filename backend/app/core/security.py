from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import settings


def _derive_fernet(secret_material: str) -> Fernet:
    digest = hashlib.sha256(secret_material.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _load_or_create_key_material() -> str:
    """
    Loads encryption secret from HELMOS_SECRET_KEY environment setting,
    or falls back to an external key file stored outside SQLite (data/.helmos.key).
    """
    env_secret = (settings.helmos_secret_key or os.environ.get("HELMOS_SECRET_KEY", "")).strip()
    if env_secret:
        return env_secret

    key_file: Path = settings.data_dir / ".helmos.key"
    if key_file.is_file():
        return key_file.read_text(encoding="utf-8").strip()

    generated = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
    key_file.parent.mkdir(parents=True, exist_ok=True)
    key_file.write_text(generated, encoding="utf-8")
    return generated


def _get_fernet() -> MultiFernet:
    primary = _derive_fernet(_load_or_create_key_material())
    prev_secret = (settings.helmos_previous_secret_key or os.environ.get("HELMOS_PREVIOUS_SECRET_KEY", "")).strip()
    if prev_secret:
        return MultiFernet([primary, _derive_fernet(prev_secret)])
    return MultiFernet([primary])


def encrypt_secret(plaintext: str) -> str:
    value = (plaintext or "").strip()
    if not value:
        return ""
    if value.startswith("enc:v1:"):
        return value
    token = _get_fernet().encrypt(value.encode("utf-8")).decode("ascii")
    return f"enc:v1:{token}"


def decrypt_secret(ciphertext: str) -> str:
    value = (ciphertext or "").strip()
    if not value:
        return ""
    if not value.startswith("enc:v1:"):
        return value
    token = value.removeprefix("enc:v1:").encode("ascii")
    try:
        return _get_fernet().decrypt(token).decode("utf-8")
    except InvalidToken:
        return ""


def rotate_encrypted_secret(ciphertext: str) -> str:
    value = (ciphertext or "").strip()
    if not value or not value.startswith("enc:v1:"):
        return encrypt_secret(value)
    token = value.removeprefix("enc:v1:").encode("ascii")
    rotated = _get_fernet().rotate(token).decode("ascii")
    return f"enc:v1:{rotated}"


def mask_secret(plaintext: str) -> str:
    val = (plaintext or "").strip()
    if not val:
        return ""
    if len(val) <= 8:
        return "•" * len(val)
    return f"{val[:4]}••••••••{val[-4:]}"
