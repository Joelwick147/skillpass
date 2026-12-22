"""Ed25519 signing over canonical JSON, plus encryption of issuer private keys at rest."""
import base64
import json
import os

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _check_no_floats(value) -> None:
    """Floats have several valid textual forms (87 vs 87.0), so they are rejected.

    Send decimals as strings, for example "87.5".
    """
    if isinstance(value, float):
        raise ValueError("floats are not allowed in signed payloads; use int or str")
    if isinstance(value, dict):
        for k, v in value.items():
            if not isinstance(k, str):
                raise ValueError("payload keys must be strings")
            _check_no_floats(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            _check_no_floats(v)


def canonicalize(payload: dict) -> bytes:
    """Deterministic JSON (RFC 8785 style): sorted keys, no whitespace, UTF-8.

    Differs from full JCS only in key ordering for characters outside the
    Basic Multilingual Plane, which payload keys do not use.
    """
    _check_no_floats(payload)
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def generate_keypair() -> tuple[bytes, str]:
    """Return (raw private key bytes, base64url public key)."""
    private = Ed25519PrivateKey.generate()
    raw_private = private.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    )
    raw_public = private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return raw_private, b64e(raw_public)


def sign_payload(payload: dict, raw_private_key: bytes) -> str:
    key = Ed25519PrivateKey.from_private_bytes(raw_private_key)
    return b64e(key.sign(canonicalize(payload)))


def verify_signature(payload: dict, signature: str, public_key: str) -> bool:
    try:
        key = Ed25519PublicKey.from_public_bytes(b64d(public_key))
        key.verify(b64d(signature), canonicalize(payload))
        return True
    except (InvalidSignature, ValueError):
        return False


def encrypt_private_key(raw_private_key: bytes, master_key: str, key_id: str) -> str:
    """AES-256-GCM. `master_key` is a base64url 32-byte secret from the environment.

    `key_id` is bound as associated data so a ciphertext cannot be moved to another key row.
    """
    nonce = os.urandom(12)
    ct = AESGCM(b64d(master_key)).encrypt(nonce, raw_private_key, key_id.encode())
    return b64e(nonce + ct)


def decrypt_private_key(blob: str, master_key: str, key_id: str) -> bytes:
    raw = b64d(blob)
    try:
        return AESGCM(b64d(master_key)).decrypt(raw[:12], raw[12:], key_id.encode())
    except InvalidTag as exc:
        raise ValueError("cannot decrypt private key") from exc


def new_master_key() -> str:
    return b64e(os.urandom(32))


__all__ = [
    "b64e", "b64d", "canonicalize", "generate_keypair", "sign_payload",
    "verify_signature", "encrypt_private_key", "decrypt_private_key", "new_master_key",
]
