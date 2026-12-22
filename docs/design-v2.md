# SkillPass Design v2 (corrections to hackathon.md)

Supersedes the Technical Design in `hackathon.md` where they differ.

## Decisions

| Topic | Decision |
| :-- | :-- |
| Python | 3.13 in the existing venv `pass/` |
| Backend | FastAPI, SQLAlchemy 2 (sync), psycopg 3, Alembic, argon2-cffi, cryptography, Jinja2, slowapi |
| Database | PostgreSQL, db `skillpass`, user `skillpass`; password only in `.env` (gitignored) |
| Public verify page | Server-rendered Jinja2 at `GET /v/{token}`, inline CSS, no JS. JSON twin at `GET /api/v1/verify/{token}` |
| Authenticated UI | React SPA (Vite, Tailwind, TanStack Query, React Router): wallet, issuer portal, admin |
| Selective disclosure | Server-side field filtering. See "Trust trade-off" |
| Credential format | VC Data Model 2.0 shape, `DataIntegrityProof`, cryptosuite `eddsa-jcs-2022` style (Ed25519 over JCS canonical JSON) |
| Revocation / expiry | Computed on every verify request from DB rows. No cache, no expiry worker |
| Roles | `student`, `issuer`, `admin`. Verifiers are anonymous. Admin is seeded by script, never self-registered |

## Trust trade-off (selective disclosure)

The issuer signs the full claim set. When a student hides claims, the verify page
shows only the disclosed claims. The server checks the signature over the full stored
payload, then filters. A verifier therefore trusts SkillPass to (a) check the signature
and (b) not alter the disclosed values. A verifier cannot independently re-check the
signature from the filtered view. The page states this. Upgrade path: salted per-claim
digests (SD-JWT style), which allow independent verification.

## Signed payload

```json
{
  "@context": ["https://www.w3.org/ns/credentials/v2"],
  "id": "urn:uuid:<credential id>",
  "type": ["VerifiableCredential", "<TemplateType>"],
  "issuer": "did:web:<host>:issuers:<slug>",
  "validFrom": "2026-12-20T00:00:00Z",
  "validUntil": null,
  "credentialSubject": { "...claims": "..." },
  "evidence": "https://...",
  "keyId": "<issuer_keys.key_id>"
}
```

- Canonicalization: RFC 8785 JCS. Dates are stored and signed as strings.
- The exact signed payload is stored in `credentials.payload_json`. Verification
  never rebuilds it from other columns.
- `signature` is base64url Ed25519 over the canonical bytes.

## Schema changes vs hackathon.md

- `users.role`: remove nothing, but registration allows only `student` or `issuer`.
- `issuer_keys`: add `private_key_enc` (AES-GCM, master key from env `KEY_ENCRYPTION_SECRET`).
- `issuers`: add `slug` (unique), `domain_verification_token`, `domain_verified_at`.
  DID is `did:web:<host>:issuers:<slug>`, served at `/issuers/{slug}/did.json`.
- `credentials`: add `payload_json`, `student_email`, `claim_token_hash`; `student_id`
  nullable until claimed; status enum adds `rejected`; drop `expired` (computed).
  Unique index on `(student_email, template_id, evidence_hash)`.
- `shares`: store `token_hash` (SHA-256), not the token. Token is `secrets.token_urlsafe(32)`, shown once.
- `share_credentials`: add `disclosed_fields JSONB` (list of claim keys per credential).
- `audit_logs`: trigger rejects UPDATE and DELETE; no FK on `actor_id`; model attribute `metadata_` maps to column `metadata`.
- `verification_events`: store `/24` truncated IP or a salted hash.
- Pydantic: field `schema_json` becomes `schema_` with alias `schema_json`.

## Verification algorithm (`GET /v/{token}`)

1. Hash token, load share. Missing: 404 page (invalid link). `revoked_at` set: status `revoked` (share). Past `expires_at`: `expired`.
2. For each credential: load issuer and key by `keyId`.
3. Verify signature on `payload_json`. Failure: `invalid`.
4. Issuer `suspended`: `revoked`. Credential `revoked_at`: `revoked`. `validUntil` past: `expired`.
5. Overall status is the worst per-credential status (invalid > revoked > expired > valid).
6. Filter claims by `share_credentials.disclosed_fields`, render per-credential issuer, status, claims, issue date.
7. Write `verification_events` row. Rate limit by IP.

## API additions

`GET /auth/me`, `GET /shares`, `GET /credentials/{id}`, `POST /credentials/{id}/reject`,
`GET /templates`, `GET /issuer/credentials`, `GET /issuer/summary`,
`GET|POST /admin/issuers`, `POST /claims/{token}`, `GET /issuers/{slug}/did.json`,
`GET /v/{token}` (HTML).

## MVP scope

In: auth, admin seed, issuer apply and approve, key generation, templates (4 defaults),
issuance with claim link (shown in UI and logged, no email/SMS provider),
accept/reject, wallet, share with selected credentials and claims, expiry, share revoke,
verify page, credential revoke, audit log, simple admin metrics.

Out for now: magic link/OTP, PDF export, offline QR, key rotation UI, GDPR deletion,
object storage, SD-JWT.

## MVP adjustments (accepted)

- Never log a raw claim link. Audit `credential.issued` stores `claim_token_prefix` (8 chars), `claim_token_hash`, `student_email_hash` (HMAC), credential id, template id, issuer id, actor id. The full link is shown once in the issuer UI. A lost link is replaced by issuing a new token and invalidating the old one.
- Credential states: `pending -> accepted | declined`, `accepted -> revoked`. `expired` is computed. A declined credential is not shareable and stays visible to the issuer with `declined_at`.
- `issuer_keys`: `id, issuer_id, key_id, public_key, private_key_enc, created_at, retired_at`. `credentials.key_id` points to the signing key.
- Four default templates: Academic course completion, Professional skill certificate, Workshop attendance, Bootcamp completion. Fixed schemas, no marketplace.
- Admin metrics (five numbers only): issuers (approved, pending), credentials issued, credentials accepted in last 30 days, public verifications in last 30 days, revoked credentials.
- Security hygiene in scope: rate limits on login, register, verify; Argon2; JWT expiry; RBAC tests; audit redaction tests; `Referrer-Policy: no-referrer` and `Cache-Control: no-store` on claim and verify pages; health endpoint; structured error logs.
- Wording: use "choose which claims to display". Do not claim cryptographic selective disclosure or that undisclosed claims are hidden from the server.
- Unapproved issuers cannot create templates, issue, or revoke.

## Build order

1. Config, DB session, models, Alembic migration.
2. `services/signing.py` and `services/verification.py` with unit tests (tamper, wrong key, revoked, expired).
3. Auth and role guards, admin seed.
4. Issuer registry, keys, templates.
5. Issuance, claim, wallet.
6. Shares and the Jinja verify page.
7. Revocation, audit, metrics.
8. React SPA.
