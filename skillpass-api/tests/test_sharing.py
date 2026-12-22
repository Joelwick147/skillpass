from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.security import sha256_hex
from app.models.audit import AuditLog
from app.models.credential import Credential
from app.models.share import Share, VerificationEvent
from app.services.credentials import utcnow
from test_credentials import (  # noqa: F401  (fixtures are reused)
    CLAIMS, EVIDENCE, STUDENT_EMAIL, admin, auth, issuer, make_issuer, register, student,
    template_id,
)

WORKSHOP = {"student_name": "Amina Okoro", "workshop_title": "SQL Basics", "date_attended": "2026-10-01"}
BOOTCAMP = {"student_name": "Amina Okoro", "program_name": "Data Bootcamp", "completion_date": "2026-09-01"}
ACADEMIC = {"student_name": "Amina Okoro", "course_title": "CS101", "completion_date": "2026-06-01",
            "student_number": "U12345"}


def issue_accept(client, issuer_tok, student_tok, tpl, claims, evidence=None, **extra):
    body = {"student_email": STUDENT_EMAIL, "template_id": template_id(client, issuer_tok, tpl),
            "claims": claims, **extra}
    if evidence:
        body["evidence_url"] = evidence
    r = client.post("/api/v1/credentials/issue", json=body, headers=auth(issuer_tok))
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    assert client.post(f"/api/v1/credentials/{cid}/accept", headers=auth(student_tok)).status_code == 200
    return cid


@pytest.fixture()
def creds(client, issuer, student):
    tok = issuer[0]
    return {
        "skill": issue_accept(client, tok, student, "Professional skill certificate", CLAIMS, EVIDENCE),
        "workshop": issue_accept(client, tok, student, "Workshop attendance", WORKSHOP),
        "bootcamp": issue_accept(client, tok, student, "Bootcamp completion", BOOTCAMP, EVIDENCE),
        "academic": issue_accept(client, tok, student, "Academic course completion", ACADEMIC),
    }


def make_share(client, student, fields: dict, **extra):
    """fields maps credential id -> list of claim keys."""
    return client.post(
        "/api/v1/shares", headers=auth(student),
        json={"credential_ids": list(fields), "disclosed_fields": fields, **extra},
    )


def token_of(r):
    return r.json()["url"].rsplit("/", 1)[1]


def page(client, token):
    return client.get(f"/v/{token}")


def api(client, token):
    return client.get(f"/api/v1/verify/{token}")


@pytest.fixture()
def shared(client, student, creds):
    """A share of the skill and bootcamp credentials with one skill claim hidden."""
    r = make_share(client, student, {
        creds["skill"]: ["student_name", "skill", "level"],
        creds["bootcamp"]: ["program_name"],
    })
    assert r.status_code == 201, r.text
    return token_of(r)


def test_share_two_of_three_and_hide_a_claim(client, shared):
    r = page(client, shared)
    assert r.status_code == 200
    html = r.text
    assert "Verified" in html and "Data Analysis" in html and "Proficient" in html
    assert "Data Bootcamp" in html and "UniLag" in html
    assert "Assessment score" not in html and ">87<" not in html  # hidden claim
    assert "SQL Basics" not in html and "CS101" not in html  # credentials not shared
    assert "Completion date" not in html  # bootcamp field not selected


def test_public_page_needs_no_login_and_is_hardened(client, shared):
    r = page(client, shared)
    assert r.headers["referrer-policy"] == "no-referrer"
    assert "no-store" in r.headers["cache-control"]
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert "<script" not in r.text


def test_json_twin_matches(client, shared):
    body = api(client, shared).json()
    assert body["status"] == "valid" and body["link_state"] is None
    assert len(body["credentials"]) == 2
    shown = {c["type"]: {x["key"] for x in c["claims"]} for c in body["credentials"]}
    assert shown["Professional skill certificate"] == {"student_name", "skill", "level"}
    assert shown["Bootcamp completion"] == {"program_name"}
    assert body["credentials"][0]["issuer"]["verified"] is True


def test_unknown_token(client):
    html = page(client, "nope")
    assert html.status_code == 404 and "not valid" in html.text
    assert api(client, "nope").status_code == 404


def test_hidden_template_fields_cannot_be_shared(client, student, creds):
    bad = make_share(client, student, {creds["academic"]: ["course_title", "student_number"]})
    assert bad.status_code == 422 and "student_number" in bad.text
    ok = make_share(client, student, {creds["academic"]: ["course_title"]})
    assert ok.status_code == 201
    assert "U12345" not in page(client, token_of(ok)).text


def test_share_validation(client, student, creds, issuer):
    c = creds
    assert make_share(client, student, {c["skill"]: ["nonexistent"]}).status_code == 422
    r = client.post("/api/v1/shares", headers=auth(student), json={
        "credential_ids": [c["skill"], c["workshop"]], "disclosed_fields": {c["skill"]: ["skill"]}})
    assert r.status_code == 422  # workshop has no disclosure list
    r = client.post("/api/v1/shares", headers=auth(student), json={
        "credential_ids": [c["skill"]], "disclosed_fields": {c["skill"]: ["skill"], c["workshop"]: []}})
    assert r.status_code == 422  # extra entry
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    far = (datetime.now(timezone.utc) + timedelta(days=400)).isoformat()
    assert make_share(client, student, {c["skill"]: ["skill"]}, expires_at=past).status_code == 422
    assert make_share(client, student, {c["skill"]: ["skill"]}, expires_at=far).status_code == 422
    assert client.post("/api/v1/shares", headers=auth(issuer[0]), json={}).status_code == 403


def test_cannot_share_someone_elses_or_pending_credentials(client, issuer, student, creds):
    stranger = register(client, "eve@example.com", "student")
    assert make_share(client, stranger, {creds["skill"]: ["skill"]}).status_code == 404
    pending = client.post("/api/v1/credentials/issue", headers=auth(issuer[0]), json={
        "student_email": STUDENT_EMAIL, "template_id": template_id(client, issuer[0], "Workshop attendance"),
        "claims": {**WORKSHOP, "workshop_title": "Other"}}).json()["id"]
    assert make_share(client, student, {pending: ["workshop_title"]}).status_code == 404


def test_only_hash_of_token_is_stored_and_never_logged(client, db, student, creds):
    r = make_share(client, student, {creds["skill"]: ["skill"]})
    token = token_of(r)
    share = db.scalar(select(Share))
    assert share.token_hash == sha256_hex(token) and token not in share.token_hash
    assert (share.expires_at - datetime.now(timezone.utc)).days in (29, 30)  # default expiry
    rows = db.scalars(select(AuditLog).where(AuditLog.action == "share.created")).all()
    dump = str(rows[0].metadata_)
    assert token not in dump and r.json()["url"] not in dump and token[:8] in dump


def test_revocation_turns_page_red_immediately(client, issuer, shared, creds):
    assert api(client, shared).json()["status"] == "valid"
    r = client.post(f"/api/v1/credentials/{creds['skill']}/revoke", headers=auth(issuer[0]),
                    json={"reason": "issued in error"})
    assert r.status_code == 200
    body = api(client, shared).json()
    assert body["status"] == "revoked"
    by_type = {c["type"]: c["status"] for c in body["credentials"]}
    assert by_type == {"Professional skill certificate": "revoked", "Bootcamp completion": "valid"}
    html = page(client, shared).text
    assert "Revoked" in html and 'class="banner revoked"' in html
    assert "issued in error" not in html  # reason is not public


def test_suspended_issuer_shows_revoked(client, admin, issuer, shared):
    client.post(f"/api/v1/admin/issuers/{issuer[1]}/suspend", headers=auth(admin),
                json={"reason": "key compromise"})
    assert api(client, shared).json()["status"] == "revoked"


def test_tampered_credential_is_invalid_and_content_hidden(client, db, shared, creds):
    cred = db.get(Credential, creds["skill"])
    payload = dict(cred.payload_json)
    payload["credentialSubject"] = {**payload["credentialSubject"], "level": "Expert"}
    cred.payload_json = payload
    db.flush()
    body = api(client, shared).json()
    assert body["status"] == "invalid"
    skill = next(c for c in body["credentials"] if c["type"] == "Professional skill certificate")
    assert skill["status"] == "invalid" and skill["claims"] == []
    html = page(client, shared).text
    assert "Not verified" in html and "Expert" not in html and "Data Analysis" not in html


def test_expired_credential(client, issuer, student, monkeypatch):
    until = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    cid = issue_accept(client, issuer[0], student, "Workshop attendance", WORKSHOP, valid_until=until)
    tok = token_of(make_share(client, student, {cid: ["workshop_title"]}))
    assert api(client, tok).json()["status"] == "valid"

    later = utcnow() + timedelta(days=2)  # move the clock past validUntil, no sleeping
    monkeypatch.setattr("app.services.credentials.utcnow", lambda: later)
    body = api(client, tok).json()
    assert body["status"] == "expired" and body["credentials"][0]["status"] == "expired"
    assert "Expired" in page(client, tok).text


def test_expired_share_link(client, db, shared):
    share = db.scalar(select(Share))
    share.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.flush()
    body = api(client, shared).json()
    assert body["status"] == "expired" and body["link_state"] == "expired" and body["credentials"] == []
    html = page(client, shared).text
    assert "share link has expired" in html and "Data Analysis" not in html


def test_student_can_revoke_share(client, db, student, shared):
    sid = client.get("/api/v1/shares", headers=auth(student)).json()[0]["id"]
    stranger = register(client, "eve@example.com", "student")
    assert client.delete(f"/api/v1/shares/{sid}", headers=auth(stranger)).status_code == 404
    assert api(client, shared).json()["status"] == "valid"

    r = client.delete(f"/api/v1/shares/{sid}", headers=auth(student))
    assert r.status_code == 200 and r.json()["status"] == "revoked"
    assert client.delete(f"/api/v1/shares/{sid}", headers=auth(student)).status_code == 200  # idempotent
    body = api(client, shared).json()
    assert body["status"] == "revoked" and body["link_state"] == "revoked" and body["credentials"] == []
    assert "turned off this share link" in page(client, shared).text
    assert "share.revoked" in {r.action for r in db.scalars(select(AuditLog))}


def test_manage_shares_list_and_view_counts(client, student, shared):
    api(client, shared)
    page(client, shared)
    items = client.get("/api/v1/shares", headers=auth(student)).json()
    assert len(items) == 1
    assert items[0]["status"] == "active" and items[0]["view_count"] == 2
    fields = {c["template_name"]: set(c["shared_fields"]) for c in items[0]["credentials"]}
    assert fields["Bootcamp completion"] == {"program_name"}
    assert "token" not in str(items[0]).lower()


def test_verification_events_store_hashed_ip(client, db, shared):
    api(client, shared)
    ev = db.scalar(select(VerificationEvent))
    assert ev.result == "valid" and ev.ip_hash and len(ev.ip_hash) == 64
    assert "testclient" not in str(ev.ip_hash)


def test_claim_values_are_html_escaped(client, issuer, student):
    evil = "<script>alert(1)</script>"
    cid = issue_accept(client, issuer[0], student, "Workshop attendance",
                       {**WORKSHOP, "workshop_title": evil})
    tok = token_of(make_share(client, student, {cid: ["workshop_title"]}))
    html = page(client, tok).text
    assert evil not in html and "&lt;script&gt;" in html


def test_zero_disclosed_fields_still_shows_issuer_and_status(client, student, creds):
    tok = token_of(make_share(client, student, {creds["workshop"]: []}))
    html = page(client, tok).text
    assert "UniLag" in html and "chose not to display" in html
    assert "SQL Basics" not in html
