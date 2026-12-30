# ADR 0002: Server-side sessions in HttpOnly cookies for authentication

**Status:** Accepted  
**Date:** 2026-12-30

## Context

Review and OCR endpoints were unauthenticated and attributed every review to the constant `local-development-reviewer`. Parakh stores user-uploaded label images and corrections, so it needs real identities, per-user ownership and role separation (user, reviewer, admin). The system is a React SPA plus a FastAPI modular monolith on PostgreSQL, and the roadmap forbids new services without a measured need.

## Decision

Server-side opaque sessions in an `HttpOnly` cookie, protected against CSRF by a per-session synchronizer token (`X-CSRF-Token`) plus an `Origin` allow-list check. Passwords use argon2id. The server stores only the SHA-256 of the session token. Roles are read from the database on each request.

Full behaviour: [security model](../architecture/security.md).

## Alternatives considered

- **JWT access/refresh tokens in `localStorage`.** Simple and stateless, but any XSS exfiltrates the credential, and logout, deactivation and role changes cannot take effect until expiry unless a deny-list is added, which reintroduces server state. Rejected.
- **JWT in an HttpOnly cookie.** Fixes script access but keeps the revocation problem and adds signing-key management. Rejected: server-side sessions are simpler and strictly more revocable.
- **External identity provider (Auth0, Cognito, Clerk).** Offloads password security, email verification and MFA, but adds a recurring cost and an external dependency not approved for this project. Reasonable to revisit before public launch.
- **stdlib `hashlib.scrypt` instead of argon2.** Avoids a dependency and is acceptable, but argon2id is the current OWASP first choice and `argon2-cffi` ships wheels for our platforms. One small dependency accepted.

## Consequences

- Accounts are same-site only: the web app and API must share a registrable domain (custom domain in production). Cross-site `SameSite=None` is supported by configuration but is fragile in browsers with tracking protection.
- One extra indexed lookup per authenticated request (session by token hash, plus the user). Acceptable at MVP scale; touch writes are limited to once a minute per session.
- Rate limiting is in-process, so horizontal scaling needs a shared store.
- No email verification or password reset yet, so registration reveals whether an address is taken. Documented, not mitigated.
- Intentional breaking change: `/extraction-runs/*` and `/extractions/*` now require sign-in. Catalogue search and barcode lookup remain public.
- Existing rows keep `NULL` ownership and the historical fixed reviewer string; they are visible only to reviewers and administrators.

## Validation

`tests/test_auth.py` (authentication, sessions, CSRF/origin, ownership, cross-user leaks, reviewer gating, privilege escalation, CLI). Mutation checks confirmed the suite fails when the ownership, CSRF, origin, role, idempotency-scope and session-revocation controls are removed individually. Revisit if multi-instance deployment, SSO, or a verified-email requirement arrives.

## Owner / date

Project owner; 2026-12-30.
