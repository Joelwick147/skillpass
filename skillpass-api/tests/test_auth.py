import pytest
from fastapi import Depends
from sqlalchemy import select

from app.api.deps import get_approved_issuer, require_role
from app.models.audit import AuditLog
from app.models.enums import IssuerStatus, UserRole
from app.models.issuer import Issuer
from app.models.user import User
from app.services.audit import redact

PW = "correct-horse-battery"


def register(client, email="amina@example.com", role="student", **extra):
    return client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PW, "full_name": "Amina Okoro", "role": role, **extra},
    )


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def guarded_routes(client):
    """Tiny routes that exercise the role guards."""
    from app.main import app

    app.add_api_route("/_t/admin", lambda: {"ok": 1}, dependencies=[Depends(require_role(UserRole.admin))])
    app.add_api_route("/_t/student", lambda: {"ok": 1}, dependencies=[Depends(require_role(UserRole.student))])
    app.add_api_route("/_t/issuer", lambda i=Depends(get_approved_issuer): {"ok": 1})
    yield
    app.router.routes[:] = [r for r in app.router.routes if not getattr(r, "path", "").startswith("/_t/")]


def test_register_and_me(client):
    r = register(client)
    assert r.status_code == 201
    me = client.get("/api/v1/auth/me", headers=auth(r.json()["access_token"]))
    assert me.status_code == 200 and me.json()["email"] == "amina@example.com"
    assert "password" not in me.text


def test_cannot_self_register_as_admin(client):
    assert register(client, role="admin").status_code == 422


def test_duplicate_email_case_insensitive(client):
    assert register(client).status_code == 201
    assert register(client, email="AMINA@example.com").status_code == 409


def test_password_is_hashed(client, db):
    register(client)
    user = db.scalar(select(User).where(User.email == "amina@example.com"))
    assert user.password_hash.startswith("$argon2")


def test_login_ok_and_wrong_password(client):
    register(client)
    assert client.post("/api/v1/auth/login", json={"email": "amina@example.com", "password": PW}).status_code == 200
    bad = client.post("/api/v1/auth/login", json={"email": "amina@example.com", "password": "nope-nope-nope"})
    assert bad.status_code == 401
    unknown = client.post("/api/v1/auth/login", json={"email": "who@example.com", "password": PW})
    assert unknown.status_code == 401 and unknown.json() == bad.json()


def test_me_requires_valid_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers=auth("garbage")).status_code == 401


def test_deactivated_user_loses_access(client, db):
    token = register(client).json()["access_token"]
    db.scalar(select(User).where(User.email == "amina@example.com")).is_active = False
    db.flush()
    assert client.get("/api/v1/auth/me", headers=auth(token)).status_code == 401


def test_role_boundaries(client):
    student = register(client).json()["access_token"]
    issuer = register(client, "iss@example.com", "issuer").json()["access_token"]
    assert client.get("/_t/student", headers=auth(student)).status_code == 200
    assert client.get("/_t/student", headers=auth(issuer)).status_code == 403
    assert client.get("/_t/admin", headers=auth(student)).status_code == 403
    assert client.get("/_t/admin", headers=auth(issuer)).status_code == 403
    assert client.get("/_t/admin").status_code == 401


def test_unapproved_issuer_blocked(client, db):
    token = register(client, "iss@example.com", "issuer").json()["access_token"]
    r = client.get("/_t/issuer", headers=auth(token))
    assert r.status_code == 403  # no issuer profile yet

    owner = db.scalar(select(User).where(User.email == "iss@example.com"))
    issuer = Issuer(
        owner_user_id=owner.id, name="Uni", slug="uni", domain="uni.test",
        did="did:web:x:issuers:uni", status=IssuerStatus.pending.value,
    )
    db.add(issuer)
    db.flush()
    assert client.get("/_t/issuer", headers=auth(token)).status_code == 403  # pending

    issuer.status = IssuerStatus.approved.value
    db.flush()
    assert client.get("/_t/issuer", headers=auth(token)).status_code == 200

    issuer.status = IssuerStatus.suspended.value
    db.flush()
    assert client.get("/_t/issuer", headers=auth(token)).status_code == 403


def test_auth_events_logged_without_secrets(client, db):
    register(client)
    client.post("/api/v1/auth/login", json={"email": "amina@example.com", "password": "wrong-wrong-wrong"})
    rows = db.scalars(select(AuditLog).where(AuditLog.entity_type == "user")).all()
    actions = {r.action for r in rows}
    assert {"auth.register", "auth.login_failed"} <= actions
    dump = " ".join(str(r.metadata_) + str(r.ip_hash) for r in rows)
    assert "amina@example.com" not in dump and "wrong-wrong" not in dump


def test_redact():
    out = redact({"email": "a@b.c", "claim_token": "abc", "claim_token_hash": "h",
                  "nested": {"password": "x", "ok": 1}, "list": [{"token": "t"}]})
    assert out["email"] == "[redacted]" and out["claim_token"] == "[redacted]"
    assert out["claim_token_hash"] == "h"
    assert out["nested"] == {"password": "[redacted]", "ok": 1}
    assert out["list"] == [{"token": "[redacted]"}]


def test_audit_log_is_append_only(db):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from app.services.audit import log_event

    log_event(db, action="t.test", entity_type="test")
    db.flush()
    with pytest.raises(DBAPIError):
        with db.begin_nested():
            db.execute(text("UPDATE audit_logs SET action = 'x' WHERE action = 't.test'"))
    with pytest.raises(DBAPIError):
        with db.begin_nested():
            db.execute(text("DELETE FROM audit_logs WHERE action = 't.test'"))


def test_security_headers(client):
    r = client.get("/health")
    assert r.headers["referrer-policy"] == "no-referrer"
