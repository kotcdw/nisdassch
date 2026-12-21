# Deploy NISDAS SMS to Render

## One-time setup

### 1. Push to GitHub
```powershell
cd C:\dev\nisdas.com
git init
git add .
git commit -m "Initial NISDAS SMS v2 — ready for Render"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/nisdas-sms.git
git push -u origin main
```

### 2. Create the Render services

Go to https://dashboard.render.com and click **"New +" → "Blueprint"**.
Point it at your GitHub repo. Render will read `render.yaml` and create:

- Web service `nisdas-sms` (Python / gunicorn)
- Postgres database `nisdas-db` (starter plan)

### 3. Set secret environment variables (Render dashboard)

After the first deploy, open the web service → **Environment** → set these
(marked `sync: false` in `render.yaml`, so Render won't commit them):

| Key                       | Value                                   |
|---------------------------|-----------------------------------------|
| HUBTEL_CLIENT_ID          | (your Hubtel API client id)             |
| HUBTEL_CLIENT_SECRET      | (your Hubtel API client secret)         |
| HUBTEL_MERCHANT_NUMBER    | (your Hubtel merchant number)           |
| HUBTEL_CALLBACK_URL       | https://nisdas-sms.onrender.com/billing/hubtel/callback/ |
| HUBTEL_SMS_CLIENT_ID      | (your Hubtel SMS client id)             |
| HUBTEL_SMS_CLIENT_SECRET  | (your Hubtel SMS client secret)         |
| HUBTEL_SMS_FROM           | NISDAS                                  |

Leave them blank to keep simulation mode.

### 4. Create the superuser once the first deploy succeeds

Render dashboard → service → **Shell** tab:
```
python manage.py createsuperuser
```

### 5. (Optional) Custom domain
Service → **Settings** → **Custom Domain** → add `nisdas.com` and `www.nisdas.com`.
Point your DNS CNAMEs to Render, and add both to `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` env vars.

## Later — redeploying

Each `git push origin main` triggers a new build automatically.

Migrations run on every deploy (`buildCommand` includes `python manage.py migrate --noinput`),
so new models go live without manual steps.

## Shell access on Render

You can open a shell on the running container from the service's **Shell** tab:
```
python manage.py shell
python manage.py migrate
python manage.py collectstatic --noinput
```
