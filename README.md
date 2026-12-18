# Parakh

Parakh helps people understand the labels on Indian packaged foods. It preserves what a label states, separates machine extraction from reviewed facts, and links calculations and assessments to their sources.

## Current milestone

**Days 1–5 — foundation** are complete: scope, domain contracts, PostgreSQL persistence, FastAPI, and the responsive React web shell. Day 6 introduces product discovery.

## Core safety rules

- OCR and models can suggest text; deterministic code performs calculations and rule matching.
- Missing, not declared, not detected, unknown, and zero are distinct states.
- Every fact keeps source and review context; uncertain results go to review.
- Parakh never emits a universal health score or infers that an allergen is absent.
- Legal and scientific outputs are scoped assessments, never unqualified safety or compliance claims.

## Planned stack

- Web: React, TypeScript, Vite, Tailwind CSS
- API: Python, FastAPI, Pydantic
- Data: PostgreSQL, SQLAlchemy, Alembic
- Tests: Pytest, Vitest, Playwright

## Repository layout

```text
apps/
  api/              FastAPI application (Day 4)
  web/              React web application (Day 5)
docs/
  adr/              Architecture decision records
  architecture/     System and trust-boundary documentation
  product/          Scope and requirements
  project/          Issue board and delivery evidence
  research/         Dataset and repository research
packages/
  domain/           Shared domain contracts
tests/              Test suites and fixtures
```

## Setup

Copy `.env.example` to `.env` for local configuration; do not commit `.env` or secrets.

Start the API with `python -m uvicorn parakh_api.main:app --app-dir apps/api --reload`, then start the website with `npm.cmd run dev --workspace @parakh/web`.

## Roadmap

Implementation follows the ordered 30-day roadmap. A milestone advances only after its acceptance evidence passes. See [the scope lock](docs/product/scope.md) and [the issue board](docs/project/issue-board.md).
