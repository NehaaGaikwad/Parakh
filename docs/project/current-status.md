# Parakh – current status

Verified on 2026-12-30 against `main` at `11fb6a3`, which contains everything under "This session" (commit `eec9a8b`) plus the packaging fix below. Both are pushed to `origin/main`; nothing is uncommitted. Roadmap: FoodLens Engineering Roadmap v4.1 (the file predates the project rename; the product name is Parakh). Nothing below is carried over from earlier audits unless stated.

## 1. Verified repository state

Modular monolith, ~3.5k lines of source: FastAPI API (`apps/api/parakh_api`), React/Vite/TypeScript web app (`apps/web`), SQLAlchemy/Alembic persistence, pure domain contracts (`packages/domain`), OCR in an isolated worker subprocess (NutriLabel OCR + RapidOCR, pinned commit in the Dockerfile).

| Check | Command | Result |
| --- | --- | --- |
| Backend tests | `python -m pytest -q` | 204 passed (137 before Phase 2: +13 storage, +28 scans, +26 privacy) |
| Frontend types | `npm run check --workspace @parakh/web` | clean |
| Frontend tests | `npm run test --workspace @parakh/web` | 29 passed |
| Production build | `npm run build --workspace @parakh/web` | succeeds |
| Clean-clone install | `git clone` of `11fb6a3`, fresh venv, `pip install ".[dev]"`, `pytest`, then `npm ci`, check, test, build | 204 backend tests passed; frontend check clean, 29 tests passed, build succeeds (mirrors the CI steps) |
| Migrations | alembic up / down / up on a scratch PostgreSQL schema, ORM-vs-migration diff, and `0006` applied over legacy rows | succeeds; no drift; legacy rows preserved |
| Live server | uvicorn against a scratch schema, real HTTP: cookie flags, CORS preflight, CSRF/origin, 401s | behaves as documented (one earlier run of the script timed out on a request I did not diagnose) |
| Auth controls | 6 controls removed one at a time (ownership, CSRF, origin, role gate, idempotency scope, revocation) | each removal made the suite fail |
| Phase 2 on PostgreSQL 17 | scratch schema: upgrade to head, downgrade to `0006`, upgrade, ORM drift check, then register / upload / review / delete-account with real FK RESTRICT behaviour | succeeds; no drift; no trace of the deleted user in any table; other user's data and file intact |
| Phase 2 live HTTP | uvicorn + scratch schema: upload, content, signed link (valid / tampered / no cookie / after deletion), account deletion, status lookup | behaves as documented; scratch schema and files removed |
| Phase 2 controls | 6 controls removed one at a time (scan ownership, signed-link active check, signature check, independent-verification rule, reviewer anonymisation, orphan grace period) | each removal made the suite fail |
| Dev database | `alembic_version` | `20261219_0004`. `0005`, `0006` and `0007` are **not applied** to it; apply with `alembic upgrade head` when ready |

Not run: the new Account, Scans and sign-in pages in a real browser (type-checked, built and unit-tested only), the maintenance script on a real schedule, Docker image build (no Docker on this machine), Playwright / a real-browser check of the new sign-in screens (the UI is type-checked, built and unit-tested only), a hosted CI run, the OCR worker end to end, a load test of argon2 cost on the target host.

### CI
GitHub Actions history for `NehaaGaikwad/Parakh` (checked via the public API on 2026-12-30):

| Run | Commit | Result | Cause |
| --- | --- | --- | --- |
| #1 (`50577952867`) | `cf4346c` | failed | `pip install .` aborted in setuptools flat-layout discovery; `httpx` was also undeclared. Fixed in `eec9a8b` |
| #2, #3 | `8093cbe`, `eec9a8b` | failed | `ModuleNotFoundError: No module named 'parakh_api.storage'`: the package was excluded by `.gitignore` and never committed. Fixed in `11fb6a3` |
| **#4** (`52711974318`) | `11fb6a3` | **success** | install, backend tests, frontend check and tests, production build all passed on the hosted runner |

The runner executes `pip install ".[dev]"`, `npm ci`, `python -m pytest -q`, `npm run check` plus the web tests, and the production build (see `.github/workflows/ci.yml`). Green means those steps only: it does not cover Docker, the OCR worker, a real browser, or `npm audit` (see defect 11).

## 2. Catalogue statistics (recomputed from `data/seeds/openfoodfacts-india.json`)

| Measure | Value |
| --- | --- |
| Product records | 5,458 (no duplicate barcodes) |
| Barcodes passing `normalize_barcode` | 5,337 (earlier audit said 5,305; the validator has since changed) |
| With a nutrition object | 5,043 |
| With an ingredients list | 5,458, but as 16,955 text fragments, many truncated |
| With allergens / images in the seed file | 0 / 0 |
| Distinct raw category strings | 1,071; 421 products have none |
| Barcode prefix 890 (India GS1) | 4,598 |

Quality caveats, none of which are fixed: all of it is unreviewed Open Food Facts community data (snapshot via a third-party repo); nutrition values of `0` cannot be distinguished from "not supplied" in this source (e.g. `salt100g: 0`), so zeros must not be shown as measured; `novaGroup` is ignored by the nutrition normaliser; there is no sodium, added-sugar, trans-fat or serving-size data. About 5.1% of ingredient fragments have unbalanced brackets (truncation), which the new parser flags.

## 3. Feature status

| Area (roadmap §) | Status |
| --- | --- |
| Product search / barcode lookup, bundled + OFF merge, dedup, remote-failure resilience | Implemented and tested |
| Barcode validation (EAN-13/8, UPC-A/E) | Implemented and tested |
| Nutrition observation model with basis and provenance | Implemented, tested. Only per-100g basis is produced from catalogue data |
| Image validation, EXIF, limits, subprocess timeout, 2-job concurrency | Implemented and tested (bytes-level checks) |
| OCR extraction | Partial. Single image, one engine, no adapter interface, no tokens/boxes persisted, no quality gate, no section detection, no table geometry (§9) |
| Extraction review, corrections, history, idempotency, conflicts | Implemented and tested; now authenticated, owner-scoped and attributed to the real reviewer and role |
| Ingredient parsing | **New**: structural parser (this session). No alias/entity resolution, no registry |
| Allergen interpretation | **New**: declaration semantics (this session). Seed lexicon, not expert-reviewed; not wired to the API or UI |
| ADI references and scenarios | **New**: calculator and record types (this session). No stored JECFA/EFSA data, no API, no UI |
| Additive registry, INS identity | Missing |
| FSSAI source ingestion, category mapping, rule engine, effective dates | Missing (only a `fssai_mapping_state` column) |
| Scientific evidence registry | Placeholder: four hard-coded links in `apps/web/src/lib/evidence.ts` |
| Nutrition intelligence (WHO/ICMR-NIN context) | Missing |
| Report assembler, explanations | Missing |
| Comparison | Partial: two products, same-basis check; no ingredient/additive diff, no incomparable-basis messaging beyond the label |
| Authentication, roles, ownership, CSRF, rate limiting, audit log | **Phase 1 done** (see [security model](../architecture/security.md)). No email verification, password reset, MFA or breached-password check |
| Private image storage, retention, account deletion, server-side scans and saved/history | **Phase 2 done locally** (see [storage and retention](../architecture/storage-and-retention.md)): local-filesystem driver only (not durable on Render), provisional retention defaults, resumable account deletion, signed links. Not done: consent and notices, S3 driver, admin-initiated erasure, backup/restore drill, encryption at rest, scheduler. Label reports remain a per-user `localStorage` draft cache; the server run is the record |
| Gold-standard dataset, OCR benchmark, dataset inventory, repository matrix | Missing (`docs/research/repository-matrix.md` is 13 lines and has no commit hashes or licences) |
| Deployment | Render blueprint exists; unverified. No restore drill, no rollback doc, no monitoring |

## 4. Defects and risks found

1. **CI could never pass** (above). Fixed.
2. **Dockerfile installed dependencies by hand and omitted Pillow** (imported by `image_security.py`); it only worked if the OCR package pulled Pillow in transitively. Now installs from `pyproject.toml`. Image build not verified.
3. **Migration drift**: ORM declared `ix_field_records_extraction_run_id` and `ix_review_events_resulting_field_id`, absent from the migrations. Fixed in `0005`.
4. **Fixed reviewer identity** on every review. Fixed in Phase 1; old rows keep the historical string.
5. **Review/extraction endpoints were unauthenticated.** Fixed in Phase 1; OCR is now per-user rate limited.
5a. Found while fixing 5: the conflicts endpoint could expose another user's field and source, and review idempotency keys were global (a guessed key replayed or revealed another user's review). Both fixed and covered by tests.
6. **Unverifiable source metadata in the UI**: `evidence.ts` and the Insights page show publication dates and a FSSAI PDF URL (`Comp_Labelling_Display_Version_IX_04_12_2026.pdf`) that were not checked against the live sources. Treat as unverified until a human confirms each; the roadmap forbids unreviewed citations.
7. **Dead code**: roughly 300 lines of `RemovedLegacy*` components in `App.tsx`, and the whole UI is in one 416-line file.
8. `.env` is untracked and ignored (good); `.venv-ocr` and `.npm-cache` are local and ignored.
9. Ingredient fragments are stored as a list of unordered text pieces, so the original single declaration cannot be reconstructed for most products.
10. **Commit `eec9a8b` broke CI: the `parakh_api/storage/` package was never committed.** The unanchored `storage/` rule in `.gitignore` matched the source package, so every test run on a clean checkout failed with `ModuleNotFoundError: No module named 'parakh_api.storage'` (six test modules). It passed locally only because the folder existed on disk. Fixed in `11fb6a3` by anchoring the runtime-folder ignores (`/storage/`, `/uploads/`). The only other ignored files present locally are deliberate (`.env`, `.npm-cache/`, `data/enrichment/`, one research report). Lesson: always verify from a clean clone, which is now how the clean-clone row above was produced.
11. **`npm audit`: 4 vulnerabilities (1 critical, 1 high, 2 moderate), none fixable without a major upgrade** (checked 2026-12-30):

| Package | Severity | Direct? | Issue | Fix offered |
| --- | --- | --- | --- | --- |
| `vite` (<= 6.4.5) | critical | yes (dev) | dev-server advisories | `vite@8.4.6` (major) |
| `esbuild` (<= 0.24.2) | moderate | via vite (dev) | any website can send requests to the dev server and read the response | via the vite upgrade |
| `react-router-dom` / `react-router` (6.x to 7.18.x) | moderate / high | yes (runtime) | open redirects via backslash or tab characters in `Link`/`navigate`/`redirect()`, SSR-only deserialization issue, ReDoS in `matchPath` | `react-router-dom@7.18.8` (major) |

   My reading, not yet verified by a test: the vite/esbuild issues affect only the local dev server, not the production bundle. Parakh has no SSR and static routes, and navigates to server-built paths, but the open-redirect class is relevant to any navigation built from user input, so the router upgrade should be done deliberately with the app's routes re-tested. Neither upgrade has been attempted; `npm audit fix --force` was not run.

## 5. This session's changes (committed in `eec9a8b`, fix in `11fb6a3`)

### Phase 1: authentication and authorisation
- Server-side sessions in an HttpOnly cookie, per-session CSRF token, Origin allow-list, argon2id, lockout, rate limits, audit log; roles `user` / `reviewer` / `admin`; per-user ownership of extraction runs and label sources; reviewer queue; admin role endpoint; `scripts/manage_users.py`. Migration `20261230_0006`. Decision: [ADR 0002](../adr/0002-session-authentication.md).
- Web: sign-in/register page, account menu, upload gated on sign-in, credentialed API client with CSRF, per-user local report cache.
- Intentional breaking change: `/extractions/*` and `/extraction-runs/*` require sign-in; see [api.md](../architecture/api.md).
- Known limits: registration reveals taken emails; lockout can be used to lock someone else's account for 15 minutes; rate limiter is per process and keyed on the connection address (needs proxy configuration); same-site hosting required.

### Phase 2: persistent data, private storage, retention and deletion
- `ObjectStore` protocol plus local driver (strict server-generated keys, no overwrite, no traversal, HMAC signed links). Tables `scans`, `stored_objects`, `user_product_marks`, `account_deletions` and `extraction_runs.scan_id` (migration `20261230_0007`). Scan/image API with owner-only writes and audited reviewer reads; saved/history on the server with a one-time import of the old browser list; `DELETE /me` with a resumable, idempotent deletion process; `scripts/run_maintenance.py` for retention, orphan reconciliation and retries. Web: per-user local caches, image stored with each scan, `Your scans` and `Account & privacy` pages. Decision: [ADR 0003](../adr/0003-private-storage-retention-deletion.md).
- Retention values (90 d images, 1 y audit, etc.) are **provisional engineering defaults**, configurable, and flagged for legal review under the DPDP Act 2023; nothing here claims compliance.
- Known limits: stored image is a normalised JPEG (EXIF stripped), not the raw upload; the local driver is not durable on Render; backup expiry is recorded but backups/restore are not built or drilled; a reviewer-verified, product-linked run is kept (anonymised) when its owner is deleted, but no code merges user data into the shared catalogue yet; reviewers can read any user's images (audited), which is a policy choice to confirm.

### Earlier in this session

- `pyproject.toml`: `[build-system]`, `packages = []`, `dev` extra (`httpx`, `pytest`).
- `.github/workflows/ci.yml`: install `".[dev]"`, run `pytest`.
- `apps/api/Dockerfile`: install from `pyproject.toml`.
- `apps/api/migrations/versions/20261230_0005_missing_fk_indexes.py`: the two indexes.
- `apps/api/parakh_api/intelligence/{adi,ingredients,allergens}.py` and `tests/test_intelligence.py` (31 tests).
- `README.md`, `.gitignore`: install/test instructions, `*.egg-info`.

Design decisions: (a) a **group ADI is not calculable for a single substance**, because it applies to the combined group; (b) a **temporary ADI is calculable** but the result states it is temporary; (c) allergen types are assigned **per allergen term from the nearest preceding cue**, so "Contains milk, gluten free" keeps milk as `contains`; (d) a statement that looks like an allergen declaration but cannot be mapped (e.g. "Allergen: milk", "Contains lupin") goes to an unresolved list instead of being dropped.

## 6. Backlog (priority order, mapped to gates)

| # | Task | Gate | Acceptance |
| --- | --- | --- | --- |
| 1 | Confirm hosted CI is green; apply `0005` to dev DB | G1 | Actions run passes |
| 2 | ~~Auth + per-user ownership; remove fixed reviewer; rate limits; secure headers~~ **Done (Phase 1)**. Follow-ups: email verification/password reset, breached-password check, MFA for reviewers/admins | G7 | Met for Phase 1 scope |
| 3 | Persist ingredient parse trees and allergen declarations with provenance (Alembic) and expose via API | G4 | Round-trip tests; original text retained |
| 4 | Ingredient/additive registry and alias resolution with an unresolved queue (INS list from a reviewed source) | G4 | Ambiguous names stay unresolved |
| 5 | ADI reference storage (JECFA/EFSA separately) and `POST /adi/scenarios` | G6 | Ineligible inputs return a reason, never a number |
| 6 | Nutrition intelligence: sodium/salt, free vs total sugar, energy shares, basis-safe comparison | G4 | Unit/basis boundary tests |
| 7 | OCR adapter interface, persisted tokens/boxes, image-quality gate, multi-panel scans | G3 | Run metadata and token geometry stored |
| 8 | Dataset inventory and licence register; OCR benchmark on a frozen set; gold-set guidelines | G2/G3 | Dataset cards, hashes, split manifest |
| 9 | FSSAI source register, category mapping and reviewed rule workflow | G5 | Effective-date and "insufficient information" tests |
| 10 | Replace hard-coded evidence/insight metadata with a reviewed evidence table | G6 | Every claim links to a verified source |
| 11 | Split `App.tsx`, delete legacy components, add component tests and Playwright | G7 | Journey passes in CI |
| 12 | ~~Retention, deletion, private storage~~ **Done locally (Phase 2)**. Remaining: consent/notices, DPDP legal review, S3 driver on approval, scheduler, backup/restore and rollback runbooks, admin-initiated erasure | G7 | Restore drill recorded |

## 7. Active milestone

Phases 1 (authentication) and 2 (persistent scans, private storage, retention, deletion) complete and tested locally. Next: Phase 3 (persist and expose ingredient parse trees, allergen declarations, canonical entities, alias resolution and unresolved queues).

### Roadmap note

Roadmap days 15–23 (ingredient, allergen, additive, ADI logic) are started at the pure-logic level only. Persistence, API exposure and UI are not done, so none of those days' acceptance criteria are met yet.
