# Domain model

**Status:** Day 2 baseline  
**Persistence:** Not yet implemented; database mapping is Day 3.

## Design rule

Domain records retain what is known, where it came from, and how it was obtained. A record does not silently turn a provider value, OCR candidate, or correction into an unqualified fact.

```text
Product ──< ProductSource >── SourceReference
   │
   ├── CategorySet
   │     ├── source category
   │     ├── Parakh category
   │     └── FSSAI legal category + mapping state
   │
   └── FieldRecord ──> SourceReference
           ├── state and analysis kind
           ├── source image region / extraction run / confidence
           └── reviewer and replacement link, when reviewed or corrected
```

## Entities

| Entity | Purpose | Key invariant |
| --- | --- | --- |
| Product | Product identity: name, optional barcode/brand, categories | A product must have a non-blank name; provider data never becomes ground truth merely by being stored. |
| ProductSource | One source’s data about a product | Sources are additive. Conflicts remain visible rather than being overwritten. |
| SourceReference | Source type, locator, timestamps, and title | Every fact-shaped record has a non-empty source locator. |
| CategorySet | Source, normalized, and legal category values | Category vocabularies are distinct. An FSSAI legal category requires a reviewed/corrected mapping. |
| FieldRecord | A label field, extracted candidate, calculation, reference, or assessment | State, source, and review/extraction context travel with the value. |

## Field states

| State | Meaning |
| --- | --- |
| observed | Visible on a source label or reliable record |
| extracted | OCR/model candidate; requires an extraction run |
| reviewed | Human checked against evidence |
| corrected | Human change; links to the field replaced |
| not_declared | Inspected label does not declare the field |
| not_detected | Pipeline missed the field; this does not establish absence |
| unknown | Evidence is insufficient |
| not_evaluated | No assessment was run |
| not_applicable | Field or rule does not apply |

## Provenance and audit invariants

- Every field uses `SourceReference`.
- Extracted values require an extraction run and use the `extraction_candidate` analysis kind.
- Confidence is a number in the inclusive range 0–1 when supplied.
- Reviewed and corrected values name a reviewer.
- A correction must reference the field it replaced; it does not erase it.
- No value may be attached to absence/uncertainty states (`not_declared`, `not_detected`, `unknown`, `not_evaluated`, `not_applicable`).

## Deliberately deferred

Database primary keys/constraints, migrations, images, OCR run storage, nutrition rows, ingredients, allergens, additives, regulatory rules, and evidence tables are intentionally deferred to their scheduled roadmap days. This baseline defines their common semantics now.
