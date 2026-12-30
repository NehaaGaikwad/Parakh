# Database foundation

**Status:** Implemented persistence foundation and review history
**Target:** PostgreSQL with SQLAlchemy and Alembic  
**Latest migration:** `20261219_0004_review_idempotency`

## Tables

| Table | Purpose |
| --- | --- |
| `products` | Product identity and the three independent category fields |
| `source_references` | Source type, locator, title, and retrieval/publication timestamps |
| `product_sources` | Additive source records with freshness and conflict status |
| `field_records` | Fact-shaped values with state, provenance, review context, and correction history |
| `extraction_runs` | Immutable OCR/model execution metadata and raw candidate output |
| `review_events` | Append-only reviewer confirmation/correction history |
| `field_conflicts` | Explicit pairs of source claims that disagree or need review |

Raw provider payloads and field-shaped values use PostgreSQL JSONB. Structured product/category/provenance fields remain ordinary columns so constraints, filtering, and auditing are explicit.

## Enforced constraints

- Product names and supplied barcodes cannot be blank.
- An FSSAI legal category requires a reviewed or corrected mapping state.
- Source locators cannot be blank and source kinds are limited to the approved vocabulary.
- Source conflicts can only be `reviewed`, `unknown`, or `not_evaluated`.
- Field states and analysis kinds are constrained to the Day 2 vocabulary.
- Extraction candidates require an extraction-run ID and the `extraction_candidate` analysis kind.
- Reviewed/corrected records require a reviewer; corrections point to the replaced record.
- A review event links the original candidate, reviewed successor, reviewer, and both values.
- Review events have a unique idempotency key so an interrupted client retry cannot create a duplicate event.
- Source-field disagreements are represented as an explicit conflict pair; neither source value is overwritten.
- Absence/uncertainty states cannot carry a value.
- Foreign keys prevent silently deleting referenced products, sources, or original corrected records.

## Migration workflow

Set `PARAKH_DATABASE_URL` to a PostgreSQL connection string, then run:

```powershell
python -m alembic upgrade head
```

To review SQL without a database connection:

```powershell
python -m alembic upgrade head --sql
```

Never edit a migration after it has been applied to a shared environment. Add a new migration for every schema change.

## Local development setup

The local PostgreSQL 17 service uses port `5432`. The API connects through the dedicated `parakh` login and `parakh` database, not the `postgres` administrator login. Store the connection string only in the Git-ignored `.env` file. With the environment value loaded, `GET /health/ready` confirms the API can reach the database.

## Seed strategy

`data/seeds/development-catalogue.json` contains only an explicitly fictional development record. It proves the import shape without presenting community, manufacturer, or label-derived data as true. The source-aware provider adapter preserves source payloads, retrieval timestamps, conflicts, and freshness.

Raw downloads, user uploads, production exports, and licensed datasets remain untracked under the paths in `.gitignore`.

## Authentication tables (migration `20261230_0006`)

| Table | Purpose |
| --- | --- |
| `users` | Email (lowercased, unique), argon2id `password_hash`, `role` (`user`/`reviewer`/`admin`, check-constrained), `is_active`, failed-login count and lock time. |
| `auth_sessions` | One row per sign-in: SHA-256 `token_hash` (unique, the raw token is never stored), per-session `csrf_token`, creation, last-seen, absolute expiry, revocation time. Cascade-deleted with the user. |
| `audit_events` | Append-only security and privileged-access log; `actor_user_id` is set to `NULL` if the user is removed. No secrets or IP addresses. |

Ownership columns added: `extraction_runs.owner_user_id`, `source_references.owner_user_id`, `field_records.reviewer_user_id`, `review_events.reviewer_user_id` and `review_events.reviewer_role`. All are nullable so existing rows migrate untouched; `NULL` owner means "created before accounts existed" and is visible to reviewers/admins only. Foreign keys use `RESTRICT`: deleting an account will be handled by the retention and deletion work in Phase 2, not by cascade.

Migration `20261230_0005` added two foreign-key indexes that the ORM already declared. Both migrations were verified on PostgreSQL 17: upgrade, downgrade and upgrade again on an empty schema, upgrade over pre-existing legacy rows (rows and the historical reviewer string preserved), and an ORM-versus-migration drift check (none).

## Storage, scans and deletion tables (migration `20261230_0007`)

Additive only: four new tables and one nullable column. Downgrade drops exactly those.

| Table | Purpose |
| --- | --- |
| `scans` | a user's label-scan session (owner RESTRICT) |
| `stored_objects` | metadata for files in private storage: unique `storage_key`, kind (`original|derived|temp`), panel, size, SHA-256, dimensions, processing history, `status` (`active|deleted`), deletion reason. Deleted rows are tombstones. `parent_object_id` links derived crops (RESTRICT) |
| `user_product_marks` | saved products and history (`UNIQUE(user, kind, barcode)`, user CASCADE) |
| `account_deletions` | deletion progress. `user_id` is intentionally **not** a foreign key and is NULLed on completion |
| `extraction_runs.scan_id` | nullable link from a run to its scan (RESTRICT) |

Foreign keys to `users` remain RESTRICT on purpose, so a bug cannot silently cascade-delete data; erasure goes through `privacy/deletion.py`, which orders deletes leaf-first (a correction references what it replaced). Verified on PostgreSQL 17: upgrade, downgrade to `0006`, upgrade, and no ORM drift.
