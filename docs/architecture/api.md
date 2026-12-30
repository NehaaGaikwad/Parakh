# API

**Status:** Implemented catalogue, authentication, OCR, and persisted review boundaries

The API is a FastAPI application for catalogue discovery and unreviewed OCR extraction candidates.

## Authentication and access (since 2026-12-30)

Browser clients send the session cookie (`credentials: "include"`) and, on every `POST`/`PUT`, the header `X-CSRF-Token` returned by the sign-in or `GET /auth/me` response. Model: [security.md](security.md).

| Endpoint | Access | Purpose |
| --- | --- | --- |
| `POST /auth/register` | public, rate-limited | Create a `user` account and start a session. Body: `email`, `password` only. `201` returns `{user, csrf_token}`. |
| `POST /auth/login` | public, rate-limited | `200` returns `{user, csrf_token}`; any failure is `401 invalid_credentials`. |
| `POST /auth/logout` | session | Revokes the session and clears the cookie. `204`. |
| `GET /auth/me` | session | Current user and CSRF token (used to restore a session after a page reload). |
| `POST /auth/password` | session | Change password; revokes all other sessions. `204`. |
| `PUT /admin/users/{id}/role` | admin | Set `user`, `reviewer` or `admin`. Audited; an admin cannot change their own role. |
| `GET /reviewer/extraction-runs` | reviewer, admin | Runs with unreviewed candidates, newest first (`limit` up to 100, `offset`). |

Statuses: `401 not_authenticated`, `403 csrf_failed | origin_not_allowed | forbidden`, `404` for another user's resource, `429 rate_limited`.

### Breaking changes

- `POST /extractions/nutrition`, `POST /extractions/ingredients` and every `/extraction-runs` route now require sign-in. Catalogue search, barcode lookup and health checks stay public.
- CORS now allows credentials for the explicit origin allow-list, methods `GET, POST, PUT`, and the `X-CSRF-Token` header.
- Validation (`422`) responses no longer include the submitted `input` value.
- The API no longer assigns `local-development-reviewer`. Review responses add `reviewer_role`; history entries add `reviewer_role`.
- The default development API origin used by the web client is now `http://localhost:8000` (was `127.0.0.1`), so the session cookie is same-site with `http://localhost:5173`.

## Scans, private images, saved products and account deletion (since 2026-12-30)

All routes below require a session and, for non-GET methods, `X-CSRF-Token` and an allowed `Origin`, except `GET /media/{token}`, `GET /account/deletions/{id}` and `GET /privacy/retention`. Another user's resource returns `404`. Details: [storage and retention](storage-and-retention.md).

| Method and path | Purpose |
| --- | --- |
| `POST /scans` | create a scan (`barcode?`, `product_id?`) |
| `GET /scans?limit&offset` | the caller's own scans, newest first (image count, extraction runs) |
| `GET /scans/{id}` | scan with image metadata (never storage keys) and retention expiry; reviewers/admins may read any (audited) |
| `DELETE /scans/{id}` | delete the scan, its files, private runs and review data (owner only) |
| `POST /scans/{id}/images` | multipart `image` and `panel` (`nutrition|ingredients|allergens|front|other`); validated and normalised; same bytes uploaded again return the existing image (`deduplicated: true`); limits: 12 images per scan, per-user quota, upload rate limit |
| `GET /scans/{id}/images/{image_id}/content` | the image (`no-store`) |
| `GET /scans/{id}/images/{image_id}/access-url` | short-lived signed link (default 120 s) |
| `GET /media/{token}` | serve an image for a valid, unexpired link while the image is active |
| `DELETE /scans/{id}/images/{image_id}` | delete the file; keep a tombstone (owner only; idempotent) |
| `GET /me/products?kind=saved\|history` | the caller's list |
| `PUT /me/products/{kind}/{barcode}` | upsert a snapshot (32 KB max; history keeps the latest 200, saved is capped at 500) |
| `DELETE /me/products/{kind}/{barcode}` | remove |
| `POST /me/products/import` | one-time import of a browser's old list; never overwrites server entries |
| `DELETE /me` | body `{password}`; deactivates, revokes sessions, deletes data; `202` with a deletion status |
| `GET /account/deletions/{id}` | status by random id (`pending|in_progress|completed|failed`, `backup_purge_due_at`) |
| `GET /privacy/retention` | the configured retention periods, marked provisional |

`POST /extraction-runs` accepts an optional `scan_id`; the caller must own the scan (even reviewers). Run payloads now include `scan_id`. Existing fields are unchanged. CORS now allows `DELETE`.

## Persisted extraction and review resources

All routes below require a session. A run is visible to its owner and to reviewers/admins; anyone else gets `404`.

| Endpoint | Purpose |
| --- | --- |
| `POST /extraction-runs` | Store an immutable OCR result, source reference, and extracted candidates, owned by the caller. |
| `GET /extraction-runs/{run_id}` | Retrieve original OCR output and original extracted candidates. |
| `POST /extraction-runs/{run_id}/reviews` | Confirm or correct one candidate without mutating its predecessor. |
| `POST /extraction-runs/{run_id}/reviews/batch` | Atomically confirm/correct a complete set of fields. |
| `GET /extraction-runs/{run_id}/reviews` | Retrieve the append-only review/correction history. |
| `GET /extraction-runs/{run_id}/conflicts` | Both values and source metadata for conflicts touching the run (only conflicts wholly inside the caller's own runs, unless reviewer/admin). |

Only successful runs can carry candidates; `empty` and `failed` runs are persisted with their result metadata but no candidates. Extraction retrieval returns immutable `candidates` and separate `latest_reviewed_values`. Review clients should use the batch endpoint and persist one UUID idempotency key per field: a replay of the same complete batch by the same user on the same run returns the previously committed results, an overlapping partial retry is rejected, and a key already used by another run or user is rejected with `409` without revealing that event.

Each review records the real reviewer (`reviewer_user_id`) and the role they held at the time (`reviewer_role`: `user` for an owner's own confirmation, `reviewer` or `admin` for staff review). Consumers that need staff-verified data should filter on that role rather than on `reviewed` alone.

## Implemented Phase A boundaries

- Product nutrition now has a canonical observation representation: nutrient identifier, value, unit, measurement basis, provider, retrieval time, review state, and original provider field/value. The existing compact `nutrition` field remains for frontend compatibility; `nutrition_observations` is the canonical additive response field.
- Catalogue search merges attributed bundled India results with available live Open Food Facts results, then deduplicates by normalized barcode or a name/brand fallback. A remote outage does not discard local results.
- Barcode requests preserve leading zeroes and validate EAN-13, EAN-8, UPC-A, and UPC-E check digits where applicable. Other explicitly supported catalogue identifiers remain supported without numeric coercion.
- OCR accepts decoded JPEG, PNG, and WebP image content only. It enforces upload byte size, dimensions, pixel limits, orientation normalization, a subprocess timeout, temporary-file cleanup, and two concurrent OCR jobs.

## Run locally

```powershell
python -m uvicorn parakh_api.main:app --app-dir apps/api --reload
```

## Health endpoints

| Endpoint | Meaning |
| --- | --- |
| `GET /health` | Process liveness. Returns `200` when the API process can respond. It never implies database readiness. |
| `GET /health/ready` | Dependency readiness. Returns `503` with `database_not_configured` until `PARAKH_DATABASE_URL` is set; checks `SELECT 1` when it is configured. |

## Error contract

All expected errors use this response shape:

```json
{
  "error": {
    "code": "validation_error",
    "message": "The request contains invalid input.",
    "request_id": "...",
    "details": []
  }
}
```

`X-Request-ID` is accepted from callers or generated by the API, returned in every response, and included in structured logs. Unexpected internal details are not returned to clients.
