# imoyoruba-api

FastAPI archive and publishing API for [Imọ̀Yorùbá](https://github.com/). Web and mobile clients call this service only — not Supabase directly.

## Stack

- **FastAPI** — `/v1` REST + OpenAPI docs at `/docs`
- **PostgreSQL** — Supabase Cloud (recommended) or optional local Docker
- **Supabase Auth** — JWT validation; register/login/refresh proxied through API
- **Python `nlp/`** — rule-based Yorùbá search normalization (v1)

## Do you need Docker?

**No — not if you use Supabase Cloud.** That is the recommended path: Postgres, Auth, and Storage all live in your Supabase project. You only need Python on your machine.

Docker is **optional** — use it only if you want a fully local Postgres without Supabase (see below).

## First-time setup (Supabase Cloud)

**Full guide:** [`docs/SUPABASE_CLOUD.md`](docs/SUPABASE_CLOUD.md)

1. Create a project at [supabase.com](https://supabase.com) and copy API keys + database URLs into `.env`.
2. Create Storage bucket `entry-assets`.

```bash
cd imoyoruba-api
cp .env.example .env
# Edit .env — see docs/SUPABASE_CLOUD.md

python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m scripts.check_env
alembic upgrade head
python -m scripts.seed
```

Run the one-time steps above once per machine (or again after schema changes).

## Start the app (after setup)

**API** — from `imoyoruba-api` with the venv active:

```bash
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

- Health: http://localhost:8000/v1/health  
- OpenAPI: http://localhost:8000/docs  

**Web** — from `imoyoruba-web` (set `NEXT_PUBLIC_API_URL=http://localhost:8000/v1` in `.env.local` first):

```bash
npm run dev
```

- Site: http://localhost:3000  

## Optional: local Docker Postgres

Skip this section if you already use Supabase Cloud.

Install [Docker Desktop](https://www.docker.com/products/docker-desktop/), then:

```bash
docker compose up -d
# In .env: DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:54322/imoyoruba
#          DATABASE_SSL=false
alembic upgrade head
python -m scripts.seed
uvicorn app.main:app --reload --port 8000
```

## Environment

See [`.env.example`](.env.example). Supabase Cloud uses:

- `DATABASE_URL` — transaction pooler (port **6543**) for the running API  
- `DATABASE_MIGRATION_URL` — session pooler or direct host (port **5432**) for `alembic upgrade head`  
- `DATABASE_SSL=true` (and `DATABASE_SSL_VERIFY=false` only for local dev behind a TLS proxy)  
- `SUPABASE_URL`, publishable/secret keys — see [`.env.example`](.env.example)

## Key endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/v1/health` | Health check |
| POST | `/v1/auth/register` | Sign up |
| POST | `/v1/auth/login` | Sign in |
| GET | `/v1/domains/owe/entries` | List proverbs |
| GET | `/v1/domains/owe/entries/search?q=` | Search |
| GET | `/v1/domains/owe/entries/{slug}?locale=` | Detail |
| POST | `/v1/domains/owe/entries` | Create (auth) |
| PATCH | `/v1/domains/owe/entries/{slug}` | Update (auth) |
| DELETE | `/v1/domains/owe/entries/{slug}` | Delete (creator or moderator/admin) |
| GET | `/v1/domains/owe/entries/{slug}/revisions/diff` | Revision diff (auth) |
| GET | `/v1/admin/users` | List profiles + search (`q=`) — **super_admin only** |
| PATCH | `/v1/admin/users/{user_id}/role` | Set role to `contributor` / `moderator` / `admin` — **super_admin only** |

### First super-admin (bootstrap)

Roles live in Postgres on `profiles.role`. The API does **not** allow promoting anyone to `super_admin` via `PATCH /admin/users/.../role`.

1. Sign up or sign in once, then copy the user id from **Supabase → Authentication → Users** or from `GET /v1/auth/me` as `user_id`.
2. In **Supabase → SQL Editor** (or any client against the same DB), run:

   `UPDATE profiles SET role = 'super_admin' WHERE id = '<user-uuid>';`

Additional super-admins: repeat the SQL step, or allow your product policy to expose `super_admin` via the admin API later (not recommended without audit controls).

## Tests

```bash
pytest
```
