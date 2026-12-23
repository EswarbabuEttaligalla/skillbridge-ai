# Platform Admin Bootstrap Guide

SkillBridge AI has **no public admin registration** and no hardcoded
credentials. The first `platform_admin` is created by a one-time,
environment-controlled bootstrap. Whether a production platform admin
already exists must be verified — never assume it.

## Option A — GitHub Actions (recommended, no shell needed)

Render Free has no shell, so use the manual workflow
`.github/workflows/bootstrap-admin.yml`:

1. GitHub repo → Settings → Secrets and variables → Actions → add:
   - `SEED_ADMIN_EMAIL` — the email you will sign in with
   - `SEED_ADMIN_PASSWORD` — a strong password (12+ characters) that only
     you know; store it in your password manager
   - `SEED_ADMIN_NAME` — your display name (optional; empty/unset falls back to "Platform Admin")
   - `NEON_DIRECT_DATABASE_URL` — already present from the Neon migration
2. Actions → **Bootstrap Platform Admin (one-time)** → Run workflow.
   Leave *allow_additional* **unchecked** for the first admin.
3. The script refuses to run if a platform admin already exists, and
   refuses to silently promote an existing non-admin account. The action
   is recorded in the audit log (`admin.bootstrap`). Credentials are read
   only from secrets and never printed.
4. Sign in at https://skillbridge-ai-flax-zeta.vercel.app/login and open
   **Platform Administration** (`/admin`).
5. Afterwards, delete the `SEED_ADMIN_PASSWORD` secret from GitHub.

## Option B — Local terminal against Neon

```bash
cd backend
DATABASE_URL='postgresql+psycopg://…direct Neon string…' \
SEED_ADMIN_EMAIL='you@example.com' \
SEED_ADMIN_PASSWORD='<strong password>' \
SEED_ADMIN_NAME='Your Name' \
python -m scripts.seed_admin
```

Enter the connection string and password only in your own terminal /
provider dashboards — never in chat, git, or docs.

## Recovery / succession

- If the sole admin loses access: re-run the workflow with
  *allow_additional* checked (or `SEED_ADMIN_ALLOW_ADDITIONAL=true`
  locally) using a **new** email. This is the only authorised way to
  create another admin outside the product.
- Once signed in, an existing platform admin can create further admins
  via `POST /api/v1/admin/users` and suspend/reactivate accounts in
  `/admin` → Users. The last active platform admin cannot be suspended.
- Forgotten password: use the normal forgot-password email flow.
