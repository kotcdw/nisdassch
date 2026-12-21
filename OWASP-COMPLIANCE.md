# OWASP Top 10 (2021) compliance — NISDAS

Status at the current release. "Mitigated" means we meet OWASP ASVS L1 for
that category; "Partial" means we meet most of it with known gaps noted.

## A01 — Broken Access Control  ·  Mitigated

- RBAC with eight built-in roles (Super Admin, Head, Admin, Bursar, Teacher,
  Parent, Student, plus Canteen Clerk via custom role).
- Module-scoped grants: each role may only reach the modules the Super Admin
  has ticked. 24 modules across 7 groups.
- Report-kind permissions: each of the 23 export kinds maps to its source
  module; a role must have that module to download the report.
- IDOR helper (`nisdas.security.idor.require_owner_or_role`) raises 404 on
  unauthorised detail access — doesn't leak existence.
- Every write endpoint checks `permission_classes`; default is
  `IsAuthenticated` + Django admin requires superuser.

## A02 — Cryptographic Failures  ·  Mitigated

- TLS 1.2+ enforced by nginx config; HSTS one year + preload.
- Passwords hashed with PBKDF2-SHA256, Django default (~600k iterations).
- JWT signed with HS256 using a 64+ byte `SECRET_KEY` from the environment.
- CSRF and session cookies `Secure` + `HttpOnly` + `SameSite=Lax` in production.
- Password reset tokens are Django's single-use, 24-hour tokens.
- SMS opt-out tokens are 24-byte cryptographically random URL-safe strings.

## A03 — Injection  ·  Mitigated

- All DB access via Django ORM; no raw SQL anywhere in app code.
- All subprocess calls (backup scripts only) use static command arrays — no
  shell=True, no user input.
- All templating via Django's auto-escaping template engine.
- Input validation at the serializer layer on every public endpoint.

## A04 — Insecure Design  ·  Mitigated

- Rate limits at the edge: login 10/min, password-reset 5/hr, OTP 10/hr,
  admission-apply 10/hr, alert-subscribe 6/hr, data-subject-request 3/hr.
- Fail-closed: when permissions can't be evaluated, access is denied.
- Server-side validation of every state transition (enrolment pipeline,
  fee posting, consent capture).
- Explicit opt-in for SMS alerts; opt-out token in every message.

## A05 — Security Misconfiguration  ·  Mitigated

- `DEBUG=False` in production enforced by config and verified by
  `python manage.py security_check`.
- `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS=31536000`, `HSTS preload`,
  `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`,
  `Permissions-Policy` restricts camera/microphone/geolocation/payment.
- Content-Security-Policy: `default-src 'none'; frame-ancestors 'none'` on
  API, stricter on admin.
- `SECURE_REFERRER_POLICY=strict-origin-when-cross-origin`.
- `SECURE_CROSS_ORIGIN_OPENER_POLICY=same-origin` (window-opener protection).
- CORS restricted to explicit origins from `CORS_ALLOWED_ORIGINS`;
  `CORS_ALLOW_ALL_ORIGINS=False`.
- `DATA_UPLOAD_MAX_MEMORY_SIZE` limited to 10 MiB.

## A06 — Vulnerable and Outdated Components  ·  Partial

- `requirements.txt` pins minimum versions; dev-time scanning via
  `pip-audit` in `requirements-dev.txt`.
- **Gap**: no automated CI dependency scan yet. Workaround: run
  `python -m pip_audit -r requirements.txt` monthly.
- **Gap**: no Subresource Integrity on CDN assets (minor; same-origin
  fonts and icons only).

## A07 — Identification & Authentication Failures  ·  Mitigated

- Strong password validator: ≥ 12 chars, lower + upper + digit + symbol,
  no name/email embedded, no common passwords.
- Account lockout: 5 failures → 30-minute lock, tracked in Redis-backed
  cache. Advance warning on the 4th failure.
- JWT rotation + blacklist-after-use: refreshing issues a new token and
  invalidates the old one.
- OTP for phone-based sign-in with cooldown and attempt counter.
- Password reset returns 200 regardless of account existence (no
  enumeration).
- First-login forced password change: seed accounts must change
  `ChangeMe!2026` on first use (enforced in UI via `must_change_password`
  field).
- **TOTP 2FA mandatory** for Super Administrator, Head, Administrator and
  Bursar accounts (set in `TOTP_REQUIRED_ROLES`). Members of these roles
  cannot complete sign-in without first enrolling.

## A08 — Software & Data Integrity Failures  ·  Partial

- Backend served from a signed docker image on Hostinger; backup files
  gzipped but not signed.
- **Gap**: no code-signing of frontend bundles.
- **Gap**: no SBOM published yet.
- Auto-updates are not applied: the ops team updates on a schedule.

## A09 — Security Logging & Monitoring Failures  ·  Mitigated

- Structured security event logger (`nisdas.security.events`) emits JSON
  lines to the `security` Django logger: login success/failure/locked,
  password changes, role changes, data exports, data requests, session
  revocations.
- Business audit trail (`accounts.audit`) logs sensitive actions with
  user, IP, timestamp.
- **Gap**: logs are not yet shipped to a central aggregator (recommend
  Sentry + Grafana Loki).

## A10 — Server-Side Request Forgery  ·  Mitigated

- Any outbound URL fetched from untrusted input goes through
  `nisdas.security.fetch.safe_get`, which:
  - Allows only HTTPS.
  - Refuses private, loopback, link-local, and multicast ranges.
  - Disables redirects by default.
  - Enforces a 10-second timeout.
- Webhooks and image URLs in the enquiries flow are stored but not
  automatically fetched.

## Compliance beyond OWASP

- **Ghana Data Protection Act 2012 (Act 843)** — see `/privacy`.
- **Data retention schedule** — published, enforced by `accounts.data_request_model`
  for data-subject requests.
- **Breach notification** — Section 31 procedure documented on `/privacy#breach`.

## Routine checks

```bash
# Weekly
python manage.py security_check

# Monthly
python -m pip_audit -r requirements.txt
python -m bandit -r . -x ./.venv,./node_modules,./backups,./_to_delete
```
