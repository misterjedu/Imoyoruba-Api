# Supabase Cloud setup (no Docker)

Follow these steps once. You only need a free [Supabase](https://supabase.com) account.

## 1. Create a project

1. Go to [supabase.com/dashboard](https://supabase.com/dashboard) → **New project**.
2. Pick a name (e.g. `imoyoruba`), region, and database password. **Save the password.**

## 2. Copy API keys

**Project Settings → API**

Supabase now shows **Publishable** and **Secret** keys (your screenshot). Map them like this:

| `.env` variable | Supabase dashboard (new keys) |
|-----------------|-------------------------------|
| `SUPABASE_URL` | Project URL (top of API page) |
| `SUPABASE_ANON_KEY` | **Publishable key** (`sb_publishable_...`) |
| `SUPABASE_SERVICE_ROLE_KEY` | **Secret key** (`sb_secret_...`) — server only, never in the web app |
| `SUPABASE_JWT_SECRET` | **Optional.** Only if you use the **Legacy JWT Secret** tab |

### JWT (Signing Keys — your screenshot)

Supabase moved from one shared **Legacy JWT Secret** to **JWT Signing Keys** (key IDs, rotation).

**You do not need to copy a JWT secret into `.env` for new projects.**  
If `SUPABASE_URL` is set, the API verifies tokens automatically via:

```text
https://[PROJECT-REF].supabase.co/auth/v1/.well-known/jwks.json
```

Only add `SUPABASE_JWT_SECRET` if you switch to the **Legacy JWT Secret** tab (HS256).

If auth fails with the new API keys, open the **Legacy anon, service_role API keys** tab and use those in the same two variables instead.

## 3. Database URLs

**Project Settings → Database → Connection string**

You need **two** URLs (same password, different hosts/ports):

### A) Direct — for migrations (`alembic`)

- Tab: **URI**
- Mode: **Session** (or direct `db....supabase.co:5432`)

Example shape:

```text
postgresql://postgres.[PROJECT-REF]:[YOUR-PASSWORD]@aws-0-[region].pooler.supabase.com:5432/postgres
```

In `.env` set **`DATABASE_MIGRATION_URL`** (change prefix for Python):

```env
# Prefer session pooler (port 5432) — works when db.*.supabase.co does not resolve
DATABASE_MIGRATION_URL=postgresql+asyncpg://postgres.[PROJECT-REF]:[YOUR-PASSWORD]@aws-0-[region].pooler.supabase.com:5432/postgres
```

Or the **direct** host from the dashboard if it resolves on your network:

```env
DATABASE_MIGRATION_URL=postgresql+asyncpg://postgres:[YOUR-PASSWORD]@db.[PROJECT-REF].supabase.co:5432/postgres
```

### B) Pooler — for the running API (`uvicorn`)

- Mode: **Transaction** (port **6543**) recommended for the API

```env
DATABASE_URL=postgresql+asyncpg://postgres.[PROJECT-REF]:[YOUR-PASSWORD]@aws-0-[region].pooler.supabase.com:6543/postgres
```

Always use prefix `postgresql+asyncpg://` (not `postgresql://`).

Set:

```env
DATABASE_SSL=true
# Only if you see CERTIFICATE_VERIFY_FAILED on a dev Mac / corporate proxy:
# DATABASE_SSL_VERIFY=false
```

## 4. Storage bucket (audio / images)

1. **Storage → New bucket**
2. Name: `entry-assets`
3. You can keep it **private**; the API signs upload URLs with the service role.

`SUPABASE_STORAGE_BUCKET=entry-assets` in `.env`.

## 5. Auth settings (local web)

**Authentication → URL configuration** (when testing sign-up on localhost):

- Site URL: `http://localhost:3000`
- Redirect URLs: add `http://localhost:3000/**`

Email sign-up may require confirming email unless you disable confirmation in Auth settings for dev.

### 5b. Password reset redirect URLs

The web app sends a locale-aware `redirect_to` when users request a reset link. Allow these paths in **Authentication → URL configuration → Redirect URLs**:

| Environment | URLs to allow |
|-------------|---------------|
| Local | `http://localhost:3000/reset-password`, `http://localhost:3000/en/reset-password` |
| Production | `https://[your-domain]/reset-password`, `https://[your-domain]/en/reset-password` |

A wildcard such as `http://localhost:3000/**` also works for local dev.

If **Site URL** is `http://localhost:3000/en` and `redirect_to` is missing from the allowlist, Supabase sends users to `/en#access_token=...` (home) instead of `/en/reset-password`. The web app auto-forwards recovery hashes to the reset page, but you should still add the URLs above so email links land directly on the right screen.

Flow: user submits email on `/forgot-password` → API calls Supabase `POST /auth/v1/recover` → email link lands on `/reset-password#access_token=...&type=recovery` → user sets a new password → API calls Supabase `PUT /auth/v1/user`.

## 5c. Custom auth emails (avoid generic Supabase mail)

Default Supabase emails use `noreply@mail.app.supabase.io` and generic “powered by Supabase” copy. Customize in the dashboard (no app code required):

### Branded templates (quick)

**Authentication → Email Templates → Reset password**

- Edit subject, heading, body HTML, and CTA text for Imọ̀Yorùbá.
- Template variables include `{{ .ConfirmationURL }}` and `{{ .SiteURL }}`.
- Removes generic footer text from the template body; sender may still be Supabase until custom SMTP is enabled.

### Custom SMTP (production)

**Authentication → SMTP Settings → Enable custom SMTP**

1. Verify your domain (e.g. `imoyoruba.org`) with DNS (SPF, DKIM, DMARC).
2. Connect a provider (e.g. [Resend](https://resend.com), SendGrid, Postmark, AWS SES).
3. Set sender to e.g. `Imọ̀Yorùbá <noreply@imoyoruba.org>`.
4. Re-test forgot-password; emails should use your domain and templates.

### Auth hooks (advanced)

**Authentication → Auth Hooks → Send Email** — route delivery through your own service if you need full control over HTML, analytics, or per-locale email content.

## 6. Apply schema and seed

```bash
cd imoyoruba-api
cp .env.example .env
# Edit .env with the values above

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

alembic upgrade head
python -m scripts.seed
uvicorn app.main:app --reload --port 8000
```

Check: http://localhost:8000/v1/health → `{"status":"ok"}`

List proverbs: http://localhost:8000/v1/domains/owe/entries

## 7. Web app

```bash
cd imoyoruba-web
cp .env.local.example .env.local
```

```env
NEXT_PUBLIC_API_URL=http://localhost:8000/v1
```

```bash
npm run dev
```

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `SSL required` | Set `DATABASE_SSL=true` |
| `CERTIFICATE_VERIFY_FAILED` | Local dev only: `DATABASE_SSL_VERIFY=false` (corporate proxy) |
| `nodename nor servname` for `db.*.supabase.co` | Use **session pooler** on port **5432** for `DATABASE_MIGRATION_URL` |
| Alembic connection fails | Use `DATABASE_MIGRATION_URL` on port **5432** (session or direct host) |
| `%` in password breaks Alembic | URL-encode `%` as `%25`, `$` as `%24` in connection strings |
| Auth returns 503 | Fill all `SUPABASE_*` keys in `.env` |
| Register says confirm email | Check inbox or disable email confirm in Supabase Auth (dev only) |
| Empty proverb list | Run `python -m scripts.seed` after migrations |
