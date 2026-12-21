# SkillPass

A verifiable credential platform for issuing, sharing, and verifying academic and professional credentials.

Issuers create credential templates, issue signed credentials to students, and students share selected claims through a QR code or link. Anyone can verify a shared credential without an account.

## Features

- Issuer onboarding with approval workflow and issuer key management
- Credential templates with JSON Schema validation
- Credential issuance with schema-checked claims
- Student wallet with pending, accepted, revoked, and expired credentials
- Selective disclosure: students choose which claims to reveal
- QR-code and link-based sharing with optional expiry
- Public verification with signature, revocation, and expiry checks
- Issuer dashboard with counts, recent revocations, and a 30-day issuance series
- Responsive React frontend with loading, empty, and error states

## Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI, SQLAlchemy 2.x, Pydantic v2, Alembic |
| Database | PostgreSQL |
| Auth | JWT access tokens with role-based access control |
| Signing | Ed25519 signatures over canonicalized credential payloads |
| Key storage | Fernet-encrypted issuer private keys |
| Frontend | React, TypeScript, Vite, React Query, Tailwind CSS |
| QR | html5-qrcode for scanning, qrcode.react for generation |
| Tests | pytest, pytest-cov, Postgres test database |

## Project Structure

```text
.
├── app/
│   ├── api/v1/          # Route handlers
│   ├── core/            # Config, security, dependencies
│   ├── db/              # Base, session, migrations
│   ├── models/          # SQLAlchemy models
│   ├── schemas/         # Pydantic request/response models
│   └── services/        # Signing, templates, verification logic
├── alembic/             # Database migrations
├── tests/               # Unit and integration tests
├── frontend/
│   ├── src/api/         # API client and types
│   ├── src/features/    # Issuer, wallet, verification pages
│   └── src/router.tsx
├── .env.example
├── alembic.ini
├── pytest.ini
└── README.md
```

## Getting Started

### Prerequisites

- Python 3.11+
- PostgreSQL 14+
- Node.js 20+
- npm 10+

### Backend

```bash
git clone <repository-url>
cd skillpass

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env
# Edit .env with your database URL and secrets

createdb skillpass
alembic upgrade head

uvicorn app.main:app --reload
```

The API runs at `http://localhost:8000`.

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- Health check: `http://localhost:8000/health`

### Frontend

```bash
cd frontend
npm install

cp .env.example .env
# Set VITE_API_URL=http://localhost:8000/api/v1

npm run dev
```

The app runs at `http://localhost:5173`.

## Environment Variables

Create `.env` in the backend root:

```env
# Application
APP_NAME=SkillPass
ENVIRONMENT=development
DEBUG=true
FRONTEND_URL=http://localhost:5173

# Database
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/skillpass

# Authentication
SECRET_KEY=replace-with-a-long-random-string
ACCESS_TOKEN_EXPIRE_MINUTES=60
ALGORITHM=HS256

# Issuer private-key encryption
# Generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
FERNET_KEY=replace-with-a-generated-fernet-key

# Email (optional in development)
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM_EMAIL=no-reply@example.com
```

Create `.env` in `frontend/`:

```env
VITE_API_URL=http://localhost:8000/api/v1
```

Never commit real `.env` files. Use `.env.example` as the template.

## Database Migrations

```bash
# Create a migration after changing a model
alembic revision --autogenerate -m "describe the change"

# Apply migrations
alembic upgrade head

# Roll back one migration
alembic downgrade -1

# Show current revision
alembic current

# Show migration history
alembic history
```

## API Overview

All routes are prefixed with `/api/v1`.

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| POST | `/auth/register` | Public | Create an account |
| POST | `/auth/login` | Public | Obtain an access token |
| GET | `/auth/me` | Authenticated | Current user profile |
| POST | `/issuers/apply` | Student | Apply to become an issuer |
| GET | `/issuers/me` | Issuer | Issuer profile and status |
| PATCH | `/issuers/me` | Issuer | Update issuer profile |
| GET | `/issuers/me/summary` | Issuer | Dashboard summary |
| GET | `/issuers/pending` | Admin | Pending issuer applications |
| POST | `/issuers/{id}/approve` | Admin | Approve an issuer |
| POST | `/issuers/{id}/reject` | Admin | Reject an issuer |
| POST | `/issuers/{id}/suspend` | Admin | Suspend an issuer |
| GET | `/templates` | Issuer | List own templates |
| POST | `/templates` | Approved issuer | Create a template |
| GET | `/templates/{id}` | Issuer | Get a template |
| PATCH | `/templates/{id}` | Approved issuer | Update a template |
| DELETE | `/templates/{id}` | Approved issuer | Delete an unused template |
| POST | `/credentials/issue` | Approved issuer | Issue a credential |
| GET | `/credentials` | Issuer | List issued credentials |
| GET | `/credentials/{id}` | Owner or issuer | Get a credential |
| POST | `/credentials/{id}/accept` | Student | Accept a pending credential |
| POST | `/credentials/{id}/revoke` | Issuer | Revoke a credential |
| GET | `/wallet` | Student | List wallet credentials |
| POST | `/shares` | Student | Create a share link |
| GET | `/shares` | Student | List active share links |
| DELETE | `/shares/{id}` | Student | Revoke a share link |
| GET | `/verify/{token}` | Public | Verify a shared credential |
| GET | `/health` | Public | Service health |

## Roles

| Role | Capabilities |
|---|---|
| Student | Accept credentials, manage wallet, create and revoke share links |
| Issuer | Manage templates, issue and revoke credentials, view dashboard |
| Admin | Review issuer applications, approve, reject, or suspend issuers |

Issuers must be approved before creating templates or issuing credentials. A
suspended issuer's credentials are reported as revoked during verification.

## Credential Lifecycle

```text
pending -> accepted -> revoked
                     -> expired
```

- `pending`: issued but not yet accepted by the student
- `accepted`: in the student's wallet and shareable
- `revoked`: withdrawn by the issuer
- `expired`: past its expiry date

Schema changes and template deletion are blocked once a credential has been
issued from that template.

## Verification

A public verification checks:

1. The credential signature matches the issuer's public key.
2. The issuer is approved and not suspended.
3. The credential has not been revoked.
4. The credential has not expired.
5. The share link has not expired or been revoked.
6. Only the claims selected by the student are returned.

Verification results never expose undisclosed claims, student email addresses,
or internal identifiers beyond what the share permits.

## Testing

### Unit tests

```bash
pytest tests/ -v
```

Covers signing, tamper detection, key encryption, template validation, and
verification status logic.

### Integration tests

Integration tests require a separate Postgres database:

```bash
createdb skillpass_test
export TEST_DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5432/skillpass_test"

pytest tests/ -v
```

Covers issuance, authorization, acceptance, sharing, selective disclosure,
revocation, expiry, and public verification.

### Coverage

```bash
pytest --cov=app --cov-report=term-missing
```

### Frontend checks

```bash
cd frontend
npm run lint
npm run build
```

## Security Notes

- Issuer private keys are encrypted at rest with Fernet and never returned by the API.
- Credential payloads are canonicalized before signing to prevent signature mismatches.
- Access tokens are short-lived; rotate `SECRET_KEY` before production.
- Share tokens should be generated with `secrets.token_urlsafe`.
- Rate-limit `/auth/login` and `/verify/{token}` in production.
- Serve the API over HTTPS only.
- Set restrictive CORS origins in production.
- Back up the database and the `FERNET_KEY` separately; losing the key makes
  existing issuer private keys unrecoverable.
- Do not log request bodies for issuance or authentication routes.

## Deployment Checklist

- [ ] `ENVIRONMENT=production` and `DEBUG=false`
- [ ] Strong `SECRET_KEY` and `FERNET_KEY` set via the platform's secret manager
- [ ] `DATABASE_URL` points to a managed Postgres instance with backups
- [ ] `alembic upgrade head` runs during release
- [ ] CORS restricted to the production frontend origin
- [ ] HTTPS enforced
- [ ] Rate limiting enabled on auth and verification routes
- [ ] Error monitoring and structured logging configured
- [ ] Frontend built with `npm run build` and served statically

## Contributing

1. Create a feature branch.
2. Add tests for new behavior.
3. Run `pytest` and `npm run build`.
4. Open a pull request with a clear description.

## License

MIT
