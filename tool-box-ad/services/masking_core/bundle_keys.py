"""Managed key loading for the approved policy transport, using library primitives."""
import base64
import binascii
import os
from pathlib import Path


def decode_key(value):
    try:
        key = base64.b64decode(value, altchars=b"-_", validate=True)
    except (TypeError, ValueError, binascii.Error) as exc:
        raise ValueError("Invalid masking key encoding") from exc
    if len(key) != 32:
        raise ValueError("A 32-byte masking key is required")
    return key


def signing_key():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    raw = os.getenv("MASKING_BUNDLE_SIGNING_KEY", "").strip()
    if not raw:
        raise ValueError("Policy bundle signing key is not configured")
    return Ed25519PrivateKey.from_private_bytes(decode_key(raw))


def verification_key():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    raw = os.getenv("MASKING_BUNDLE_VERIFY_KEY", "").strip()
    key_file = os.getenv("MASKING_BUNDLE_VERIFY_KEY_FILE", "").strip()
    if not raw and key_file:
        raw = Path(key_file).read_text(encoding="ascii").strip()
    if not raw:
        raise ValueError("Policy bundle verification key is not configured")
    return Ed25519PublicKey.from_public_bytes(decode_key(raw))
