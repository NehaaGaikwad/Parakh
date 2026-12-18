# ADR 0001: Use a modular monolith for the MVP

**Status:** Accepted  
**Date:** 2026-12-18

## Context

Parakh needs a web application, API, OCR adapters, catalogue providers, deterministic analysis, and a review workflow. The MVP is a final-year project with a 30-day delivery sequence and CPU-first OCR.

## Decision

Use a React/TypeScript web client and a Python/FastAPI API, organised as a modular monolith. Keep OCR and catalogue providers behind adapters. Use PostgreSQL when persistence begins.

## Alternatives considered

- Microservices: rejected for MVP operational overhead.
- Kubernetes: rejected because deployment scale does not justify it.
- Vector database: rejected because retrieval needs are structured and evidence-led.

## Consequences

The codebase remains deployable as a small number of services while retaining module boundaries that can be extracted later if measured constraints require it.

## Validation

Day 4 will expose a health endpoint; Day 5 will prove web-to-API communication. Module boundaries will be revisited only with evidence of a material constraint.
