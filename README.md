# Parakh

Parakh is a web application for exploring Indian packaged-food labels. It combines India-first product discovery, barcode lookup, label-image OCR, side-by-side comparison, and source-linked label education.

It keeps catalogue data and machine-extracted text clearly separate from information verified against a package.

## Features

- Search an India-focused product catalogue by product name, brand, category, barcode, or ingredient text, with live Open Food Facts results when local matches are few.
- Browse the catalogue by aisle, with paging and sorting.
- View front, ingredient and nutrition-panel photos, pack size, allergens and identified additives where the provider supplies them.
- Look up products by barcode, with an Open Food Facts fallback when a product is not in the bundled India catalogue.
- Scan supported barcodes through the browser camera, with manual entry as a fallback.
- Upload JPEG, PNG, or WebP package images to extract nutrition and ingredient-text candidates.
- Detect a barcode from an uploaded image on supported browsers.
- Review editable ingredient candidates and detected `E`/`INS`-style codes.
- Retain the original OCR candidate separately from reviewer-confirmed or corrected label values, with review history and source-conflict records in the persistence model.
- View available catalogue nutrition and ingredient data with source, retrieval date, and an explicit unreviewed status.
- Compare two products by brand, category, and available nutrition values.
- Save products and scan history in browser-local storage.
- Read food headlines from publisher feeds (refreshed every few hours; headline and link only) and source-linked label guides with a guide of the day.
- Aisle and guide photographs are openly licensed; credits are in `apps/web/src/lib/photoCredits.json` and on the Insights page.
- Display Open Food Facts package images when supplied, with a local category-image fallback.

## Accounts and roles

Browsing products and barcode lookup need no account. Reading a label photo, saving extractions and reviewing them need one. Users see only their own scans; reviewers and administrators are granted by an administrator. Create the first administrator on your machine with `python scripts/manage_users.py create --email you@example.com --role admin`. Use `http://localhost:5173` for the web app (not `127.0.0.1`) so the session cookie is sent. Details: [security model](docs/architecture/security.md).

## Private images, retention and deletion

Signed-in users' label photos are stored privately (not in any served directory), viewable only by their owner (reviewers/admins read-only, audited), and removed automatically after a configurable retention period (default 90 days, **provisional and pending legal review**). Users can delete a photo, a scan, or their whole account (`Account & privacy` in the web app). Run `python scripts/run_maintenance.py` on a schedule to enforce retention and retry deletions. See [storage and retention](docs/architecture/storage-and-retention.md).

## Trust boundaries

- OCR output is an extraction candidate and must be checked against the physical package.
- Catalogue records are discovery data, not Parakh-verified label facts.
- Missing values, unavailable values, and zero values are not treated as the same thing.
- Parakh does not assign a universal health score or make individual medical, allergen-safety, legal, or regulatory-compliance decisions.
- Insight content links directly to its source and is educational only.

## Technology

| Area | Implementation |
| --- | --- |
| Web | React, TypeScript, Vite, React Router, CSS/Tailwind tooling |
| API | Python, FastAPI, Uvicorn, argon2id password hashing, server-side sessions |
| Data | PostgreSQL, SQLAlchemy, Alembic |
| Catalogue | Bundled, attributed Open Food Facts India snapshot with live fallback |
| OCR | NutriLabel OCR with RapidOCR in an isolated worker process |
| Deployment | Docker and Render Blueprint configuration |
| Tests | pytest backend suite, Node test runner and TypeScript checks |

## Repository layout

```text
apps/
  api/                 FastAPI API, database migrations, and Docker image
  web/                 React/Vite frontend
data/seeds/            Attributed India-focused catalogue snapshot
docs/                  Architecture, licences, deployment, and research notes
packages/domain/       Shared domain contracts
scripts/               Catalogue import and OCR worker scripts
tests/                 API tests
render.yaml            Render Blueprint
```

## Run locally

Prerequisites: Node.js 22+, Python 3.12+, and PostgreSQL only when you need database migrations or the readiness check.

```powershell
npm ci
python -m pip install ".[dev]"
Copy-Item .env.example .env
# The API reads settings from the environment, not from .env, so load it first:
Get-Content .env | Where-Object { $_ -match '^\s*[^#].*=' } | ForEach-Object { $k, $v = $_ -split '=', 2; Set-Item "env:$($k.Trim())" $v.Trim() }
python -m alembic upgrade head
python -m uvicorn parakh_api.main:app --app-dir apps/api --reload
```

In another terminal:

```powershell
npm.cmd run dev --workspace @parakh/web
```

Open `http://localhost:5173`. The API health check is at `http://127.0.0.1:8000/health`.

### Local OCR

Production Docker installs the OCR runtime automatically. For local image extraction, set `PARAKH_OCR_PYTHON` to a Python environment containing NutriLabel OCR with its `rapidocr` extra. Catalogue search and barcode lookup work without it.

## Validation

```powershell
python -m pytest -q
npm.cmd run check --workspace @parakh/web
npm.cmd run build --workspace @parakh/web
```

## Data and deployment

The bundled catalogue is derived from an India-focused Open Food Facts snapshot and is used for discovery only. Photos and label details are stored in `data/seeds/openfoodfacts-india-details.json.gz`; refresh them with `python scripts/fetch_catalogue_details.py --refresh`. Added sugars and trans fat are fetched separately with `python scripts/fetch_product_extras.py` (resumable). Nutrition rules are in [nutrition](docs/architecture/nutrition.md). See [data licences](docs/data-licenses.md) and [third-party notices](docs/third-party-notices.md).

For the Docker/Render configuration and required environment variables, see [Render deployment](docs/deployment-render.md).
