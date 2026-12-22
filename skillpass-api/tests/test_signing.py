import copy

import pytest

from app.services.signing import (
    canonicalize,
    decrypt_private_key,
    encrypt_private_key,
    generate_keypair,
    new_master_key,
    sign_payload,
    verify_signature,
)

PAYLOAD = {
    "id": "urn:uuid:1",
    "issuer": "did:web:example.test:issuers:uni",
    "validFrom": "2026-12-20T00:00:00Z",
    "credentialSubject": {"name": "Amina Okoro", "skill": "Data Analysis", "score": 87},
}


def test_canonicalization_ignores_key_order():
    a = {"b": 1, "a": {"y": 2, "x": 3}}
    b = {"a": {"x": 3, "y": 2}, "b": 1}
    assert canonicalize(a) == canonicalize(b)


def test_floats_rejected():
    with pytest.raises(ValueError):
        canonicalize({"score": 87.5})


def test_sign_and_verify_roundtrip():
    priv, pub = generate_keypair()
    sig = sign_payload(PAYLOAD, priv)
    assert verify_signature(PAYLOAD, sig, pub)


def test_tampered_payload_fails():
    priv, pub = generate_keypair()
    sig = sign_payload(PAYLOAD, priv)
    tampered = copy.deepcopy(PAYLOAD)
    tampered["credentialSubject"]["score"] = 99
    assert not verify_signature(tampered, sig, pub)


def test_wrong_key_fails():
    priv, _ = generate_keypair()
    _, other_pub = generate_keypair()
    assert not verify_signature(PAYLOAD, sign_payload(PAYLOAD, priv), other_pub)


def test_garbage_signature_fails():
    _, pub = generate_keypair()
    assert not verify_signature(PAYLOAD, "not-a-signature", pub)


def test_private_key_encryption_roundtrip():
    master = new_master_key()
    priv, _ = generate_keypair()
    blob = encrypt_private_key(priv, master, "key-1")
    assert decrypt_private_key(blob, master, "key-1") == priv


def test_private_key_bound_to_key_id():
    master = new_master_key()
    priv, _ = generate_keypair()
    blob = encrypt_private_key(priv, master, "key-1")
    with pytest.raises(ValueError):
        decrypt_private_key(blob, master, "key-2")


def test_private_key_wrong_master_fails():
    priv, _ = generate_keypair()
    blob = encrypt_private_key(priv, new_master_key(), "key-1")
    with pytest.raises(ValueError):
        decrypt_private_key(blob, new_master_key(), "key-1")
