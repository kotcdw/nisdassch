# NISDAS SMS v2 — Go-live runbook

**Target domain:** `nisdas.com` · **Stack:** Django 5 + PostgreSQL 16 + Vue 3 + Hubtel + (optional) SIONAI

---

## 1 · One-time setup on your laptop

```powershell
# From the project root (C:\dev\nisdassch)

# 1a) Install and build the Vue frontend  (produces frontend/dist/)
cd frontend
npm install
npm run build
cd ..

# 1b) Generate a production Django SECRET_KEY
python -c "import secrets; print(secrets.token_urlsafe(64))"

# 1c) Copy the env template and fill in real values
copy .env.production.example .env
# then edit .env — paste the SECRET_KEY, set Hubtel keys, AI keys, ALLOWED_HOSTS
```

## 2 · Hostinger VPS — the recommended path

If your Hostinger plan is **KVM 1 or higher**, you can run everything there.

```bash
# On the VPS as root
apt update && apt install -y docker.io docker-compose-plugin git ufw certbot
ufw allow OpenSSH && ufw allow http && ufw allow https && ufw --force enable

# Clone the project (push your repo first, or scp the folder up)
git clone <YOUR_REPO_URL> /opt/nisdas
cd /opt/nisdas

# Put the .env file you built locally on the VPS at /opt/nisdas/.env
scp .env user@vps:/opt/nisdas/.env

# Get a Let's Encrypt cert
certbot certonly --standalone -d nisdas.com -d www.nisdas.com \
  --agree-tos -m head@nisdas.edu.gh --non-interactive
mkdir -p deploy/certs
ln -sf /etc/letsencrypt/live/nisdas.com deploy/certs/live/nisdas.com

# Bring up the whole stack
docker compose -f docker-compose.prod.yml up -d --build

# First-run bootstrap (idempotent — safe to re-run)
docker compose -f docker-compose.prod.yml exec web \
  python manage.py seed_initial_data

# Smoke-test
docker compose -f docker-compose.prod.yml logs -f web
```

## 3 · DNS — point nisdas.com at the VPS

In Hostinger's DNS editor for `nisdas.com`:

- `A @` → your VPS IP
- `A www` → your VPS IP
- Let TTL default to 14400.

After DNS propagates (usually 15-60 min) browse to `https://nisdas.com`.

## 4 · Hostinger *shared* hosting — Vue only

If you're on a shared plan (no Docker, no Python), only the Vue build goes to Hostinger:

- Upload the contents of `frontend/dist/` to `public_html/`.
- The Django backend has to live somewhere else — Render is the fastest (one-click).
- Edit `frontend/.env.production` so `VITE_API_BASE_URL=https://api.nisdas.com/api/v1` before `npm run build`.

## 5 · Render — the fast alternative

```bash
# From the project root — Render reads render.yaml automatically
git push
```

Then in the Render dashboard paste the env vars from `.env` and click Deploy. PostgreSQL is a sibling service.

## 6 · Hardening before opening to teachers

- [ ] Change the default head password immediately after first sign-in.
- [ ] Confirm `DEBUG=False` in `.env`.
- [ ] Confirm `ALLOWED_HOSTS` matches the live domain exactly.
- [ ] Try the forgot-password flow — set `EMAIL_*` env vars if it doesn't send.
- [ ] Hubtel sandbox vs production keys — swap when you're ready to take real money.
- [ ] Set up a daily `pg_dump` cron: `docker compose exec -T db pg_dump -U nisdas nisdas_prod | gzip > /opt/backups/$(date +%F).sql.gz`
- [ ] Monitor with `docker compose logs -f web` for the first week.

## 7 · Quick smoke-test checklist (post-deploy)

- [ ] Sign in as head
- [ ] Create a class, a programme, three students
- [ ] Take attendance for one class
- [ ] Issue an invoice, record a cash payment, check the receipt
- [ ] Generate a lesson note (templates path first, then flip AI on)
- [ ] Open the Analytics overview — figures should render
- [ ] Open a report preview — PDF should render in the right-pane
- [ ] Send a test SMS campaign to one number
- [ ] Try the parent portal with a seeded parent user
