from test_credentials import (  # noqa: F401  (fixtures are reused)
    CLAIMS, EVIDENCE, STUDENT_EMAIL, admin, auth, issuer, make_issuer, register, student,
    template_id,
)
from test_sharing import WORKSHOP, api, issue_accept, make_share, token_of


def metrics(client, admin):
    r = client.get("/api/v1/admin/metrics", headers=auth(admin))
    assert r.status_code == 200
    return r.json()


def test_metrics_are_admin_only(client, issuer, student):
    for token in (issuer[0], student):
        assert client.get("/api/v1/admin/metrics", headers=auth(token)).status_code == 403
    assert client.get("/api/v1/admin/metrics").status_code == 401


def test_metrics_count_the_five_numbers(client, admin):
    assert set(metrics(client, admin)) == {
        "issuers_approved", "issuers_pending", "credentials_issued",
        "credentials_accepted_last_30_days", "verifications_last_30_days", "credentials_revoked",
    }
    before = metrics(client, admin)

    make_issuer(client, admin)  # approved
    pending = register(client, "p@example.com", "issuer")
    client.post("/api/v1/issuers/apply", headers=auth(pending),
                json={"name": "Pending Co", "domain": "pending.example.com"})
    tok = client.post("/api/v1/auth/login",
                      json={"email": "lect@example.com", "password": "correct-horse-battery"}
                      ).json()["access_token"]
    stu = register(client, STUDENT_EMAIL, "student")
    cid = issue_accept(client, tok, stu, "Workshop attendance", WORKSHOP)
    link = token_of(make_share(client, stu, {cid: ["workshop_title"]}))
    api(client, link)
    api(client, link)
    client.post(f"/api/v1/credentials/{cid}/revoke", headers=auth(tok), json={"reason": "test run"})

    after = metrics(client, admin)
    assert after["issuers_approved"] - before["issuers_approved"] == 1
    assert after["issuers_pending"] - before["issuers_pending"] == 1
    assert after["credentials_issued"] - before["credentials_issued"] == 1
    assert after["credentials_accepted_last_30_days"] - before["credentials_accepted_last_30_days"] == 1
    assert after["verifications_last_30_days"] - before["verifications_last_30_days"] == 2
    assert after["credentials_revoked"] - before["credentials_revoked"] == 1
