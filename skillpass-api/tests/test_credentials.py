from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.security import hash_password
from app.models.audit import AuditLog
from app.models.credential import Credential
from app.models.enums import UserRole
from app.models.issuer import Issuer, IssuerKey
from app.models.user import User
from app.services.signing import verify_signature

PW = "correct-horse-battery"
STUDENT_EMAIL = "amina@example.com"
SKILL = "Professional skill certificate"
CLAIMS = {
    "student_name": "Amina Okoro", "skill": "Data Analysis", "level": "Proficient",
    "assessment_score": 87, "certified_date": "2026-12-01",
}
EVIDENCE = "https://example.com/proof/1"


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def register(client, email, role):
    r = client.post("/api/v1/auth/register",
                    json={"email": email, "password": PW, "full_name": "T User", "role": role})
    assert r.status_code == 201, r.text
    return r.json()["access_token"]


@pytest.fixture()
def admin(client, db):
    db.add(User(email="admin@example.com", full_name="Admin", role=UserRole.admin.value,
                password_hash=hash_password(PW)))
    db.flush()
    return client.post("/api/v1/auth/login",
                       json={"email": "admin@example.com", "password": PW}).json()["access_token"]


def make_issuer(client, admin, email="lect@example.com", domain="unilag.edu.ng", name="UniLag"):
    token = register(client, email, "issuer")
    iid = client.post("/api/v1/issuers/apply", json={"name": name, "domain": domain},
                      headers=auth(token)).json()["id"]
    r = client.post(f"/api/v1/admin/issuers/{iid}/approve", json={"domain_verified": True},
                    headers=auth(admin))
    assert r.status_code == 200
    return token, iid


@pytest.fixture()
def issuer(client, admin):
    return make_issuer(client, admin)


@pytest.fixture()
def student(client):
    return register(client, STUDENT_EMAIL, "student")


def template_id(client, token, name=SKILL):
    return next(t["id"] for t in client.get("/api/v1/templates", headers=auth(token)).json()
                if t["name"] == name)


def issue(client, token, **over):
    body = {"student_email": STUDENT_EMAIL, "template_id": template_id(client, token),
            "claims": CLAIMS, "evidence_url": EVIDENCE, **over}
    return client.post("/api/v1/credentials/issue", json=body, headers=auth(token))


def token_from(link):
    return link.rsplit("/", 1)[1]


def test_issue_signs_and_returns_link_once(client, db, issuer):
    r = issue(client, issuer[0])
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "pending" and "/claim/" in body["claim_link"]
    listed = client.get("/api/v1/credentials/issued", headers=auth(issuer[0])).json()
    assert listed[0]["claim_link"] is None  # the link is never shown again

    cred = db.scalar(select(Credential))
    key = db.scalar(select(IssuerKey).where(IssuerKey.key_id == cred.key_id))
    assert verify_signature(cred.payload_json, cred.signature, key.public_key)
    assert STUDENT_EMAIL not in str(cred.payload_json)
    assert cred.payload_json["credentialSubject"]["skill"] == "Data Analysis"
    assert cred.payload_json["issuer"].startswith("did:web:")
    assert cred.claim_token_hash and token_from(body["claim_link"]) != cred.claim_token_hash


def test_raw_claim_link_never_in_audit(client, db, issuer):
    link = issue(client, issuer[0]).json()["claim_link"]
    token = token_from(link)
    rows = db.scalars(select(AuditLog).where(AuditLog.action == "credential.issued")).all()
    assert len(rows) == 1
    meta = rows[0].metadata_
    assert meta["claim_token_prefix"] == token[:8] and len(meta["claim_token_hash"]) == 64
    dump = str(meta) + str(rows[0].ip_hash)
    assert token not in dump and link not in dump and STUDENT_EMAIL not in dump
    assert "student_email_hash" in meta


def test_issue_validation(client, issuer):
    t = issuer[0]
    bad = [
        {"claims": {k: v for k, v in CLAIMS.items() if k != "skill"}},
        {"claims": {**CLAIMS, "extra": "x"}},
        {"claims": {**CLAIMS, "assessment_score": "87"}},
        {"claims": {**CLAIMS, "assessment_score": True}},
        {"claims": {**CLAIMS, "certified_date": "01/12/2026"}},
        {"evidence_url": None},  # this template requires evidence
        {"evidence_url": "http://insecure.example.com"},
        {"valid_until": "2020-01-01T00:00:00Z"},
    ]
    for over in bad:
        assert issue(client, t, **over).status_code == 422, over


def test_duplicate_prevented(client, issuer):
    assert issue(client, issuer[0]).status_code == 201
    assert issue(client, issuer[0]).status_code == 409
    assert issue(client, issuer[0], evidence_url="https://example.com/proof/2").status_code == 201


def test_only_approved_issuers_issue(client, admin, student):
    pending = register(client, "p@example.com", "issuer")
    r = client.post("/api/v1/credentials/issue", headers=auth(pending), json={
        "student_email": STUDENT_EMAIL, "template_id": template_id(client, pending),
        "claims": CLAIMS, "evidence_url": EVIDENCE})
    assert r.status_code == 403
    assert client.post("/api/v1/credentials/issue", headers=auth(student), json={}).status_code == 403


def test_cannot_use_another_issuers_template(client, admin, issuer):
    other, _ = make_issuer(client, admin, "o@example.com", "other.edu.ng", "Other")
    tpl = client.post("/api/v1/templates", headers=auth(other), json={
        "name": "Secret", "claim_fields": [{"key": "a", "label": "A"}]}).json()["id"]
    r = client.post("/api/v1/credentials/issue", headers=auth(issuer[0]), json={
        "student_email": STUDENT_EMAIL, "template_id": tpl, "claims": {"a": "x"}})
    assert r.status_code == 404


def test_claim_and_accept_flow(client, issuer, student):
    link = issue(client, issuer[0]).json()["claim_link"]
    token = token_from(link)

    preview = client.get(f"/api/v1/claims/{token}", headers=auth(student))
    assert preview.status_code == 200 and preview.json()["issuer"]["name"] == "UniLag"
    incoming = client.get("/api/v1/wallet/incoming", headers=auth(student)).json()
    assert len(incoming) == 1 and client.get("/api/v1/wallet", headers=auth(student)).json() == []

    cid = incoming[0]["id"]
    r = client.post(f"/api/v1/credentials/{cid}/accept", headers=auth(student))
    assert r.status_code == 200 and r.json()["status"] == "accepted"

    wallet = client.get("/api/v1/wallet", headers=auth(student)).json()
    assert len(wallet) == 1
    assert wallet[0]["status"] == "valid" and wallet[0]["claims"]["skill"] == "Data Analysis"
    fields = {f["key"]: f for f in wallet[0]["claim_fields"]}
    assert fields["skill"]["label"] == "Skill" and fields["skill"]["shareable"] is True
    assert client.get(f"/api/v1/wallet/{cid}", headers=auth(student)).status_code == 200

    # single use
    assert client.get(f"/api/v1/claims/{token}", headers=auth(student)).status_code == 404
    assert client.post(f"/api/v1/credentials/{cid}/accept", headers=auth(student)).status_code == 409


def test_other_students_cannot_see_or_accept(client, issuer, student):
    link = issue(client, issuer[0]).json()["claim_link"]
    cid = client.get("/api/v1/wallet/incoming", headers=auth(student)).json()[0]["id"]
    stranger = register(client, "eve@example.com", "student")
    assert client.get(f"/api/v1/claims/{token_from(link)}", headers=auth(stranger)).status_code == 404
    assert client.post(f"/api/v1/credentials/{cid}/accept", headers=auth(stranger)).status_code == 404
    assert client.get("/api/v1/wallet/incoming", headers=auth(stranger)).json() == []
    assert client.get("/api/v1/claims/not-a-token", headers=auth(student)).status_code == 404


def test_decline_is_terminal(client, issuer, student):
    issue(client, issuer[0])
    cid = client.get("/api/v1/wallet/incoming", headers=auth(student)).json()[0]["id"]
    r = client.post(f"/api/v1/credentials/{cid}/reject", headers=auth(student))
    assert r.status_code == 200 and r.json()["status"] == "declined"
    assert client.post(f"/api/v1/credentials/{cid}/accept", headers=auth(student)).status_code == 409
    assert client.get("/api/v1/wallet", headers=auth(student)).json() == []
    assert client.get("/api/v1/wallet/incoming", headers=auth(student)).json() == []
    row = client.get("/api/v1/credentials/issued", headers=auth(issuer[0])).json()[0]
    assert row["status"] == "declined" and row["declined_at"]
    assert client.post(f"/api/v1/credentials/{cid}/revoke", headers=auth(issuer[0]),
                       json={"reason": "no longer needed"}).status_code == 409


def test_revoke_keeps_credential_visible(client, admin, issuer, student):
    issue(client, issuer[0])
    cid = client.get("/api/v1/wallet/incoming", headers=auth(student)).json()[0]["id"]
    client.post(f"/api/v1/credentials/{cid}/accept", headers=auth(student))

    other, _ = make_issuer(client, admin, "o@example.com", "other.edu.ng", "Other")
    assert client.post(f"/api/v1/credentials/{cid}/revoke", headers=auth(other),
                       json={"reason": "not mine"}).status_code == 404

    r = client.post(f"/api/v1/credentials/{cid}/revoke", headers=auth(issuer[0]),
                    json={"reason": "issued in error"})
    assert r.status_code == 200 and r.json()["status"] == "revoked"
    item = client.get("/api/v1/wallet", headers=auth(student)).json()[0]
    assert item["status"] == "revoked" and item["revocation_reason"] == "issued in error"
    assert client.post(f"/api/v1/credentials/{cid}/revoke", headers=auth(issuer[0]),
                       json={"reason": "again"}).status_code == 409


def test_reissue_invalidates_old_link(client, issuer, student):
    first = issue(client, issuer[0]).json()
    old = token_from(first["claim_link"])
    r = client.post(f"/api/v1/credentials/{first['id']}/claim-link", headers=auth(issuer[0]))
    assert r.status_code == 200
    new = token_from(r.json()["claim_link"])
    assert new != old
    assert client.get(f"/api/v1/claims/{old}", headers=auth(student)).status_code == 404
    assert client.get(f"/api/v1/claims/{new}", headers=auth(student)).status_code == 200


def test_expired_offer(client, db, issuer, student):
    issue(client, issuer[0])
    cred = db.scalar(select(Credential))
    cred.claim_token_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.flush()
    assert client.get("/api/v1/wallet/incoming", headers=auth(student)).json() == []
    assert client.post(f"/api/v1/credentials/{cred.id}/accept", headers=auth(student)).status_code == 410


def test_tampered_credential_shows_invalid(client, db, issuer, student):
    issue(client, issuer[0])
    cid = client.get("/api/v1/wallet/incoming", headers=auth(student)).json()[0]["id"]
    client.post(f"/api/v1/credentials/{cid}/accept", headers=auth(student))
    cred = db.scalar(select(Credential))
    payload = dict(cred.payload_json)
    payload["credentialSubject"] = {**payload["credentialSubject"], "level": "Expert"}
    cred.payload_json = payload
    db.flush()
    assert client.get("/api/v1/wallet", headers=auth(student)).json()[0]["status"] == "invalid"


def test_suspended_issuer_invalidates_wallet_credentials(client, admin, issuer, student):
    issue(client, issuer[0])
    cid = client.get("/api/v1/wallet/incoming", headers=auth(student)).json()[0]["id"]
    client.post(f"/api/v1/credentials/{cid}/accept", headers=auth(student))
    client.post(f"/api/v1/admin/issuers/{issuer[1]}/suspend", headers=auth(admin),
                json={"reason": "key compromise"})
    assert client.get("/api/v1/wallet", headers=auth(student)).json()[0]["status"] == "revoked"


def test_valid_until_expires(client, issuer, student, monkeypatch):
    until = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    assert issue(client, issuer[0], valid_until=until).status_code == 201
    cid = client.get("/api/v1/wallet/incoming", headers=auth(student)).json()[0]["id"]
    client.post(f"/api/v1/credentials/{cid}/accept", headers=auth(student))
    assert client.get("/api/v1/wallet", headers=auth(student)).json()[0]["status"] == "valid"

    later = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=2)
    monkeypatch.setattr("app.services.credentials.utcnow", lambda: later)
    assert client.get("/api/v1/wallet", headers=auth(student)).json()[0]["status"] == "expired"


def test_lifecycle_is_audited(client, db, issuer, student):
    issue(client, issuer[0])
    cid = client.get("/api/v1/wallet/incoming", headers=auth(student)).json()[0]["id"]
    client.post(f"/api/v1/credentials/{cid}/accept", headers=auth(student))
    client.post(f"/api/v1/credentials/{cid}/revoke", headers=auth(issuer[0]),
                json={"reason": "issued in error"})
    actions = {r.action for r in db.scalars(select(AuditLog))}
    assert {"credential.issued", "credential.accepted", "credential.revoked"} <= actions
