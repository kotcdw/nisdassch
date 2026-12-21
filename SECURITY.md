# Security policy

## Reporting a vulnerability

Email **security@nisdas.edu.gh**. Please do not open a public issue.

We acknowledge every report within 48 hours and give you a status update at
least every 7 days until the issue is resolved. We do not pay a bug bounty
but we gratefully credit researchers in the release notes.

## What we treat as a vulnerability

- Any way to sign in as someone else without their password
- Any way to read, change or delete records your role is not allowed to see
- Any way to execute code on the server
- Any injection (SQL, command, template)
- Any way to force a request to a server on our private network (SSRF)
- Any way to extract personal data in bulk from a role that should not have it
- Any failure of the Data Protection Act 2012 (Act 843) obligations

## Scope

- `https://nisdas.<primary-domain>/` — the production site
- The `nisdas-sms-v2` repository
- `*.staging.nisdas.<primary-domain>/` if open at the time

## Out of scope

- Denial of service through sheer volume (we rate-limit; prove bypass)
- Issues that require a signed-in staff account the researcher already has
- Issues in third-party dependencies with no demonstrable exploit path
- Clickjacking on pages with no sensitive state change
