# SkillPass

A verifiable skills passport. Issuers (universities, bootcamps, mentors) sign credentials for students. Students collect them in a wallet and share chosen details with an employer through a QR code. The employer opens a public page with no login and sees who issued each credential, the details the student chose to share, and whether it is still valid.

> "We turn a CV's claims into checks a recruiter can verify in ten seconds, without calling anyone."

## How trust works

- Each approved issuer has an Ed25519 key pair. The private key is stored encrypted on the server and never leaves it.
- A credential is a W3C VC 2.0 shaped JSON object. The server signs its canonical form. Any edit to the stored payload makes the signature check fail.
- Every time the verification page loads, it re-checks the signature, the issuer's status, revocation and expiry. Revoking a credential or suspending an issuer shows up on the next page load.
- There is no blockchain. Trust comes from issuer signatures, an admin-approved issuer registry, and live status checks.

**Trade-off to state honestly:** choosing which details to share is enforced by the SkillPass server, not by cryptography. The server sees every claim and shows only the ones the student picked. A verifier trusts SkillPass to show those values faithfully. The verification page says this. A later upgrade would be SD-JWT style salted per-claim digests, which let a verifier check disclosed claims independently.

## Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, psycopg 3 |
| Database | PostgreSQL |
| Signing | Ed25519 (`cryptography`), AES-GCM encryption of issuer keys |
| Passwords and sessions | Argon2, JWT access tokens (30 minutes) |
| Public verification page | Server-rendered Jinja2, no JavaScript |
| Wallet, issuer and admin UI | React 19, TypeScript, Vite, TanStack Query, Tailwind CSS 4 |
| QR codes | qrcode.react |
| Tests | pytest against a separate Postgres database |

## Repository layout

```text
.
├── skillpass-api/          FastAPI backend
│   ├── app/
│   │   ├── api/            Route handlers (v1/ plus public.py for /v/{token} and did.json)
│   │   ├── core/           Settings, security, rate limiting
│   │   ├── db/             Engine, session, declarative base
│   │   ├── models/         SQLAlchemy models
│   │   ├── schemas/        Pydantic request and response models
│   │   ├── services/       Signing, verification, issuance, sharing, audit
│   │   ├── web/templates/  Verification page (Jinja2)
│   │   ├── cli.py          Admin bootstrap
│   │   └── seed_demo.py    Demo data
│   ├── alembic/            Migrations
│   └── tests/
├── frontend/               React app (wallet, issuer portal, admin)
├── docs/design-v2.md       Design decisions and corrections to the original plan
└── pass/                   Python virtual environment (not committed)
```

## Setup

### Prerequisites

- Python 3.12 or newer (developed on 3.13)
- PostgreSQL 14 or newer
- Node.js 20 or newer

### 1. Database

In `psql` as the `postgres` user:

```sql
CREATE USER skillpass WITH PASSWORD 'choose-a-password';
CREATE DATABASE skillpass OWNER skillpass;
CREATE DATABASE skillpass_test OWNER skillpass;
```

On PostgreSQL 15 and later, if a later step fails with `permission denied for schema public`, run `GRANT ALL ON SCHEMA public TO skillpass;` while connected to that database.

### 2. Backend

From the repository root (Git Bash shown; in PowerShell use `.\pass\Scripts\Activate.ps1`):

```bash
python -m venv pass
source pass/Scripts/activate
cd skillpass-api
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env`. Generate each of the three secrets with this command and run it three times:

```bash
python -c "from app.services.signing import new_master_key as k; print(k())"
```

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | `postgresql+psycopg://skillpass:<password>@localhost:5432/skillpass` |
| `TEST_DATABASE_URL` | Same, with database `skillpass_test`. The name must end in `_test`. |
| `JWT_SECRET` | Signs login tokens. At least 32 characters. |
| `KEY_ENCRYPTION_SECRET` | Encrypts issuer private keys. Must come from the command above. |
| `HASH_PEPPER` | Keyed hashing of emails and IPs written to logs. |
| `ENVIRONMENT` | `development`, `test` or `production` |
| `FRONTEND_URL` | Where the React app runs. Used for CORS and claim links. |
| `PUBLIC_BASE_URL` | Address of the API as users see it. Used in share links and issuer IDs. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Default 30 |
| `CLAIM_LINK_EXPIRE_DAYS` | Default 14 |

**Back up `KEY_ENCRYPTION_SECRET` separately from the database.** Without it the stored issuer private keys cannot be decrypted, and issuers could not sign anything new.

Create the tables, create the first admin, and start the API:

```bash
alembic upgrade head
python -m app.cli create-admin --email you@example.com
uvicorn app.main:app --reload
```

The API runs at http://localhost:8000. Interactive docs are at `/docs`, and a health check is at `/health`. `create-admin` works only when no admin exists and is disabled when `ENVIRONMENT=production`.

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

The app runs at http://localhost:5173. In development Vite forwards `/api` requests to port 8000, so no extra configuration is needed.

### 4. Tests

```bash
cd skillpass-api
pytest
```

The test run applies the migrations to `TEST_DATABASE_URL` and wraps every test in a transaction that is rolled back. It never touches your dev database.

```bash
cd frontend
npm run typecheck
npm run build
```

## Demo

### Load the demo data

With the API's database migrated and `ENVIRONMENT=development`:

```bash
cd skillpass-api
python -m app.seed_demo
```

This creates accounts, issues four credentials, has the student accept them, and prints a share link. Every demo account uses the password `demo-password-123`.

| Role | Email |
|---|---|
| Admin | `admin@skillpass-demo.com` |
| Student (Amina Okoro) | `amina@skillpass-demo.com` |
| Issuer: Demo University | `registrar@skillpass-demo.com` |
| Issuer: Demo Bootcamp Academy | `training@skillpass-demo.com` |
| Issuer: Dr. Okafor (mentor) | `mentor@skillpass-demo.com` |

The seed issues a degree-level course credential, a bootcamp certificate, a mentor attestation, and a workshop certificate that has already expired. The student number and assessment score are hidden. Running the seed again does nothing.

### Make the link work on a phone

The phone must reach your computer, and the link must contain an address the phone can use.

1. Run `ipconfig` and note the IPv4 address of your **Wi-Fi** adapter (for example `192.168.1.20`). Ignore VirtualBox, WSL and VPN adapters. VirtualBox's `192.168.56.x` address does not work from a phone.
2. In `skillpass-api/.env` set `PUBLIC_BASE_URL=http://192.168.1.20:8000`.
3. Restart the API so it listens on the network. `--reload` does not re-read `.env`:
   ```bash
   uvicorn app.main:app --reload --host 0.0.0.0
   ```
4. On the phone, open `http://192.168.1.20:8000/health`. It should show `{"status":"ok"}`.
   - If it hangs, allow the port in an Administrator PowerShell and make sure your Wi-Fi network profile is Private:
     ```
     New-NetFirewallRule -DisplayName "SkillPass dev" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
     ```
   - Guest Wi-Fi and some campus networks block device-to-device traffic. A phone hotspot is a reliable alternative.
5. Create the share link after step 3. Links made earlier keep the old address.

### Walkthrough script (about 3 minutes)

1. **Issuer.** Sign in as `mentor@skillpass-demo.com`. Open *Issue*, choose *Professional skill certificate*, fill it in, and issue it. Point out that the claim link appears once. Then open *Issued* to show the credential as pending.
2. **Student.** Sign in as `amina@skillpass-demo.com`. Show *Waiting for you*, review an offer, and accept it. Open the wallet and note the status badges, including the expired workshop certificate.
3. **Share.** Open *Share*, tick the degree, the bootcamp certificate and the mentor attestation. Choose only the details to show. Unticked details stay off the page, and the student number is not even offered. Create the link and show the QR code.
4. **Employer.** Scan the QR code with the phone. No login. The page shows a green banner, each issuer with a "domain verified" note, the chosen details, and the states of each credential.
5. **The trust moment.** Keep the phone page open. On the computer run:
   ```bash
   python -m app.seed_demo --revoke
   ```
   This revokes the seeded mentor attestation, the oldest accepted credential on the mentor account. Refresh the phone. The banner turns red and that credential shows as revoked. Anyone who holds the QR code sees the change, with no action from the student.
6. **Admin (optional).** Sign in as the admin to show the five platform numbers and the issuer approval screen. Suspending an issuer makes all its credentials show as revoked.

### Reset the demo

`audit_logs` rejects updates and deletes on purpose, so the seed cannot be undone in place. To start over, drop and recreate the `skillpass` database, then run `alembic upgrade head` and `python -m app.seed_demo` again.

### Before presenting

- [ ] Phone reaches `/health` on your LAN address
- [ ] Share link created after `PUBLIC_BASE_URL` was set
- [ ] Verification page loads on the phone
- [ ] `--revoke` has not been run yet (it can only be run once per demo)
- [ ] Sign-in on the computer is fresh (sessions last 30 minutes)

## Roles and lifecycle

| Role | Can do |
|---|---|
| Student | Accept or decline offers, view the wallet, create and turn off share links |
| Issuer | Apply, then (once approved) manage templates, issue, re-send claim links, revoke |
| Admin | Approve, reject, suspend and reinstate issuers, view metrics |
| Verifier | Anonymous. Opens a share link. No account. |

Stored credential states: `pending`, then `accepted` or `declined` (final), and `accepted` then `revoked` (final). Expiry is computed from the credential's `validUntil` and never stored. Issuers must be approved before they can create templates, issue or revoke.

## API overview

Routes live under `/api/v1` unless noted.

| Method | Path | Who | Purpose |
|---|---|---|---|
| POST | `/auth/register` | Public | Student or issuer account |
| POST | `/auth/login` | Public | Returns an access token |
| GET | `/auth/me` | Signed in | Current user |
| GET | `/issuers` | Public | Approved issuer registry |
| POST | `/issuers/apply` | Issuer | Apply, returns the DNS TXT record to publish |
| GET | `/issuers/me` | Issuer | Own issuer profile and status |
| GET, POST | `/templates` | Issuer, approved to create | List (system and own), create |
| POST | `/credentials/issue` | Approved issuer | Validate, sign, return the one-time claim link |
| GET | `/credentials/issued` | Approved issuer | Credentials this issuer issued |
| POST | `/credentials/{id}/claim-link` | Approved issuer | Replace the claim link |
| POST | `/credentials/{id}/revoke` | Approved issuer | Revoke with a reason |
| GET | `/claims/{token}` | Student | Preview an offer from a claim link |
| POST | `/credentials/{id}/accept`, `/reject` | Student | Accept or decline an offer |
| GET | `/wallet`, `/wallet/incoming`, `/wallet/{id}` | Student | Credentials, offers, one credential |
| GET, POST | `/shares` | Student | List, create a share link |
| DELETE | `/shares/{id}` | Student | Turn off a link |
| GET | `/verify/{token}` | Public | JSON verification result |
| GET | `/admin/issuers` | Admin | List issuers |
| POST | `/admin/issuers/{id}/approve`, `/reject`, `/suspend` | Admin | Decide on an issuer |
| GET | `/admin/metrics` | Admin | The five platform numbers |

At the site root, outside `/api/v1`:

| Path | Purpose |
|---|---|
| `/v/{token}` | Public verification page (HTML) |
| `/issuers/{slug}/did.json` | Issuer's DID document with its public keys |
| `/health` | Health check |

## Security notes

- Claim links and share tokens are 256-bit random values. Only their SHA-256 hashes are stored. The full link is shown once.
- Audit logs hold token prefixes and hashes, never full links, emails, passwords or tokens. A redaction layer and tests enforce this.
- `audit_logs` is append-only, enforced by a database trigger that blocks update, delete and truncate.
- The verification page sends `Cache-Control: no-store`, `Referrer-Policy: no-referrer` and a strict Content-Security-Policy. It loads no scripts or external resources.
- Rate limits: 10 per minute on login and registration, 60 per minute on verification. Behind a reverse proxy, configure trusted forwarded headers so the real client address is used.
- Registration accepts only `student` and `issuer`. Admins are created by the bootstrap command.

## Known limitations

- **Email is not verified at registration.** A person could register with someone else's address and see that person's offers. Add emailed one-time codes before real use.
- **No refresh tokens.** Sessions end after 30 minutes.
- **Access token is kept in `localStorage`.** An httpOnly cookie would be safer.
- **Domain ownership is checked by the admin by hand.** Issuers publish a DNS TXT record and the admin confirms it.
- **Claim links are shown in the UI, not emailed or texted.** There is no mail or SMS provider.
- **Not built:** magic link or OTP login, PDF export, offline QR verification, key rotation screen, data export and deletion, evidence file uploads, SD-JWT.
- **No production deployment setup** (Docker, HTTPS, proxy).

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `ValidationError` for `database_url`, `jwt_secret` and others | `.env` is missing or the command ran outside `skillpass-api`. |
| `ValueError: secret must be set` | A secret is still `CHANGE_ME` or shorter than 32 characters. |
| `KeyError: '0001'` or a revision not found | A migration file disagrees with the chain. Run `alembic history` and check each file's `down_revision`. |
| `permission denied for schema public` | Run `GRANT ALL ON SCHEMA public TO skillpass;` in that database. |
| psycopg cannot load `libpq` | Run `pip install "psycopg[binary]"`. |
| Tests exit with "Set TEST_DATABASE_URL" | Add it to `.env`. Its database name must end in `_test`. |
| Phone cannot open the share link | See "Make the link work on a phone". |
| `--revoke` says nothing to revoke | It lists the mentor credentials and their states. It may already be revoked. |

## Design notes

`docs/design-v2.md` records the decisions made while building and the corrections to the original plan.
