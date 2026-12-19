"""Provision unrelated ephemeral keys for one loopback stack."""
import base64
from pathlib import Path
import secrets


def configure(env, public_file=None):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    if not env.get("MASKING_BUNDLE_SIGNING_KEY"):
        key = Ed25519PrivateKey.generate()
        env["MASKING_BUNDLE_SIGNING_KEY"] = base64.urlsafe_b64encode(key.private_bytes_raw()).decode()
        public = base64.urlsafe_b64encode(key.public_key().public_bytes_raw()).decode()
        if public_file:
            path = Path(public_file)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(public + "\n", encoding="ascii")
        env["MASKING_BUNDLE_VERIFY_KEY"] = public
    env.setdefault("MASKING_FEEDBACK_KEY", secrets.token_urlsafe(32) + "=")
    env.setdefault("MASKING_HMAC_SECRET", secrets.token_urlsafe(32))
    env.setdefault("MASKING_REVIEW_SECRET", secrets.token_urlsafe(32))
