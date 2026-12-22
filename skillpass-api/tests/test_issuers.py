import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.audit import AuditLog
from app.models.enums import UserRole
from app.models.issuer import IssuerKey
from app.models.user import User
from app.services.signing import decrypt_private_key, sign_payload, verify_signature

PW = "correct-horse-battery"


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def register(client, email, role):
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PW, "full_name": "Test User", "role": role},
    )
    assert r.status_code == 201, r.text
    return r.json()["access_token"]


@pytest.fixture()
def admin_token(client, db):
    db.add(User(email="admin@example.com", full_name="Admin", role=UserRole.admin.value,
                password_hash=hash_password(PW)))
    db.flush()
    r = client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": PW})
    return r.json()["access_token"]


@pytest.fixture()
def issuer_token(client):
    return register(client, "lecturer@example.com", "issuer")


def apply(client, token, name="University of Lagos", domain="unilag.edu.ng"):
    return client.post("/api/v1/issuers/apply", json={"name": name, "domain": domain}, headers=auth(token))


def approve(client, admin_token, issuer_id, domain_verified=True):
    return client.post(
        f"/api/v1/admin/issuers/{issuer_id}/approve",
        json={"domain_verified": domain_verified}, headers=auth(admin_token),
    )


TEMPLATE = {
    "name": "Hackathon Winner",
    "claim_fields": [
        {"key": "student_name", "label": "Name"},
        {"key": "place", "label": "Place", "type": "integer", "required": False},
    ],
}


def test_apply_creates_pending_issuer(client, issuer_token):
    r = apply(client, issuer_token, domain="https://UniLag.edu.ng/about")
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "pending" and body["domain"] == "unilag.edu.ng"
    assert body["did"].startswith("did:web:") and body["did"].endswith(":issuers:" + body["slug"])
    assert body["dns_record_value"].startswith("skillpass-verify=")
    assert body["domain_verified"] is False


def test_apply_rules(client, issuer_token):
    student = register(client, "stud@example.com", "student")
    assert apply(client, student).status_code == 403
    assert apply(client, issuer_token).status_code == 201
    assert apply(client, issuer_token, domain="other.edu.ng").status_code == 409
    other = register(client, "other@example.com", "issuer")
    assert apply(client, other, name="Copycat").status_code == 409  # same domain
    assert apply(client, other, name="Copycat", domain="not a domain").status_code == 422


def test_registry_lists_only_approved(client, issuer_token, admin_token):
    iid = apply(client, issuer_token).json()["id"]
    assert client.get("/api/v1/issuers").json() == []
    assert approve(client, admin_token, iid).status_code == 200
    listed = client.get("/api/v1/issuers").json()
    assert len(listed) == 1 and listed[0]["verified"] is True
    assert "id" not in listed[0] and "owner_email" not in listed[0]


def test_only_admin_can_decide(client, issuer_token):
    iid = apply(client, issuer_token).json()["id"]
    assert approve(client, issuer_token, iid).status_code == 403
    student = register(client, "stud@example.com", "student")
    assert approve(client, student, iid).status_code == 403
    assert client.post(f"/api/v1/admin/issuers/{iid}/approve", json={}).status_code == 401


def test_approval_generates_working_encrypted_key(client, db, issuer_token, admin_token):
    iid = apply(client, issuer_token).json()["id"]
    r = approve(client, admin_token, iid)
    assert r.status_code == 200 and r.json()["status"] == "approved"

    key = db.scalar(select(IssuerKey))
    assert key.key_id.endswith("#key-1")
    assert key.private_key_enc not in r.text and key.private_key_enc != key.public_key
    raw = decrypt_private_key(key.private_key_enc, get_settings().key_encryption_secret, key.key_id)
    sig = sign_payload({"a": 1}, raw)
    assert verify_signature({"a": 1}, sig, key.public_key)

    # approving twice is rejected and does not create a second key
    assert approve(client, admin_token, iid).status_code == 409
    assert len(db.scalars(select(IssuerKey)).all()) == 1


def test_did_document(client, issuer_token, admin_token):
    created = apply(client, issuer_token).json()
    slug = created["slug"]
    assert client.get(f"/issuers/{slug}/did.json").status_code == 404  # pending
    approve(client, admin_token, created["id"])
    r = client.get(f"/issuers/{slug}/did.json")
    assert r.status_code == 200
    doc = r.json()
    assert doc["id"] == created["did"]
    method = doc["verificationMethod"][0]
    assert method["publicKeyJwk"]["crv"] == "Ed25519"
    assert doc["assertionMethod"] == [method["id"]]
    assert "private" not in r.text.lower().replace("publickeyjwk", "")


def test_templates_require_approved_issuer(client, issuer_token, admin_token):
    # no issuer profile
    assert client.post("/api/v1/templates", json=TEMPLATE, headers=auth(issuer_token)).status_code == 403
    iid = apply(client, issuer_token).json()["id"]
    # pending
    assert client.post("/api/v1/templates", json=TEMPLATE, headers=auth(issuer_token)).status_code == 403
    approve(client, admin_token, iid)
    r = client.post("/api/v1/templates", json=TEMPLATE, headers=auth(issuer_token))
    assert r.status_code == 201
    assert r.json()["vc_type"] == "HackathonWinnerCredential" and r.json()["is_system"] is False
    assert client.post("/api/v1/templates", json=TEMPLATE, headers=auth(issuer_token)).status_code == 409


def test_template_validation(client, issuer_token, admin_token):
    approve(client, admin_token, apply(client, issuer_token).json()["id"])
    bad_key = {**TEMPLATE, "claim_fields": [{"key": "Bad Key", "label": "x"}]}
    dup = {**TEMPLATE, "claim_fields": [{"key": "a", "label": "A"}, {"key": "a", "label": "B"}]}
    empty = {**TEMPLATE, "claim_fields": []}
    for body in (bad_key, dup, empty):
        assert client.post("/api/v1/templates", json=body, headers=auth(issuer_token)).status_code == 422


def test_four_system_templates_visible(client, issuer_token):
    r = client.get("/api/v1/templates", headers=auth(issuer_token))
    names = {t["name"] for t in r.json() if t["is_system"]}
    assert names == {
        "Academic course completion", "Professional skill certificate",
        "Workshop attendance", "Bootcamp completion",
    }
    student = register(client, "stud@example.com", "student")
    assert client.get("/api/v1/templates", headers=auth(student)).status_code == 403


def test_suspend_blocks_issuer_and_reinstate_reuses_key(client, db, issuer_token, admin_token):
    iid = apply(client, issuer_token).json()["id"]
    approve(client, admin_token, iid)
    s = client.post(f"/api/v1/admin/issuers/{iid}/suspend",
                    json={"reason": "key compromise"}, headers=auth(admin_token))
    assert s.status_code == 200 and s.json()["status"] == "suspended"
    assert client.post("/api/v1/templates", json=TEMPLATE, headers=auth(issuer_token)).status_code == 403
    assert client.get("/api/v1/issuers").json() == []

    assert approve(client, admin_token, iid).status_code == 200  # reinstate
    assert len(db.scalars(select(IssuerKey)).all()) == 1
    assert client.post("/api/v1/templates", json=TEMPLATE, headers=auth(issuer_token)).status_code == 201


def test_reject_is_final(client, issuer_token, admin_token):
    iid = apply(client, issuer_token).json()["id"]
    r = client.post(f"/api/v1/admin/issuers/{iid}/reject",
                    json={"reason": "not a real school"}, headers=auth(admin_token))
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    assert approve(client, admin_token, iid).status_code == 409


def test_decisions_are_audited(client, db, issuer_token, admin_token):
    iid = apply(client, issuer_token).json()["id"]
    approve(client, admin_token, iid)
    client.post(f"/api/v1/admin/issuers/{iid}/suspend",
                json={"reason": "test"}, headers=auth(admin_token))
    actions = {r.action for r in db.scalars(select(AuditLog))}
    assert {"issuer.apply", "issuer.approve", "issuer.key_created", "issuer.suspend"} <= actions
    dump = " ".join(str(r.metadata_) for r in db.scalars(select(AuditLog)))
    assert "lecturer@example.com" not in dump
