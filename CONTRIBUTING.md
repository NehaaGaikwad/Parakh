# Contributing to Parakh

## Working agreement

- Keep changes small, reviewable, tested, and documented.
- Do not commit secrets, raw user images, or licensed dataset dumps.
- Preserve original source values. A correction adds history; it does not erase the candidate.
- Represent uncertainty explicitly. Do not replace unknown values with plausible values or zero.
- Use `Decimal` for nutrition and ADI arithmetic once those modules are introduced.
- Keep product facts, calculations, scientific references, and legal assessments visibly distinct.

## Definition of done

A feature is done when its implementation, tests, documentation, safe error states, and privacy/security impact are addressed. It must meet the acceptance evidence for its roadmap day.

## Commit style

Use a consistent conventional style, for example `docs: freeze MVP scope` or `feat(api): add health endpoint`.
