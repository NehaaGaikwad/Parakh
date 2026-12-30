# ADR 0003: Private image storage, retention and account deletion

Status: accepted for local implementation. Owner: Parakh engineering. Date: 2026-12-30. Not a legal determination.

## Context
Label photos are user-uploaded and private. Phase 1 gave users identities; images were processed in a temp directory and dropped, and history/reports lived in browser `localStorage`. We need durable, access-controlled image storage, configurable retention, and a reliable account-deletion process, without committing to a paid provider or a legal position.

## Decisions
1. **Storage behind an `ObjectStore` protocol** with a local-filesystem driver now; S3-compatible later after provider approval. Keys and metadata live in PostgreSQL (`stored_objects`); bytes live only in the store.
2. **Server-generated keys** matching a strict pattern; filenames are never used. Overwrites are refused.
3. **The API is the only reader.** Ownership is checked on every read; others get 404. Reviewers/admins may read (audited) but not write. Short-lived HMAC-signed links exist for contexts without the session cookie, issued only after the same check and invalidated by deletion.
4. **Store the normalised JPEG, not the raw upload.** Trade-off: loses bit-exactness but strips EXIF/GPS and removes parser attack surface. Hash/size of the raw bytes are recorded.
5. **Tombstones**: expiry or deletion removes the file and keeps a metadata row so provenance survives without pixels.
6. **Retention is configuration, not code**, enforced by an idempotent `run_maintenance` job with independent steps. Defaults are provisional and flagged for legal review.
7. **Account deletion is a resumable state machine** (request → process → retry), files first then one DB transaction, with a non-linkable completion record. Failures lock the account and are retried; none leave partial row deletion.
8. **Independent verification rule** for shared data: product-linked fields verified by another user are retained with all links to the deleted user removed; everything else of the user's is deleted. Chosen over "delete everything" (would silently destroy verified shared records) and "keep everything anonymised" (retains more personal-adjacent data than needed).
9. **Server is the record for saved products and history**; `localStorage` is a per-user cache. A browser's pre-account list is imported once and removed only after the server accepts it.

## Alternatives considered
* Store images in PostgreSQL `bytea`: simpler transactions, but bloats the database and backups and complicates a later move to object storage. Rejected.
* Public bucket with unguessable URLs: no revocation, leaks via logs and referrers. Rejected.
* Hard-delete image rows at expiry: loses provenance of what an extraction was read from. Rejected in favour of tombstones.
* Pseudonymise instead of anonymise reviewer attributions with a hash: reversible by anyone who can enumerate user ids. Rejected; a constant is used.

## Consequences
* A default Render web service has an ephemeral disk, so the local driver is not durable there. Production needs a persistent disk or the S3 driver.
* Backup expiry and restore-then-replay-deletions are documented but not built.
* Retained reviewer-verified runs behave like legacy ownerless runs (reviewer/admin visible only).

## Validation
`tests/test_storage.py`, `tests/test_scans.py`, `tests/test_privacy.py` (SQLite, with foreign keys enforced), plus a scripted run on PostgreSQL 17 (migration up/down/up, ORM drift check, full delete flow with real RESTRICT semantics) and a live-HTTP check. Six controls were mutated one at a time and each mutation failed the suite.
