# NISDAS — Pre-go-live checklist

This document lists everything that must be true before the School switches
DNS to point at the production server. Tick each item as you complete it.

## 1 · Server & infrastructure

- [ ] Hostinger VPS provisioned (min 2 vCPU, 4 GB RAM, 40 GB SSD)
- [ ] Docker + Docker Compose installed
- [ ] Domain DNS A record pointed at the VPS IP
- [ ] HTTPS certificate issued (Let's Encrypt via nginx; see `deploy/nginx.conf`)
- [ ] Firewall: ports 80/443/22 only; SSH key-based login
- [ ] UFW or Hostinger firewall rules active

## 2 · Application environment

- [ ] `.env.production` filled in from `.env.production.example`
      (`SECRET_KEY`, `POSTGRES_PASSWORD`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`,
       `HUBTEL_*`, `EMAIL_*`, `INITIAL_ADMIN_*`)
- [ ] `DEBUG=False` confirmed
- [ ] `SECRET_KEY` is a long random string, never the example value
- [ ] `BACKUP_DIR=/backups` set; volume mounted
- [ ] `CORS_ALLOWED_ORIGINS` has ONLY the live front-end origin — no wildcards
- [ ] `SECURE_HSTS_SECONDS=31536000` (one year)

## 3 · Database

- [ ] PostgreSQL 16 container up and healthy
- [ ] Migrations applied:  `docker compose exec web python manage.py migrate`
- [ ] Initial admin created via `seed_initial_data`
- [ ] Optional smoke-test data loaded:  `seed_smoke_test`
- [ ] First manual backup verified:  `backup_database` writes `/backups/nisdas-*.sql.gz`
- [ ] `backup` service running; cron entry `0 2 * * *` installed

## 4 · Auth & accounts

- [x] Password reset flow (email) implemented
- [x] Rate limiting on login (10/min), OTP (10/hr), password reset (5/hr)
- [x] Session cookies `Secure` + `HttpOnly` in production
- [x] CSRF cookie `Secure` in production
- [x] JWT access 12h / refresh 14d with rotation + blacklist-after-use
- [ ] Default `admin` or `nisdas` seed account removed OR its password changed
- [ ] First-login forced password change for every seeded account

## 5 · Privacy, Terms & consent

- [x] `/privacy` page live with real School content
- [x] `/terms` page live with real School content
- [x] Consent modal shown at first sign-in; records version + timestamp
- [ ] Head teacher has reviewed both documents
- [ ] Data Protection Commission registration (Ghana) — if not already done

## 6 · Security hardening

- [x] Strict Content-Security-Policy on API responses
- [x] `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`
- [x] `Permissions-Policy` restricts geolocation/camera/mic/payment
- [x] HSTS one year, includeSubDomains + preload
- [x] `SECURE_SSL_REDIRECT = True` off localhost
- [ ] nginx TLS config scored A+ on SSL Labs (deployment step)
- [ ] `/admin/` restricted to admin IP range OR behind basic auth
- [ ] Error pages don't leak stack traces (verify `DEBUG=False`)

## 7 · Email & SMS

- [ ] Transactional email tested (password reset lands in a real inbox)
- [ ] `EMAIL_HOST / PORT / USER / PASSWORD / USE_TLS` set
- [ ] `DEFAULT_FROM_EMAIL` set to a valid School address with SPF/DKIM
- [ ] Hubtel SMS test sent to the headmaster's phone
- [ ] SMS sender ID approved by NCA

## 8 · Payments (Hubtel)

- [ ] Hubtel live credentials in env
- [ ] Callback URL registered with Hubtel: `https://<domain>/billing/hubtel/callback/`
- [ ] One test payment of GHS 1 processed, reconciled in Billing

## 9 · Backups & recovery

- [x] Daily automated backup at 02:00 UTC
- [x] Retention: 7 daily + 4 weekly + 12 monthly
- [ ] Off-site backup copy configured (rsync/S3/other) — RECOMMENDED
- [ ] Restore drill done: pulled a backup and restored into a scratch DB

## 10 · Monitoring

- [ ] Uptime check configured (UptimeRobot, Hostinger monitoring)
- [ ] Error reporting (Sentry) — OPTIONAL
- [ ] Log rotation configured (Docker already caps at 10MB per file by default)
- [ ] Ops endpoints verified: `/api/v1/ops/backups/`, `/ops/security/`, `/ops/system/`

## 11 · Final smoke test (do on launch day, in order)

1. Sign in as admin → change password immediately
2. Create 1 real staff account → log in as them in incognito
3. Enrol 1 real pupil + guardian → verify the ID card prints
4. Record a sample fee payment → verify the receipt downloads
5. Send 1 test SMS → verify delivery on a real handset
6. Generate every report under /reports → verify each PDF opens
7. Upload a lesson plan in Lesson Notes → verify AI generation
8. Trigger a manual backup → verify file appears in `/backups`
9. Sign out, try `Forgot password` flow end-to-end on a real mailbox
10. Enable SPA PWA install prompt on a parent's phone → verify it adds to home screen

Only when every box is ticked is the system considered live.
