# Parakh MVP scope lock

**Status:** Accepted for Day 1  
**Date:** 2026-12-18  
**Authority:** Roadmap v4.2, with v4.1 retained for detailed engineering guidance

## Product statement

Parakh reads labels on packaged foods in India and explains ingredients, declared nutrition, allergens, and additives with evidence trails. It distinguishes a label statement, extracted candidate, reviewed fact, calculation, scientific reference, and regulatory assessment.

## Coverage

The product architecture is category-agnostic. A category becomes **supported** only after its product types are defined, representative packs are tested, OCR is evaluated, and its FSSAI mapping is reviewed. All other categories remain **not evaluated** or **unresolved**. Consumer, catalogue-provider, Parakh-normalized, and FSSAI legal categories are separate fields.

The initial labelled evaluation set will contain at least 60 hand-checked images, split by product identity. Its frozen test set must not be used for tuning.

## Built in this project

- Barcode and name discovery with source and retrieval date
- Image upload, quality checks, OCR tokens/boxes, and structured nutrition/ingredient/allergen extraction
- Human review with correction history
- Additive identity matching and bounded ADI scenarios when numeric inputs are valid
- Reviewed FSSAI rule matching for reviewed categories only
- Evidence-linked report and same-basis product comparison

## Designed, not built for the MVP

- Automated scientific-paper search
- Model registry and promotion workflow
- Restore drills and incident process
- Full legal privacy review
- Production deployment and cost optimisation

## Non-goals

- A universal health score
- Medical or personalised clinical nutrition advice, and any per-person or per-product disease probability (general, source-cited health effects of excess intake **are** shown; see "Health watch" below)
- A claim that undeclared or undetected allergens are absent
- Universal category coverage, universal legal compliance, or perfect OCR
- Numeric legal-limit compliance from label presence without a known concentration

## Trust rules

1. AI reads; deterministic code calculates.
2. Missing is never silently treated as zero.
3. No facts, legal limits, concentrations, or citations are invented.
4. Every field retains source, region, extraction run, confidence, and review status.
5. Low-confidence or ambiguous data routes to review.
6. Nutrition, ingredients, additives, allergens, and legal status remain separate dimensions.
7. Use qualified language: “label states”, “calculated from declared values”, “reference value”, and “assessment under the identified rule”.

## Acceptance evidence for Day 1

- [x] Repository structure created
- [x] README and setup guidance created
- [x] Scope and non-goals frozen
- [x] Issue board created
- [x] Coding standards and environment template created
- [x] ADR log started

## Health watch (added 2027-01-01)

Product pages flag nutrients and ingredients worth limiting and name the conditions that official bodies link to regularly consuming too much of them. Rules and sources live in `apps/api/parakh_api/intelligence/health.py`. "High"/"moderate" bands are UK front-of-pack criteria, not Indian law. Missing values are reported as not checked. The wording and rules have not had expert or legal review; that is required before commercial release.

