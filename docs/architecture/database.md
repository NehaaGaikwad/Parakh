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
