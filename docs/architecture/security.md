# Security model: authentication and authorisation

**Status:** Implemented and tested (Phase 1). Decision record: [ADR 0002](../adr/0002-session-authentication.md).

## Summary

Parakh uses server-side sessions. A browser holds one opaque, random token in an `HttpOnly` cookie; the server stores only its SHA-256 hash. A per-session CSRF token, returned in a JSON response body and kept in JavaScript memory, must accompany every mutating request. Roles are read from the database on every request, so a role change or deactivation takes effect immediately.

## Roles

| Role | How obtained | Can do |
| --- | --- | --- |
| `user` | Self-registration (always this role) | Create scans and extraction runs; read, review and correct **their own** runs |
| `reviewer` | Granted by an administrator or the CLI | Everything a user can, plus read and review **any** run and list the review queue |
| `admin` | Created with the CLI or granted by another administrator | Everything a reviewer can, plus change other users' roles |

Registration never accepts a role (the request body forbids unknown fields). An administrator cannot change their own role, so the last administrator cannot be demoted by accident. Bootstrap the first administrator on the server:

```powershell
python scripts/manage_users.py create --email you@example.com --role admin
python scripts/manage_users.py set-role --email other@example.com --role reviewer
```

The password is read from a hidden prompt (or `PARAKH_NEW_USER_PASSWORD` for automation), never from an argument.

## Authentication

- **Passwords:** argon2id (`argon2-cffi` library defaults, hashes upgraded transparently on login if parameters change). Length 12 to 128 characters, no composition rules, no silent truncation. Passwords equal to the email, or with fewer than five distinct characters, are refused. There is **no breached-password check yet**.
- **Session token:** 256 random bits (`secrets.token_urlsafe(32)`). Only `sha256(token)` is stored, so a database leak does not yield usable sessions.
- **Lifetime:** idle timeout 3 days and absolute timeout 14 days (configurable). Every login issues a new session and retires any session the browser already held (fixation hygiene). Logout and password change revoke server-side. Changing a password revokes all of that user's other sessions.
- **Cookie:** `HttpOnly`, `Path=/`, `SameSite=Lax` by default, `Secure` required in production (startup fails if production disables it, or if `SameSite=None` is used without `Secure`).
- **Brute force:** five consecutive failures lock the account for 15 minutes; a locked account rejects even the correct password. Registration, login and password change are limited to 10 attempts per minute per client address. OCR is limited to 20 scans per minute per user.
- **Lockout is a trade-off.** Anyone who knows an email address can deliberately lock that account for 15 minutes by failing five times (bounded by the per-address rate limit). The alternative, no lockout, leaves online password guessing limited only by the rate limiter. A CAPTCHA or progressive delay is a possible later refinement.
- **Enumeration:** wrong password, unknown email, malformed email, locked and deactivated accounts all return the same `401 invalid_credentials` message, and an unknown email still spends an argon2 verification to equalise timing. **Known gap:** registering an already-used email returns `409`, which reveals that the address exists; closing it needs email verification, which Parakh does not have.
- **Validation errors never echo submitted values**, so a malformed login cannot reflect a password back.

## CSRF and origin

State-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`) from an authenticated session require:

1. `X-CSRF-Token` equal (constant-time comparison) to the token bound to that session, obtained from `POST /auth/login`, `POST /auth/register` or `GET /auth/me`. Another user's token does not work.
2. An `Origin` header, if the browser sent one, that is in the allow-list (`PARAKH_WEB_ORIGINS` plus the local development origins).

Cross-origin reads of the token are blocked by CORS: credentialed CORS is granted only to the explicit allow-list, never `*`.

## Authorisation

Every private endpoint depends on `require_auth`; role-restricted endpoints use `require_roles`.

- **Ownership:** an extraction run and the label sources behind it carry `owner_user_id`, set by the server from the session, never from the request.
- **Other users' resources return `404`, not `403`**, so existence is not revealed. Role-restricted endpoints return `403` because their existence is public.
- **Reviewers and admins** can open any run. Each such cross-owner access is written to `audit_events` (`review.run_accessed`), as is every use of the review queue and every role change.
- **Legacy runs** created before accounts existed have no owner. They are visible to reviewers and administrators only.
- **Conflicts:** a conflict can join fields from two different users' runs. Non-privileged callers receive a conflict only if every field in it belongs to a run they own.
- **Sources:** a user may attach a run only to a source they own or to a shared reference source (catalogue, manufacturer, regulatory, scientific). Another user's label source is reported as not found.
- **Idempotency keys** are scoped to the run and reviewer. A key that exists for another run or user returns `409` and reveals nothing about that event.
- **Attribution:** reviews record `reviewer_user_id` and the `reviewer_role` held at the time. Historical rows from the old fixed identity `local-development-reviewer` are kept unchanged as audit history; nothing new is written under that name.

## Audit log

`audit_events` is append-only and never stores passwords, tokens or submitted values. It records registration, successful and failed logins (with a coarse reason), lockouts, logout, password change, role changes, reviewer access to others' runs, queue listings and CLI actions. IP addresses are **not** stored.

## Response hardening

`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` on every response; `Cache-Control: no-store` on authentication, review, reviewer, admin and extraction paths.

## Configuration

| Variable | Default | Notes |
| --- | --- | --- |
| `PARAKH_COOKIE_SECURE` | `true` in production, else `false` | Cannot be `false` in production |
| `PARAKH_COOKIE_SAMESITE` | `lax` | `none` requires Secure; see deployment caveat |
| `PARAKH_SESSION_IDLE_SECONDS` | 259200 | |
| `PARAKH_SESSION_ABSOLUTE_SECONDS` | 1209600 | |
| `PARAKH_LOCKOUT_THRESHOLD` / `_SECONDS` | 5 / 900 | |
| `PARAKH_AUTH_RATE_LIMIT` | 10 per minute per client | |
| `PARAKH_OCR_RATE_LIMIT` | 20 per minute per user | |
| `PARAKH_WEB_ORIGINS` | local origins only | Exact origins of the web app |

## Deployment caveats

- **Same site matters.** The cookie is sent only when the web app and API are the same site. In development use `http://localhost:5173` and `http://localhost:8000` (not `127.0.0.1`). In production put both on subdomains of one domain you control (for example `app.example.com` and `api.example.com`). `*.onrender.com` is on the public suffix list, so two Render services on that domain are cross-site: the cookie would need `SameSite=None`, which Safari and Firefox tracking protection can block. Use a custom domain.
- **Client address behind a proxy.** The rate limiter keys on the connection's address. Behind a reverse proxy this is the proxy's address, which would make the limit global. Configure uvicorn's `--proxy-headers` and `--forwarded-allow-ips` for the actual proxy before relying on per-client limits.
- **Single process.** Rate-limit counters live in process memory. With more than one API instance the effective limits multiply; move them to a shared store before scaling out.

## Not yet implemented

Email verification and password reset; breached-password screening; multi-factor authentication; a "sign out everywhere" endpoint (password change does this); per-user storage quotas; an administrator user list; resolving conflicts through the API. Phase 2 moves scan history and report data off browser storage and adds private image storage with its own access control.

## Private images and deletion (Phase 2)

* Label images are stored outside any served directory behind an `ObjectStore`; the API is the only reader and checks ownership on every request (others get 404; reviewers/admins read-only and audited).
* Storage keys are server-generated and validated; user filenames never touch the filesystem. Uploads are decoded, size/dimension-limited, orientation-corrected and re-encoded as JPEG, which strips EXIF/GPS.
* Signed links are HMAC-SHA256, short-lived (default 120 s), bound to one image id, issued only after the ownership check, and rejected after expiry, tampering or deletion. `PARAKH_STORAGE_SIGNING_KEY` (>= 32 characters) is mandatory in production.
* Per-user storage quota, image-per-scan limit and upload rate limit bound abuse.
* `DELETE /me` needs the password again, is CSRF-protected and rate limited, locks the account immediately and revokes sessions. See [storage and retention](storage-and-retention.md) for the full model, retention periods (provisional, pending legal review) and known gaps. Image bytes are not application-encrypted at rest.
