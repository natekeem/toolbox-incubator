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


def verify_approved_bundle(bundle, *, require_current_pin=False):
    from services.masking_core.compiler import verify_policy_bundle_integrity

    subject = os.getenv("MASKING_BUNDLE_SUBJECT", "").strip()
    if not subject:
        raise ValueError("MASKING_BUNDLE_SUBJECT must be provisioned for approved bundles")
    ok, reason = verify_policy_bundle_integrity(
        bundle, public_key=verification_key(), require_signature=True,
        expected_issuer=os.getenv("MASKING_BUNDLE_ISSUER", "toolbox"),
        expected_subject=subject,
    )
    if not ok:
        raise ValueError(f"Policy bundle verification failed: {reason}")
    if require_current_pin:
        expected = os.getenv("MASKING_BUNDLE_POLICY_SHA256", "").strip()
        if expected != bundle["approval"]["policy_sha256"]:
            raise ValueError("The approved bundle does not match the provisioned current policy hash")
    return subject
