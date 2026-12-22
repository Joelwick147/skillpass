"""Demo data for rehearsals. Development only.

    python -m app.seed_demo            create the demo accounts, credentials and share link
    python -m app.seed_demo --revoke   the live moment: revoke the mentor attestation

The seed drives the real HTTP API, so it exercises the same code paths as the app.
Run it against the dev database, never the test database. Re-running is a no-op.
To start over, drop and recreate the dev database and run `alembic upgrade head`
(audit_logs cannot be deleted from).
"""
import argparse
import sys
import time
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.main import app
from app.models.enums import UserRole
from app.models.user import User

PASSWORD = "demo-password-123"  # demo accounts only
D = "skillpass-demo.com"
ADMIN = f"admin@{D}"
STUDENT = f"amina@{D}"
UNI = f"registrar@{D}"
BOOT = f"training@{D}"
MENTOR = f"mentor@{D}"

PROJECT = "https://example.com/evidence"


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def must(response, expected: int = 200):
    if response.status_code != expected:
        sys.exit(f"Seed step failed ({response.status_code}): {response.request.url}\n{response.text}")
    return response.json()


def login(c: TestClient, email: str) -> str:
    return must(c.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}))["access_token"]


def template_id(c: TestClient, token: str, name: str) -> str:
    return next(t["id"] for t in must(c.get("/api/v1/templates", headers=auth(token))) if t["name"] == name)


def revoke_mentor(c: TestClient) -> None:
    mentor = login(c, MENTOR)
    rows = must(c.get("/api/v1/credentials/issued", headers=auth(mentor)))
    # The list is newest first. The oldest accepted one is the seeded attestation in the share link.
    accepted = [r for r in rows if r["status"] == "accepted"]
    target = accepted[-1] if accepted else None
    if target is None:
        found = ", ".join(f"{r['template_name']}: {r['status']}" for r in rows) or "none"
        sys.exit(
            "No accepted credential left to revoke for the mentor account.\n"
            f"Mentor credentials found: {found}\n"
            "If it says 'revoked', it was already revoked (earlier run or from the issuer screen).\n"
            "If it says 'pending', sign in as amina@skillpass-demo.com and accept it first."
        )
    must(c.post(f"/api/v1/credentials/{target['id']}/revoke", headers=auth(mentor),
                json={"reason": "Attestation withdrawn after review"}))
    print("Revoked the mentor attestation. Refresh the verification page: it is now red.")


def seed(c: TestClient) -> None:
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.email == STUDENT)):
            print("Demo data already exists. Nothing to do.")
            return
        db.add(User(email=ADMIN, full_name="Demo Admin", role=UserRole.admin.value,
                    password_hash=hash_password(PASSWORD)))
        db.commit()
    admin = login(c, ADMIN)

    def issuer(email: str, name: str, domain: str) -> str:
        must(c.post("/api/v1/auth/register", json={
            "email": email, "password": PASSWORD, "full_name": name, "role": "issuer"}), 201)
        token = login(c, email)
        iid = must(c.post("/api/v1/issuers/apply", headers=auth(token),
                          json={"name": name, "domain": domain}), 201)["id"]
        must(c.post(f"/api/v1/admin/issuers/{iid}/approve", headers=auth(admin),
                    json={"domain_verified": True}))
        return token

    uni = issuer(UNI, "Demo University", "demo-university.edu.ng")
    boot = issuer(BOOT, "Demo Bootcamp Academy", "demo-bootcamp.io")
    mentor = issuer(MENTOR, "Dr. Okafor (Mentor)", "okafor-mentoring.com")

    must(c.post("/api/v1/auth/register", json={
        "email": STUDENT, "password": PASSWORD, "full_name": "Amina Okoro", "role": "student"}), 201)
    amina = login(c, STUDENT)

    def issue(token: str, template: str, claims: dict, evidence: str | None = None, **extra) -> str:
        body = {"student_email": STUDENT, "template_id": template_id(c, token, template),
                "claims": {"student_name": "Amina Okoro", **claims}, **extra}
        if evidence:
            body["evidence_url"] = evidence
        return must(c.post("/api/v1/credentials/issue", headers=auth(token), json=body), 201)["id"]

    degree = issue(uni, "Academic course completion", {
        "course_title": "BSc Computer Science", "grade": "Second Class Upper",
        "completion_date": "2026-07-01", "student_number": "U2022/1043"})
    bootcamp = issue(boot, "Bootcamp completion", {
        "program_name": "Data Analytics Bootcamp", "cohort": "2026-A", "final_grade": "Distinction",
        "completion_date": "2026-09-15"}, f"{PROJECT}/bootcamp")
    mentor_cred = issue(mentor, "Professional skill certificate", {
        "skill": "Data Analysis", "level": "Proficient", "assessment_score": 87,
        "certified_date": "2026-11-20"}, f"{PROJECT}/mentor-review")
    soon = (datetime.now(timezone.utc) + timedelta(seconds=2)).isoformat()
    short = issue(boot, "Workshop attendance", {
        "workshop_title": "Intro to SQL (2026 edition)", "hours": 6, "date_attended": "2026-03-10"},
        valid_until=soon)

    for item in must(c.get("/api/v1/wallet/incoming", headers=auth(amina))):
        must(c.post(f"/api/v1/credentials/{item['id']}/accept", headers=auth(amina)))

    time.sleep(3)  # let the short-lived workshop certificate expire

    share = must(c.post("/api/v1/shares", headers=auth(amina), json={
        "credential_ids": [degree, bootcamp, mentor_cred, short],
        "disclosed_fields": {
            degree: ["student_name", "course_title", "grade", "completion_date"],
            bootcamp: ["program_name", "final_grade", "completion_date"],
            mentor_cred: ["skill", "level", "certified_date"],
            short: ["workshop_title", "date_attended"],
        },
        "label": "Job application: Acme Analytics",
    }), 201)

    print("\nDemo data created. All demo accounts use the password:", PASSWORD)
    print(f"  admin    {ADMIN}")
    print(f"  student  {STUDENT}")
    print(f"  issuers  {UNI} | {BOOT} | {MENTOR}")
    print(f"\nShare link (shown once): {share['url']}")
    print("  The page shows a degree, a bootcamp certificate, a mentor attestation and an expired certificate.")
    print("  The student number and the assessment score are hidden.")
    print("\nFor the revocation moment, run:  python -m app.seed_demo --revoke")


def main() -> int:
    if get_settings().environment.lower() != "development":
        print("Refusing: seeding only runs when ENVIRONMENT=development.")
        return 1
    parser = argparse.ArgumentParser(prog="app.seed_demo")
    parser.add_argument("--revoke", action="store_true", help="revoke the mentor attestation")
    args = parser.parse_args()
    with TestClient(app) as c:
        revoke_mentor(c) if args.revoke else seed(c)
    return 0


if __name__ == "__main__":
    sys.exit(main())
