"""Senhas, sessões e criptografia de credenciais de cliente."""

import base64
import hashlib
import hmac
import os
import secrets

from cryptography.fernet import Fernet


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 240_000)
    return f"pbkdf2$240000${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, rounds, salt_b64, dk_b64 = stored.split("$")
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), base64.b64decode(salt_b64), int(rounds)
        )
        return hmac.compare_digest(base64.b64encode(dk).decode(), dk_b64)
    except Exception:
        return False


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class EncryptionNotConfigured(Exception):
    """Sem DROPCRUNER_ENCRYPTION_KEY válida, nenhum segredo de
    cliente é gravado (fail-closed). Nunca derivamos chave de outro
    segredo nem guardamos token em claro."""


def encryption_configured() -> bool:
    key = os.getenv("DROPCRUNER_ENCRYPTION_KEY", "")
    if not key:
        return False
    try:
        Fernet(key.encode())
    except Exception:
        return False
    return True


def _fernet() -> Fernet:
    key = os.getenv("DROPCRUNER_ENCRYPTION_KEY", "")
    if not key:
        raise EncryptionNotConfigured(
            "DROPCRUNER_ENCRYPTION_KEY não configurada")
    try:
        return Fernet(key.encode())
    except Exception:
        raise EncryptionNotConfigured(
            "DROPCRUNER_ENCRYPTION_KEY inválida") from None


def encrypt_secret(value: str) -> str:
    if not value:
        return ""
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(value: str) -> str:
    if not value:
        return ""
    return _fernet().decrypt(value.encode()).decode()


_DUMMY_HASH = None


def dummy_password_hash() -> str:
    """Hash descartável p/ login sem conta gastar o mesmo tempo de
    verificação de uma conta real (não vaza existência por timing)."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password(secrets.token_urlsafe(24))
    return _DUMMY_HASH
