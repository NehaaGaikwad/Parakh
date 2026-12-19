# Parakh

Parakh is a web application for exploring Indian packaged-food labels. It combines India-first product discovery, barcode lookup, label-image OCR, side-by-side comparison, and source-linked label education.

It keeps catalogue data and machine-extracted text clearly separate from information verified against a package.

## Features

- Search an India-focused product catalogue by product name, brand, category, or ingredient text.
- Look up products by barcode, with an Open Food Facts fallback when a product is not in the bundled India catalogue.
- Scan supported barcodes through the browser camera, with manual entry as a fallback.
- Upload JPEG, PNG, or WebP package images to extract nutrition and ingredient-text candidates.
- Detect a barcode from an uploaded image on supported browsers.
- Review editable ingredient candidates and detected `E`/`INS`-style codes.
- Retain the original OCR candidate separately from reviewer-confirmed or corrected label values, with review history and source-conflict records in the persistence model.
- View available catalogue nutrition and ingredient data with source, retrieval date, and an explicit unreviewed status.
- Compare two products by brand, category, and available nutrition values.
- Save products and scan history in browser-local storage.
- Browse source-linked label insights, filter by topic, bookmark articles locally, and see deterministic daily insight picks.
- Display Open Food Facts package images when supplied, with a local category-image fallback.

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
| API | Python, FastAPI, Uvicorn |
| Data | PostgreSQL, SQLAlchemy, Alembic |
| Catalogue | Bundled, attributed Open Food Facts India snapshot with live fallback |
| OCR | NutriLabel OCR with RapidOCR in an isolated worker process |
| Deployment | Docker and Render Blueprint configuration |
| Tests | Python `unittest` API suite and TypeScript checks |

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
python -m pip install "SQLAlchemy>=2.0,<2.1" "alembic>=1.15,<2" "psycopg[binary]>=3.2,<4" "fastapi>=0.115,<1" "uvicorn[standard]>=0.34,<1" "python-multipart>=0.0.20,<1"
Copy-Item .env.example .env
python -m uvicorn parakh_api.main:app --app-dir apps/api --reload
```

In another terminal:

```powershell
npm.cmd run dev --workspace @parakh/web
```

Open `http://127.0.0.1:5173`. The API health check is at `http://127.0.0.1:8000/health`.

### Local OCR

Production Docker installs the OCR runtime automatically. For local image extraction, set `PARAKH_OCR_PYTHON` to a Python environment containing NutriLabel OCR with its `rapidocr` extra. Catalogue search and barcode lookup work without it.

## Validation

```powershell
python -m unittest discover -s tests -p test_*.py
npm.cmd run check --workspace @parakh/web
npm.cmd run build --workspace @parakh/web
```

## Data and deployment

The bundled catalogue is derived from an India-focused Open Food Facts snapshot and is used for discovery only. See [data licences](docs/data-licenses.md) and [third-party notices](docs/third-party-notices.md).

For the Docker/Render configuration and required environment variables, see [Render deployment](docs/deployment-render.md).
