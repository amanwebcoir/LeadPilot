"""
API key encryption/decryption utilities for LeadPilot.

Uses Fernet symmetric encryption. The secret key comes from
LEADPILOT_ENCRYPTION_KEY in the environment. If missing, a temporary
key is generated and printed as a warning (the app will not crash, but
encrypted keys stored with the temp key cannot be decrypted after restart).
"""

import logging
import os

from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger(__name__)


def _get_fernet() -> Fernet:
    key = (os.getenv("LEADPILOT_ENCRYPTION_KEY") or "").strip()
    if not key:
        key = Fernet.generate_key().decode()
        logger.warning(
            "LEADPILOT_ENCRYPTION_KEY not set. Generated a temporary key. "
            "Set LEADPILOT_ENCRYPTION_KEY=%s in your .env file to persist encrypted keys.",
            key,
        )
        os.environ["LEADPILOT_ENCRYPTION_KEY"] = key
        return Fernet(key.encode())
    try:
        return Fernet(key.encode() if isinstance(key, str) else key)
    except Exception:
        new_key = Fernet.generate_key().decode()
        logger.warning(
            "LEADPILOT_ENCRYPTION_KEY value is invalid. Generated a temporary key. "
            "Set LEADPILOT_ENCRYPTION_KEY=%s in your .env file.",
            new_key,
        )
        os.environ["LEADPILOT_ENCRYPTION_KEY"] = new_key
        return Fernet(new_key.encode())


def encrypt_key(plaintext: str) -> str:
    """Encrypt a plaintext API key to a base64 Fernet token string."""
    if not plaintext:
        return ""
    return _get_fernet().encrypt(plaintext.encode()).decode()


def decrypt_key(token: str) -> str:
    """Decrypt a Fernet token string back to a plaintext API key."""
    if not token:
        return ""
    try:
        return _get_fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        logger.warning("Failed to decrypt API key token — the encryption key may have changed.")
        return ""
    except Exception as e:
        logger.warning("Decrypt error: %s", e)
        return ""


def mask_key(plaintext: str) -> str:
    """Return a masked version: first 4 chars + '...' + last 4 chars."""
    if not plaintext:
        return ""
    if len(plaintext) <= 8:
        return "****"
    return plaintext[:4] + "..." + plaintext[-4:]
