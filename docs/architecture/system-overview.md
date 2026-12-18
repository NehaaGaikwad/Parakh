# System overview

Parakh is a modular monolith with a React web app and FastAPI API. The initial implementation is intentionally simple: no microservices, Kubernetes, vector database, or required GPU.

```text
Web client → API → domain services → PostgreSQL
                    ├→ private image storage
                    ├→ catalogue provider adapter
                    └→ OCR adapter
```

## Trust boundaries

- Original uploads remain immutable and private.
- OCR output is an extraction candidate, never a fact by itself.
- Deterministic domain services validate units, calculate values, and match reviewed rules.
- Every displayed result links back to its source and state.
- External catalogue data is discovery/enrichment data, not ground truth.

## Data-source roles

| Source | Role |
| --- | --- |
| Nutrient Detection Layout dataset | Layout/extraction research and benchmark |
| Ingredient Detection dataset | Ingredient research after schema/licence inspection |
| Open Food Facts | Product discovery and catalogue enrichment |

Raw provider payloads may use JSONB; domain facts must use explicit structured fields. Decimal arithmetic—not floating point—will be used for nutrition and ADI calculations.

## Day 6 catalogue discovery

The API exposes `GET /products/search?q=` and `GET /products/barcode/{barcode}` through a small Open Food Facts provider adapter. Every returned record retains the provider product ID, source locator, source kind, and retrieval time, with `review_state: not_evaluated`. Discovery results are not reviewed label facts; provider outages return a structured `catalogue_unavailable` error.
