# Architecture decision records

An ADR records one decision, its context, the evidence and the conditions for reopening
it. Copy `0000-template.md`, take the next free number, and open a pull request.

## Rules

- An ADR is **Accepted** only when a decider named in it records the acceptance. Until
  then it is **Proposed**, and work that depends on it must say so.
- Component choices reserved by intent S11.1 and spec S18 (search store, embedding model,
  reranker, LLM, extractor, OCR) are made only by measured bake-off, never in code first.
- Never edit an accepted ADR's decision. Supersede it with a new ADR.

## Numbering and the spec's ADR names

Spec S18 names its component ADRs ADR-1 to ADR-6. File numbers are sequential in order
of creation, so they differ from the spec's names. Component ADRs take the next free file
number and keep the spec name in their title, for example `0003-search-store.md` titled
"ADR-0003 (spec ADR-1): Search store". Plan references to "ADR-0" mean
`0001-baseline-platform.md`.

## Index

| File | Title | Status |
|---|---|---|
| 0000-template.md | Template | — |
| 0001-baseline-platform.md | Baseline platform and S0 toolchain | Proposed |
| 0002-database-roles-and-audit-integrity.md | Database roles and audit-event integrity | Proposed |
