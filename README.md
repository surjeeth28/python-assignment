# SkillBridge Attendance API

FastAPI backend for the fictional SkillBridge attendance management system. It implements JWT login, role-based access control, batch invites, session creation, attendance marking, summaries, and the extra short-lived read-only Monitoring Officer token.

## Live API

Live base URL: `NOT DEPLOYED`

Deployment notes: I completed the local API, seed script, and tests. I did not deploy to Railway/Render/Fly.io from this environment, so the deployment task is documented as incomplete. The app is deployment-ready through `uvicorn src.main:app --host 0.0.0.0 --port $PORT` with `DATABASE_URL`, `JWT_SECRET`, and `MONITORING_API_KEY` configured as platform secrets.

## Local Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python -m src.seed
uvicorn src.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for interactive API docs.

Run tests:

```bash
pytest
```

## Seeded Accounts

All seeded accounts use password `Password123!`.

| Role | Email |
| --- | --- |
| Institution | `institution1@example.com` |
| Institution | `institution2@example.com` |
| Trainer | `trainer1@example.com` |
| Trainer | `trainer2@example.com` |
| Trainer | `trainer3@example.com` |
| Trainer | `trainer4@example.com` |
| Student | `student01@example.com` |
| Programme Manager | `pm@example.com` |
| Monitoring Officer | `monitor@example.com` |

## JWT Payloads

Standard 24-hour login token:

```json
{
  "sub": "1",
  "user_id": 1,
  "role": "student",
  "type": "access",
  "scope": "standard",
  "iat": 1767225600,
  "exp": 1767312000
}
```

Monitoring Officer 1-hour scoped token:

```json
{
  "sub": "7",
  "user_id": 7,
  "role": "monitoring_officer",
  "type": "monitoring",
  "scope": "monitoring:read",
  "iat": 1767225600,
  "exp": 1767229200
}
```

In a real deployment I would rotate `JWT_SECRET` with a `kid` header and a short overlap period, store refresh/session records server-side, and revoke tokens by user/session id when a user is disabled or credentials are reset.

Current security limitation: there is no refresh-token store or denylist, so a stolen JWT remains valid until expiry. With more time I would add persisted sessions, refresh token rotation, and token revocation.

## Curl Examples

Set the base URL:

```bash
BASE=http://127.0.0.1:8000
```

Signup:

```bash
curl -X POST "$BASE/auth/signup" -H "Content-Type: application/json" -d "{\"name\":\"New Student\",\"email\":\"new.student@example.com\",\"password\":\"Password123!\",\"role\":\"student\"}"
```

Login:

```bash
curl -X POST "$BASE/auth/login" -H "Content-Type: application/json" -d "{\"email\":\"trainer1@example.com\",\"password\":\"Password123!\"}"
```

Create batch as trainer or institution:

```bash
curl -X POST "$BASE/batches" -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d "{\"name\":\"Evening Python\",\"institution_id\":1}"
```

Create invite as trainer:

```bash
curl -X POST "$BASE/batches/1/invite" -H "Authorization: Bearer $TRAINER_TOKEN"
```

Join batch as student:

```bash
curl -X POST "$BASE/batches/join" -H "Authorization: Bearer $STUDENT_TOKEN" -H "Content-Type: application/json" -d "{\"token\":\"INVITE_TOKEN\"}"
```

Create session as trainer:

```bash
curl -X POST "$BASE/sessions" -H "Authorization: Bearer $TRAINER_TOKEN" -H "Content-Type: application/json" -d "{\"batch_id\":1,\"title\":\"Python Basics\",\"date\":\"2026-05-01\",\"start_time\":\"10:00:00\",\"end_time\":\"12:00:00\"}"
```

Mark attendance as student:

```bash
curl -X POST "$BASE/attendance/mark" -H "Authorization: Bearer $STUDENT_TOKEN" -H "Content-Type: application/json" -d "{\"session_id\":1,\"status\":\"present\"}"
```

Session attendance as trainer:

```bash
curl "$BASE/sessions/1/attendance" -H "Authorization: Bearer $TRAINER_TOKEN"
```

Batch summary as institution:

```bash
curl "$BASE/batches/1/summary" -H "Authorization: Bearer $INSTITUTION_TOKEN"
```

Institution summary as programme manager:

```bash
curl "$BASE/institutions/1/summary" -H "Authorization: Bearer $PM_TOKEN"
```

Programme summary as programme manager:

```bash
curl "$BASE/programme/summary" -H "Authorization: Bearer $PM_TOKEN"
```

Get a Monitoring Officer scoped token:

```bash
curl -X POST "$BASE/auth/monitoring-token" -H "Authorization: Bearer $MONITOR_LOGIN_TOKEN" -H "Content-Type: application/json" -d "{\"key\":\"skillbridge-monitoring-dev-key\"}"
```

Read monitoring attendance:

```bash
curl "$BASE/monitoring/attendance" -H "Authorization: Bearer $MONITORING_SCOPED_TOKEN"
```

## Schema Decisions

`batch_trainers` is a many-to-many table so one batch can have multiple trainers and one trainer can support multiple batches.

`batch_invites` stores a generated token, creator, expiry, and a `used` flag. The implementation treats invites as single-use links to avoid accidental resharing.

The Monitoring Officer has a dual-token flow. The normal login token proves identity, then `/auth/monitoring-token` requires a configured API key and returns a scoped `monitoring:read` token. `/monitoring/attendance` rejects normal login tokens.

SQLite is the default local database to keep setup simple. `DATABASE_URL` can be changed to a PostgreSQL URL for Neon or another managed database.

## Status

Fully working locally: signup, login, RBAC on protected endpoints, batch creation, invite generation, joining batches, session creation, attendance marking, attendance listing, summary endpoints, Monitoring Officer scoped token, seed script, and five required pytest tests.

Partially done: deployment. The code is ready for a platform deployment, but no public URL is configured here.

Skipped: database migrations and production-grade token/session revocation.

One thing I would do differently with more time: add Alembic migrations and a small deployment smoke-test script that logs in as each seeded role and verifies the expected 200/401/403/405 responses.
