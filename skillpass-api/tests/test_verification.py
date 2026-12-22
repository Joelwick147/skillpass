from datetime import datetime, timedelta, timezone

from app.services.signing import generate_keypair, sign_payload
from app.services.verification import (
    Status,
    credential_status,
    filter_claims,
    overall_status,
    share_status,
)

NOW = datetime(2027, 1, 1, tzinfo=timezone.utc)


def make(valid_until=None):
    priv, pub = generate_keypair()
    payload = {
        "id": "urn:uuid:1",
        "validFrom": "2026-12-20T00:00:00Z",
        "validUntil": valid_until,
        "credentialSubject": {"skill": "SQL"},
    }
    return payload, sign_payload(payload, priv), pub


def status(payload, sig, pub, **kw):
    args = dict(revoked_at=None, issuer_suspended=False, now=NOW)
    args.update(kw)
    return credential_status(payload=payload, signature=sig, public_key=pub, **args)


def test_valid():
    p, s, k = make()
    assert status(p, s, k) == Status.valid


def test_tampered_is_invalid():
    p, s, k = make()
    p["credentialSubject"]["skill"] = "Rocket Science"
    assert status(p, s, k) == Status.invalid


def test_missing_key_is_invalid():
    p, s, _ = make()
    assert status(p, s, None) == Status.invalid


def test_revoked():
    p, s, k = make()
    assert status(p, s, k, revoked_at=NOW) == Status.revoked


def test_suspended_issuer_counts_as_revoked():
    p, s, k = make()
    assert status(p, s, k, issuer_suspended=True) == Status.revoked


def test_declined_is_not_valid():
    p, s, k = make()
    assert status(p, s, k, declined_at=NOW) == Status.revoked


def test_expired():
    p, s, k = make("2026-12-31T00:00:00Z")
    assert status(p, s, k) == Status.expired


def test_future_expiry_is_valid():
    p, s, k = make("2027-06-01T00:00:00Z")
    assert status(p, s, k) == Status.valid


def test_tampered_beats_revoked():
    p, s, k = make()
    p["credentialSubject"]["skill"] = "x"
    assert status(p, s, k, revoked_at=NOW) == Status.invalid


def test_overall_is_worst():
    assert overall_status([Status.valid, Status.expired]) == Status.expired
    assert overall_status([Status.expired, Status.revoked, Status.valid]) == Status.revoked
    assert overall_status([Status.revoked, Status.invalid]) == Status.invalid
    assert overall_status([Status.valid]) == Status.valid
    assert overall_status([]) == Status.invalid


def test_share_status():
    assert share_status(revoked_at=None, expires_at=None, now=NOW) is None
    assert share_status(revoked_at=NOW, expires_at=None, now=NOW) == Status.revoked
    assert share_status(revoked_at=None, expires_at=NOW - timedelta(seconds=1), now=NOW) == Status.expired
    assert share_status(revoked_at=None, expires_at=NOW + timedelta(days=1), now=NOW) is None


def test_filter_claims_hides_undisclosed():
    claims = {"name": "Amina", "dob": "2001-01-01", "degree": "BSc"}
    assert filter_claims(claims, ["name", "degree", "missing"]) == {"name": "Amina", "degree": "BSc"}
    assert filter_claims(claims, []) == {}
