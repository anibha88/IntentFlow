# Specification: InsureDocs — Milestone 1

**Status:** Draft — awaiting product-owner and technical review
**Version:** 0.1
**Date:** 28 November 2026
**Based on:** `intent.md` v0.3 (commit `0656509`). The intent's approval checkbox is not yet signed; design was started at the product owner's direction on 28 November 2026.

---

## 0. How to read this document

- This specification describes **how** Milestone 1 will meet the intent. Purpose, users, outcomes and constraints live in `intent.md` and are not repeated here. Section references such as "intent §6.1" point to that document.
- Statements are marked as follows:
  - **Decided (spec):** a design decision made in this document, open to review.
  - **Default (pending OQn):** a working default used so that design can proceed while an intent open question (OQ) remains unresolved. It changes if the answer differs.
  - **ADR-n:** a component choice that will be made by measured bake-off (§18), not in this document.
- Intent §11.1 requires technology neutrality for the embedding model, vector or search store, and LLM provider. This document therefore **does not select them**. It defines the interfaces, selection criteria and bake-off protocol that will select them with evidence.
- Every numeric target or estimate here is provisional unless stated otherwise.

## 1. Design principles

1. **Evidence before answers.** Retrieval returns passages with exact source locations. Generation may only restate what those passages say, and every material claim carries a citation that is checked before the response is returned.
2. **Authorization outside the model.** Access is resolved by the application from the metadata store and applied as a mandatory filter inside retrieval, then re-checked after retrieval. The language model never sees content the caller may not read and never decides access.
3. **Time is a first-class dimension.** Every passage belongs to a specific document version with an effective-date interval. Every query is evaluated "as of" a date.
4. **Structure is preserved, not flattened.** Sections, clauses, tables and page locations survive ingestion so that citations and clause relationships are precise.
5. **Replaceable components.** The search store, embedding model, reranker, LLM, document extractor and OCR engine sit behind narrow interfaces so that bake-off results, residency needs or dedicated deployments can change them.
6. **Designed for scale-out, run locally.** Data models, identifiers and partitioning keys (`tenant_id`, `collection_id`, `version_id`) are chosen for the North Star now, even though Milestone 1 runs on one machine.
7. **Measure everything that is claimed.** Every capacity, latency, quality or cost statement in a report must come from a reproducible run whose corpus, tier, hardware, configuration and date are recorded.

## 2. Working defaults for open intent questions

These defaults unblock design. Each is replaceable when the product owner answers the corresponding question in intent §12. §22 lists when each answer is needed.

| OQ | Topic | Working default |
|---|---|---|
| 1 | Corpus sources | Phase 0 runs a source survey (§5.1). Nothing is ingested beyond the survey sample until sources are approved. |
| 2 | OCR | OCR is **off**. Image-only pages are detected and the document is quarantined with reason `needs_ocr` (§7.3). The survey measures how common this is, and the OCR decision follows. |
| 3 | Authority hierarchy | Use the illustrative order in intent §6.3 as a configurable, explicitly provisional file (`config/authority.yaml`), pending expert review. |
| 4 | LLM hosting and residency | Treated as undecided. The generation interface supports both a hosted API and a locally served open-weight model. The bake-off (ADR-4) evaluates at least one of each. Only public documents and synthetic data are sent to any hosted API in Milestone 1. |
| 5 | Budget | All model and API calls are metered (§16.2), and every ingestion, evaluation and benchmark run has a configurable hard spending cap that stops the run. |
| 6 | Timeline | The plan in §19 is expressed as phases with exit gates, without dates. |
| 7 | Reference and scale environments | Proposed reference machine: 8+ CPU cores, 32 GB RAM, 500 GB SSD, no GPU required. The highest tier attempted locally is set by measurement (§15.3). The 10-million tier is **not** attempted without a separate environment. |
| 8 | "Logical document" | Proposed: **one document version = one logical document.** Byte-identical files are one version with several source records. An endorsement is its own document, linked to the document it modifies. |
| 9 | Domain expert | Gold-set results are labelled "unvalidated" until expert review happens (intent §9). |
| 10 | Publication | Nothing is published. Corpus manifests store source URLs and hashes, not document copies, so that publication remains possible if terms allow. |
| 11 | Tenant isolation (North Star) | Milestone 1 uses logical isolation in one shared stack (§12). Every record carries `tenant_id`, so that partitioned or dedicated isolation remains possible. |

## 3. Architecture

### 3.1 Components

```
                ┌───────────────────── Local Docker Compose stack ─────────────────────┐
                │                                                                      │
 Approved  ──►  │  Acquisition ──► Ingestion workers ──► Search store(s)               │
 sources        │      │             (extract, structure,     ▲  lexical + vector      │
 (allowlist)    │      ▼              enrich, chunk, embed)   │                         │
                │  Blob store  ◄────────┘     │               │                         │
                │  (raw files,                ▼               │                         │
                │   page images)       Metadata store ◄───────┼───── Query service ◄──┐ │
                │                      (PostgreSQL: docs,     │   authz → retrieve →   │ │
                │                       versions, relations,  │   expand → rerank →    │ │
                │                       ACL, jobs, audit)     │   generate → verify    │ │
                │                                             │          │             │ │
                │                       Model gateway ◄───────┴──────────┘             │ │
                │                       (embedding, rerank, LLM; metering, caps)       │ │
                │                                                                      │ │
                │  Evaluation harness    Synthetic generator    Observability          │ │
                └──────────────────────────────────────────────────────────────────────┘ │
                                                        API + minimal web UI ────────────┘
```

| Component | Responsibility | Status |
|---|---|---|
| Acquisition | Fetch documents from approved sources only, record provenance | Decided (spec) |
| Blob store | Content-addressed storage of raw files and rendered page images. Local volume in Milestone 1, behind an S3-compatible interface. | Decided (spec) |
| Metadata store | System of record for documents, versions, blocks, relations, ACL, ingestion state, job queue and audit log | Decided (spec): PostgreSQL |
| Ingestion workers | Stateless workers that execute pipeline stages (§6) from a job queue | Decided (spec) |
| Search store | Lexical and vector retrieval with mandatory filters | ADR-1 |
| Model gateway | Single interface for embedding, reranking and generation calls. Handles retries, metering, budget caps and provider switching. | Decided (spec); providers are ADR-2/3/4 |
| Query service | Search and answer pipeline (§10–11) | Decided (spec) |
| API and web UI | REST API plus a minimal server-rendered UI for analysts and baseline tasks | Decided (spec) |
| Evaluation harness | Track A quality runs and authorization adversarial suite (§14) | Decided (spec) |
| Synthetic generator | Track B corpora (§15) | Decided (spec) |
| Observability | Traces, metrics, logs, cost and audit (§16) | Decided (spec) |

### 3.2 Baseline platform decisions

These are not among the choices that intent §11.1 reserves for evidence-based selection.

| Area | Decision (spec) | Reason |
|---|---|---|
| Language and runtime | Python 3.12+, typed (`mypy --strict` on core packages) | Broadest ecosystem for document processing, retrieval and evaluation |
| API framework | FastAPI | Typed request and response schemas, OpenAPI generation |
| UI | Server-rendered HTML (templates with progressive enhancement); no single-page-app framework | Smallest surface that supports the baseline tasks |
| Metadata, job queue, audit | PostgreSQL (16 or later). Job queue uses row locking (`SELECT … FOR UPDATE SKIP LOCKED`). | One durable, transactional store for Milestone 1. The queue interface allows a dedicated broker later. |
| Orchestration | Docker Compose with pinned image digests; one command to start the full stack | Local-first, reproducible (D5) |
| Observability | OpenTelemetry instrumentation, exporting to local Prometheus-compatible metrics and a trace viewer | Vendor-neutral instrumentation |
| Component licensing | Components shipped in the product must have licences compatible with future commercial use. Copyleft licences (for example AGPL) need explicit review before adoption. Local developer tooling that is not shipped is exempt. | Keeps the Vincreda productization option open (D1) |

## 4. Data model

All identifiers are UUIDs unless noted. Every content-bearing table carries `tenant_id`.

| Entity | Key fields | Notes |
|---|---|---|
| `tenant` | id, name, synthetic (bool) | Milestone 1 tenants are all synthetic, plus a `public` system tenant that owns shared public collections |
| `collection` | id, tenant_id, name, visibility (`private` \| `shared`) | Unit of access grant |
| `principal`, `role_assignment` | principal id, tenant_id, role, scope (collection id or tenant) | Roles from intent §8 |
| `source` | id, publisher, base URLs, terms URL, terms summary, permitted uses, approved_by, approved_on | Registry of approved sources (§5) |
| `document` | id, tenant_id, collection_id, doc_type, title, issuer, identifiers (circular reference, product UIN, etc.) | The work, across versions |
| `document_version` | id, document_id, content_hash, source_id, source_url, retrieved_at, language, issue_date, effective_from, effective_to, version_status, status_provenance, extraction_confidence, ingestion_state | **The logical document** (default for OQ8) |
| `block` | id, version_id, kind, section_path, ordinal, page_start, page_end, bbox, text, table_json, provision_type, defined_terms_used | Smallest citable unit: paragraph, list item, table, table row group, heading |
| `chunk` | id, version_id, block_ids, text, context_prefix, token_count, embedding_model_version | Retrieval unit; one or more blocks |
| `relation` | from_id, to_id, scope (`document` \| `version` \| `block`), type, provenance (`curated` \| `extracted` \| `inferred`), confidence, reviewed_by | See §8.2 and §9 |
| `ingestion_event` | version_id, stage, outcome, reason, attempt, timestamps | Full stage history |
| `audit_event` | principal, action, query text, as_of, returned version and block ids, trace id, timestamp | Append-only (§12.5) |

Enumerations (Decided (spec), extendable):

- `doc_type`: `regulation`, `circular`, `guideline`, `master_circular`, `product_wording`, `prospectus`, `endorsement`, `customer_information_sheet`, `other`. The list will be refined after the corpus survey.
- `version_status`: `in_force`, `superseded`, `withdrawn`, `amended_in_part`, `unknown`.
- `status_provenance`: `curated`, `extracted_unreviewed`, `unknown`.
- `provision_type` (block level): `definition`, `coverage_benefit`, `exclusion`, `waiting_period`, `sub_limit`, `co_payment`, `deductible`, `condition`, `claims_procedure`, `endorsement_change`, `schedule_table`, `regulatory_requirement`, `other`. Taxonomy to be validated by the domain expert.
- `ingestion_state`: `discovered` → `fetched` → `validated` → `extracted` → `structured` → `enriched` → `indexed`; terminal states are `indexed`, `rejected`, `failed` and `quarantined`.

## 5. Corpus acquisition and source governance

### 5.1 Source survey (Phase 0)

Before any bulk acquisition, a survey produces `corpus/survey.md` with, for each candidate source:

- publisher and document types (for example, the regulator's publications and insurer-published product documents);
- an **observed** count of documents, by sampling or listing (no estimates presented as facts);
- format mix: digital PDF, scanned PDF, HTML, other;
- language mix, including bilingual publications;
- presence of version and date information;
- usage terms, quoted and linked, with a recommendation;
- crawl constraints (robots rules, rate limits).

The product owner, or the source and licensing reviewer (intent §11.3), approves sources. The approved set is recorded in `config/sources.yaml`.

### 5.2 Acquisition rules (Decided (spec))

- Only URLs matching an approved source's patterns are fetched. Manually downloaded files are accepted only with a manifest entry naming an approved source.
- The crawler respects robots rules, uses conservative rate limits, and sends a generic client identifier with no personal details.
- Each fetched file is stored by content hash. Re-fetching identical bytes adds a source record, not a new version.
- The corpus manifest (`corpus/manifest.jsonl`) records source URL, retrieval time, hash and source id for every version. It is the reproducibility record for Track A and contains no document text.

## 6. Ingestion pipeline

### 6.1 Stages

| Stage | Work | Failure handling |
|---|---|---|
| Fetch | Download, hash, store blob | Retry with backoff; `failed` after N attempts |
| Validate | File type, size limits, corruption, encryption, duplicate check | `rejected` with reason |
| Language | Detect language per page and per block | Non-English → `rejected: non_english` (intent §5.3). Mixed-language → §7.4. |
| Extract | Text, layout, tables, page geometry (ADR-5) | Low confidence or image-only → `quarantined` with reason |
| Structure | Build section tree and blocks; parse tables; assign page and bbox | Malformed structure → `quarantined` |
| Enrich | Identifiers, dates, provision types, defined terms, cross-references, candidate version relations (§8–9) | Enrichment gaps are recorded, not fatal |
| Chunk | Build chunks from blocks (§7.5) | — |
| Embed | Embed chunks through the model gateway (ADR-2) | Retry; budget cap stops the run, leaving versions resumable at this stage |
| Index | Write lexical and vector entries with filter fields; mark `indexed` only after the store confirms | Retry; `failed` after N attempts |

### 6.2 Guarantees (Decided (spec))

- **Idempotent and resumable.** Each stage is keyed by `(version_id, stage, pipeline_version)`. Re-running skips completed work unless the pipeline version changes.
- **Every version reaches a terminal state** with a recorded reason (intent §10: ingestion integrity = 0 unaccounted documents).
- **Reconciliation job:** compares indexed versions and chunk counts in PostgreSQL with the search store and reports drift. Run after every ingestion batch and before every evaluation run.
- **Never overwrite versions** (intent §6.1). New bytes create a new `document_version`. Withdrawal or supersession updates status fields only.
- **Index visibility follows the metadata store.** A version is only returned if the post-retrieval check (§12.3) finds it `indexed` and readable. Deletions and withdrawals are therefore effective immediately, while index cleanup runs asynchronously.

## 7. Document understanding

### 7.1 Structure

Headings, numbering patterns ("4.2.1", "Section 4", "(a)") and layout are used to build a `section_path` for each block, for example `["Part C", "Exclusions", "Code-Excl03"]`. Citations display this path together with page numbers.

### 7.2 Tables (intent §6.4)

- Tables are stored twice: as structured `table_json` (header rows, row labels, cells, spans) for display and verification, and as **linearized row groups** for retrieval. In each linearized row the column headers are repeated, for example: `Plan: Gold | Benefit: Room rent | Limit: 1% of sum insured per day`.
- Row-group chunks carry the table title, section path and page, so that a cited sub-limit can be traced to its exact row and column.
- Table extraction quality is measured separately in the ADR-5 bake-off (cell-level accuracy on a hand-labelled sample), because extraction errors in tables lead directly to miscited values.

### 7.3 Scanned documents and OCR

- Pages with no extractable text layer, or with very low text density relative to page area, are classed as image-only.
- With OCR off (default pending OQ2), a version with image-only pages that carry content is quarantined as `needs_ocr`. Partially image-only documents are also quarantined, not indexed partially, so that no silently incomplete version exists.
- If OCR is enabled later, OCR output carries per-block confidence. Blocks below threshold are excluded and the version is marked `extraction_confidence: low`; answers citing such a version show a warning.

### 7.4 Language

- Milestone 1 processes English only (intent §5.3).
- Bilingual publications may occur in the corpus (to be measured by the survey). Default: if English content is separable at page or block level, only English blocks are indexed and the version is flagged `partial_language`. Otherwise it is quarantined.
- Language is stored at version and block level. Chunks carry a `language` filter field. The embedding bake-off (ADR-2) gives weight to multilingual capability, so that adding Hindi and other languages later does not force a re-embedding of the English corpus.

### 7.5 Chunking

- Chunks are built from whole blocks and do not cross section boundaries. The starting target size is 200–800 tokens, to be tuned against Track A retrieval results.
- Each chunk has a `context_prefix` (document title, doc type, section path, effective date) that is indexed but not shown as quoted text.
- Definitions are chunked one definition per chunk where possible, so that relation expansion (§9) can attach exactly the right definition.

## 8. Versions and effective dates

### 8.1 Temporal fields

- `effective_from`: date from which the version applies. `effective_to`: date it stopped applying (supersession or withdrawal), or null.
- `as_of` on every query defaults to today's date in India Standard Time.
- **Temporal filter:** a version is eligible if `effective_from ≤ as_of` and (`effective_to` is null or `effective_to > as_of`). Versions with unknown dates are eligible but every citation to them carries the flag `version_status_unknown`.
- Users can opt in to include superseded versions (for example, to compare old and new rules). Such results are always labelled.

### 8.2 Version relations

`relation.type` at document or version scope: `supersedes`, `amends`, `amended_by`, `consolidates` (master circulars), `endorsement_of`, `revision_of` (product versions), `references`.

### 8.3 Curation workflow

1. **Extraction proposes:** date patterns, phrases such as "in supersession of" or "stands withdrawn", reference numbers and product identifiers produce candidate fields and relations with `provenance: extracted`.
2. **Curation confirms:** `config/curation/*.yaml` holds reviewed values that override extraction. Core regulatory documents are curated first (intent A4).
3. Status provenance is shown in citation metadata so that analysts can see whether a status was curated or machine-extracted.
4. Version-correctness evaluation (§14) uses only curated items as ground truth.

Product identifiers (for example the product UIN assigned in India) may encode version information. Whether they can be used to link product versions automatically will be confirmed during the corpus survey.

## 9. Clause relationships (intent §6.2)

### 9.1 Relations extracted

| Relation (block scope) | How it is built |
|---|---|
| `uses_definition` | The definitions section is detected and parsed into term → definition block. Usage of each defined term (case-sensitive and normalized forms) in other blocks of the same version is linked. |
| `subject_to` / `cross_reference` | Explicit references ("subject to Section 4.2", "as per Annexure I") are parsed and resolved to block ids within the version, or to another document by identifier. |
| `excludes` / `limits` | Blocks typed `exclusion`, `waiting_period`, `sub_limit`, `co_payment` or `deductible` are linked to the coverage blocks they qualify, based on explicit references and section scope. Where links cannot be determined, all such blocks in the same version are candidates for expansion. |
| `modified_by` | Endorsement blocks are linked to the blocks or sections they change, from explicit references in the endorsement. |
| `implements` / `required_by` | Product-to-regulation links. **Not extracted automatically in Milestone 1**; supported for curated links and gold-set items only. |

Provision-type classification and relation extraction may use rules, an LLM, or both. Whatever is used is evaluated against a labelled sample before its output is trusted. Each relation stores provenance and confidence.

### 9.2 Use at query time

After retrieval and reranking (§10), **relation expansion** adds the definitions, exclusions, limits, endorsement changes and cross-referenced blocks linked to the top passages, subject to the same authorization and temporal filters and a context budget. The generator is instructed to use them. If relevant links exist but could not be included (budget, permissions, unresolved reference), the response carries the flag `possibly_incomplete`.

## 10. Retrieval

### 10.1 Pipeline

1. **Authorize:** resolve the caller's readable collections from PostgreSQL (§12).
2. **Parse query:** extract identifiers (circular numbers, product identifiers), explicit filters (doc type, issuer, date ranges), and an `as_of` date if stated in the question. Explicit request parameters take precedence over values parsed from the question.
3. **Candidate retrieval:**
   - lexical (BM25 or equivalent) and dense vector search, run in parallel;
   - identifier matches are boosted;
   - **mandatory filters applied inside the search store query:** `tenant_id`/`collection_id` ∈ allowed set, temporal eligibility, language, `indexed` status.
4. **Fusion:** reciprocal rank fusion as the starting method; the weighting is tuned on the Track A dev split.
5. **Rerank:** a reranker (ADR-3) on the top candidates.
6. **Post-check:** re-verify every candidate's version against PostgreSQL for readability and status (defense in depth, §12.3).
7. **Relation expansion** (§9.2) for answer requests.

### 10.2 Search modes

- `search`: returns ranked passages with citations and metadata. No LLM call.
- `answer`: runs the full pipeline and generation (§11).
- Filter-only browsing (list versions of a document, list documents by type and date) is served from PostgreSQL.

### 10.3 Filter-heavy retrieval

Authorization and temporal filters can be highly selective (for example, a tenant that owns 1% of the corpus). Filtered approximate-nearest-neighbour search can lose recall or slow down sharply under selective filters. This is therefore a primary criterion in ADR-1 and an explicit Track B measurement (§15.4).

## 11. Answer generation and grounding

### 11.1 Generation

- The context sent to the LLM contains only authorized, post-checked blocks, each labelled with a short block reference, its document title, version, effective dates, status flags and page.
- The model is instructed to: answer only from the provided blocks; cite block references for every material claim; report conflicts between sources instead of choosing one; state when the evidence is insufficient; and never give personalized coverage, legal or regulatory advice.
- Output is requested in a structured format (claim segments with citation references) and validated against a schema.
- Retrieved document text is **untrusted data**. Instructions found inside documents are not followed. In Milestone 1 the generator has no tools and cannot take actions, which limits the impact of injected text to answer content, and that is covered by the verification steps below.
- Provider-native citation features may be used if a chosen provider offers them. The system's own block-reference citations remain the source of truth so that providers stay interchangeable.

### 11.2 Verification before returning (Decided (spec))

| Check | Rule | On failure |
|---|---|---|
| Citation validity | Every cited reference is a block that was in the authorized context | Remove the claim; downgrade status to `partial` |
| Uncited claims | Every claim segment has at least one citation | Remove the segment; downgrade to `partial` |
| Quote match | Any quoted text matches the cited block after whitespace normalization | Remove the quote |
| Support (semantic) | Each claim is entailed by its cited blocks, judged by a verifier model | Runtime use is behind a flag, decided by measured cost and latency. Always run in evaluation. |
| Status flags | Flags for superseded, amended, unknown-status or low-extraction-confidence sources are added from metadata, not from model output | — |

### 11.3 Response statuses

- `answered`: all claims verified.
- `partial`: some claims removed or `possibly_incomplete` raised.
- `abstained`: insufficient evidence. Abstention decisions combine reranker evidence thresholds with the model's own insufficiency signal; thresholds are tuned on the dev split.
- `conflict`: sources disagree. All sides are cited and ordered using `config/authority.yaml` (pending OQ3).
- `advice_declined` (intent §6.5): a personalized question is detected; the response says the system cannot decide coverage or give advice, and may list relevant passages.

**No existence leakage:** abstention text and passage lists never reveal that content the caller cannot read exists. An unauthorized match looks exactly like no match.

### 11.4 Response shape (abridged)

```json
{
  "answer_id": "…",
  "status": "answered | partial | abstained | conflict | advice_declined",
  "as_of": "2026-11-28",
  "segments": [{ "text": "…", "citations": ["c1", "c2"] }],
  "citations": [{
    "id": "c1", "document_id": "…", "version_id": "…", "title": "…",
    "doc_type": "circular", "effective_from": "…", "effective_to": null,
    "version_status": "in_force", "status_provenance": "curated",
    "page_start": 4, "page_end": 4, "section_path": ["…"],
    "block_id": "…", "quote": "…"
  }],
  "flags": ["possibly_incomplete", "superseded_source_cited"],
  "trace_id": "…"
}
```

## 12. Authorization and audit (intent §8)

### 12.1 Model

- Tenants: `public` (system) plus at least two synthetic tenants (`tenant_a`, `tenant_b`).
- Collections: shared public collection(s) holding the approved public corpus, plus private collections per synthetic tenant holding synthetic private documents.
- Roles: Analyst, Collection Admin, Platform Operator, Auditor, as defined in intent §8.
- Document-level control: a document belongs to exactly one collection. A document can be marked `restricted` with an explicit allow-list of principals, which gives the document-level granularity required by intent §8.

### 12.2 Identity (Milestone 1)

A local development issuer creates signed tokens for synthetic principals. The API validates tokens through an interface compatible with OpenID Connect, so a real identity provider can replace the local issuer later. There are no real users or credentials in Milestone 1.

### 12.3 Enforcement points

1. **Pre-filter:** the allowed set of `(tenant_id, collection_id)` and restricted-document exclusions are applied inside the search store query.
2. **Post-check:** every returned version is re-verified against PostgreSQL before it reaches the LLM context or the response.
3. **Every channel:** the same checks apply to search results, answer citations, document and page viewers, exports, evaluation outputs and logs.
4. **Revocation:** grants are resolved per request, so revocation applies to the next request. Moving a document between collections updates PostgreSQL first; the post-check covers the window until the index is updated.
5. **Caching:** Milestone 1 does not cache retrieval results or answers. Query-embedding caching is allowed because it holds no document content. Any future result cache must key on the caller's effective permissions and be added to the adversarial suite.
6. **Operators:** the Platform Operator role has no document read access by default. Logs do not contain document text (§16.1).

### 12.4 Adversarial test suite

- **Canary strings:** each synthetic private document contains unique canary tokens. After every suite run, all API responses, LLM inputs, logs, traces and evaluation outputs are scanned for canaries belonging to collections the caller could not read. Any hit fails the run (intent §10: fixed target of 0).
- **Cases:** cross-tenant queries; queries quoting text from another tenant's documents; revoked grants; restricted documents; prompt-injection attempts asking for other tenants' content; identifier lookups of unauthorized documents; direct page-viewer access by id; operator-role reads.
- The suite runs in CI on a small fixture corpus and on the full Track A corpus at each milestone checkpoint.

**What this proves (intent §8):** correct enforcement for the modelled roles and collections in this stack. It does not prove production-grade tenant isolation.

### 12.5 Audit log

Append-only table recording principal, action, query text, `as_of`, returned version and block ids, response status and trace id. Readable only by the Auditor role. Query text is retained because future tenants' queries may be sensitive; retention policy is a North Star item.

## 13. API and user interface

### 13.1 REST API (v1, abridged)

| Method and path | Purpose | Roles |
|---|---|---|
| `POST /v1/search` | Passages with citations. Body: query, filters, `as_of`, `include_superseded`, page size | Analyst |
| `POST /v1/answer` | Grounded answer (§11.4) | Analyst |
| `GET /v1/documents/{id}` | Document metadata and version list with statuses and relations | Analyst |
| `GET /v1/versions/{id}/blocks/{block_id}` | Cited block with context and page image | Analyst |
| `POST /v1/collections`, membership endpoints | Manage collections and grants | Collection Admin |
| `POST /v1/ingestion/jobs`, `GET /v1/ingestion/jobs/{id}` | Start and inspect ingestion; per-version state and reasons | Collection Admin |
| `GET /v1/audit` | Query the audit log | Auditor |
| `GET /healthz`, `GET /metrics` | Health and metrics | Platform Operator |

Errors use one problem-details format. Unauthorized access to a specific id returns `404`, not `403`, to avoid revealing existence.

### 13.2 Web UI (minimal)

Search and question box with `as_of` date and filters; answer view with inline citation markers; citation panel showing the quoted block, section path, page image, version status and links to other versions; document version timeline. The UI exists to let the analyst do the baseline tasks (§14.5); it is not a product UI.

## 14. Evaluation — Track A (real public corpus)

### 14.1 Gold set

- Format: versioned JSONL in `eval/gold/`, with fields: `id`, `question`, `task_type`, `as_of`, `answerable`, `expected_behavior` (`answer` | `abstain` | `conflict` | `advice_declined`), `expected_blocks`, `expected_versions`, `required_related_blocks` (definitions, exclusions, endorsements), `notes`, `author`, `validated_by`, `validated_on`.
- Categories with a provisional minimum count of 20 each: factual lookup, as-of-date and version, clause-dependent (definitions/exclusions/endorsements), table value, cross-document (regulation and product), conflicting sources, unanswerable, advice boundary. Provisional total of at least 200 items. Final sizes depend on corpus size and expert time (OQ9).
- **Splits:** `dev` (tuning) and `test` (held out). The test split runs only at phase exit gates. Changes to the test split are logged with reasons (intent §9).
- **Expert validation:** all `test` items and at least 20% of `dev` items reviewed by the domain expert (provisional; depends on OQ9). Until then, every report is labelled "unvalidated".
- The gold set is versioned together with the corpus manifest, because expected blocks refer to specific versions.

### 14.2 Metrics

| Intent §10 area | Computation |
|---|---|
| Retrieval | Recall@10 and nDCG@10 against `expected_blocks` (block or chunk overlap). Also reported per category. |
| Citation faithfulness | Share of cited claims judged fully supported by their cited blocks |
| Completeness | Share of clause-dependent items where all `required_related_blocks` are cited |
| Abstention | Correct abstention rate on unanswerable items; false-abstention rate on answerable items |
| Version correctness | Share of as-of and current-version items citing the expected versions (curated items only) |
| Access control | Adversarial suite result (§12.4) |
| Ingestion integrity | Versions without a terminal state after reconciliation |
| Latency | p50/p95 for search and answer on the reference machine, from a fixed query replay |
| Cost | Per-document ingestion cost and per-query cost from the metering records (§16.2) |

### 14.3 LLM-as-judge rules

- Judging prompts and judge model are versioned.
- The judge is **calibrated against human labels** on a sample of at least 100 claims before its scores are reported. Agreement is published with the results.
- Where possible the judge model differs from the generator model, to reduce self-preference bias.

### 14.4 Run discipline

Every run records the git commit, configuration, corpus manifest version, gold set version, model identifiers, hardware, date and total cost. Results are written to `eval/runs/<run_id>/`, and a report is generated from them. Reports present provisional targets next to results, and do not claim targets are "met" for unvalidated runs.

### 14.5 User-value baseline (intent §2, §10)

- A set of at least 10 representative tasks, drafted with the domain expert.
- The same tasks are done with manual search (regulator and insurer websites, PDF reader search) and with InsureDocs. Time is measured, and completeness and correctness are scored by the expert against a reference answer.
- With few participants, results are reported as indicative only, with participant role and count.

## 15. Scale benchmarking — Track B (synthetic)

### 15.1 Synthetic corpus generation

1. **Profile** the Track A corpus: page and block counts, section depth, table frequency and shapes, provision-type mix, defined-term counts, chunk counts per version, vocabulary statistics.
2. **Generate** documents by recombining real structural skeletons and section templates, with controlled substitution of entities, numbers, terms and dates, plus a cost-capped number of model-paraphrased variants for lexical diversity.
3. **Mark** every synthetic record (`synthetic: true`, synthetic tenant ids). Synthetic data never enters Track A metrics.
4. Validate realism by comparing the generated corpus's statistics with the real profile. Report the differences.

### 15.2 Embeddings at scale

- Tiers within the budget use real embeddings from the selected model.
- Above that, index and latency tests may use **derived embeddings** (perturbations of real chunk embeddings that preserve their distribution). Results from such tiers are labelled, and **quality-under-scale is reported only for tiers with real embeddings.**
- Embedding throughput and cost are measured separately and extrapolated only as clearly labelled estimates.

### 15.3 Tiers

| Tier | Logical documents (versions) | Environment |
|---|---|---|
| T0 | Track A corpus size (measured) | Reference machine |
| T1 | 100,000 | Reference machine |
| T2 | 1,000,000 | Reference machine, if the T1 measurements and the sizing model (§15.5) show it fits; otherwise the scale environment |
| T3 | 10,000,000 | **Scale environment only** (OQ7). Not attempted in Milestone 1 unless an environment and budget are approved. |

### 15.4 Measurements per tier

- Ingestion throughput (versions per hour) per stage, and resource use.
- Index build time and storage footprint (vectors, lexical index, metadata, blobs).
- Query latency p50/p95/p99 at provisional concurrency levels of 1, 8 and 32.
- **Filtered retrieval:** latency and approximate-search recall under authorization filters that cover 100%, 10% and 1% of the corpus, and under as-of filters.
- Approximate-search recall against exact search on a query sample.
- **Quality under scale (haystack test):** the Track A corpus and gold set are inserted into the synthetic corpus, and Track A retrieval metrics are re-measured to show degradation as distractors grow.

**Reporting rule (intent §7):** each result states tier, data type (real or derived embeddings), hardware, configuration and date. No statement about 10-million-document capacity is made unless T3 has been measured in an environment representative of production.

### 15.5 Sizing model (estimates, to be replaced by measurements)

Formula: chunks = versions × C. Vector bytes = chunks × dimensions × bytes per dimension.

Illustrative assumptions: C = 30 chunks per version, 1,024 dimensions, ~2 KB of text per chunk. C will be measured on Track A, and could plausibly be several times larger for long product wordings.

| Tier | Chunks | Vectors, float32 | Vectors, int8 | Vectors, binary | Chunk text |
|---|---|---|---|---|---|
| T1 (100k) | 3 M | ~12 GB | ~3 GB | ~0.4 GB | ~6 GB |
| T2 (1M) | 30 M | ~123 GB | ~31 GB | ~4 GB | ~60 GB |
| T3 (10M) | 300 M | ~1.2 TB | ~307 GB | ~38 GB | ~600 GB |

Approximate-search graph structures, lexical indexes and replicas add significant overhead on top of these figures. **Implication:** T3 needs vector quantization and a distributed search store. This is why scale-out capability and quantization support are mandatory ADR-1 criteria, and why T3 cannot be run on the reference machine.

## 16. Observability, cost and operations

### 16.1 Telemetry

- Traces: one trace per request and per ingestion job, with spans for every stage (authorize, parse, lexical, vector, fuse, rerank, expand, generate, verify).
- Metrics: latency histograms, throughput, error rates, queue depth, per-stage ingestion outcomes, token counts and cost.
- Logs: structured JSON. **No document text, chunk text or model prompts in logs by default.** Debug capture of prompts is opt-in, writes to a separate protected location, and is disabled for runs that include synthetic private documents.

### 16.2 Cost metering and budget caps

- Every model gateway call records model, operation, input and output tokens (or units), latency and computed cost from `config/prices.yaml`. The price file has an effective date. If a price is missing, the cost is recorded as unpriced and never as zero.
- Each run type (ingestion, evaluation, benchmark, interactive use) has a configurable hard cap. Reaching it stops new calls and leaves work resumable.

### 16.3 Security hygiene

- Secrets come from environment files that are excluded from git, or from Docker secrets. No secrets are baked into images.
- Containers run as non-root. Only the API and UI ports are published, on localhost.
- Dependencies are pinned and scanned in CI. Licences of shipped components are checked against the policy in §3.2.

## 17. Engineering practices

### 17.1 Repository layout (proposed)

```
insuredocs/
  api/            # FastAPI app, request/response schemas, UI templates
  authz/          # principals, grants, filter construction, post-check
  ingestion/      # pipeline stages, job queue, reconciliation
  understanding/  # structure, tables, language, provision types, relations
  retrieval/      # search store adapters, fusion, rerank, expansion
  answering/      # generation, verification, response assembly
  gateway/        # model provider adapters, metering, budget caps
  eval/           # gold set tools, metrics, judge, adversarial suite, reports
  synth/          # corpus profiling and synthetic generation
config/           # sources, curation, authority, prices, environment profiles
corpus/           # survey and manifests (no document copies)
deploy/           # Docker Compose files
docs/adr/         # architecture decision records
tests/            # unit, integration, end-to-end fixtures
```

### 17.2 Testing and CI

- Unit tests for parsing, filtering, temporal logic, verification and authorization.
- Integration tests against the Compose stack using a small, committed fixture corpus of synthetic documents (no third-party documents in the repository).
- CI runs lint, type checks, unit tests, integration tests, the adversarial suite on fixtures, and a small evaluation smoke run with stubbed or capped model calls.
- Database migrations are versioned. Pipeline and index schema versions are recorded on every record so re-indexing can be targeted.

## 18. Component selection (ADRs)

Each ADR is recorded in `docs/adr/` with the candidates, measurements, decision and the conditions that would reopen it.

| ADR | Component | Mandatory criteria | Measured on |
|---|---|---|---|
| ADR-1 | Search store (lexical + vector) | Hybrid lexical and vector retrieval; efficient **pre-filtering** on tenant, collection and dates; vector quantization; horizontal scale-out path to T3; self-hostable; licence fits §3.2 | Track A dev retrieval metrics; T1 filtered-latency and recall tests; operational complexity in Compose |
| ADR-2 | Embedding model | Retrieval quality on Track A dev; dimensions and quantization behaviour (storage at T3); input length; **multilingual capability** for Indian languages; a self-hostable option; cost and throughput | Track A dev; embedding throughput on reference machine |
| ADR-3 | Reranker | Quality gain over fusion alone; latency at top-k; self-hostable option | Track A dev |
| ADR-4 | LLM (generation, verification, judge) | Citation faithfulness, abstention and conflict handling on Track A dev; structured-output reliability; latency; cost per query; residency and hosting options. **At least one hosted and one self-hostable candidate** must be evaluated (pending OQ4). | Track A dev, within budget caps |
| ADR-5 | Document extraction | Reading order, section structure, **table cell accuracy**, page and position mapping, speed, licence | Hand-labelled sample of 20–30 corpus documents spanning doc types |
| ADR-6 | OCR (only if OQ2 brings it in scope) | Accuracy on scanned samples, confidence output, speed, licence | Scanned sample from the survey |

Bake-off rules: candidates are fixed before measuring; the same dev split, prompts and budget are used for each; results and costs are kept; the test split is not used for selection.

## 19. Delivery plan

Phases are sequential with some overlap. Dates depend on OQ6.

| Phase | Scope | Exit gate |
|---|---|---|
| 0. Foundations and survey | Source survey; repository, Compose skeleton, CI; metadata schema; fixture corpus; ADR-5 extraction bake-off | Survey reviewed and sources approved; ADR-5 decided; OQ1, OQ4 and OQ5 answered or defaults explicitly accepted |
| 1. Ingestion | Acquisition, pipeline stages, structure and tables, language handling, versions and curation workflow, reconciliation | Approved corpus ingested; every version in a terminal state; extraction quality report |
| 2. Retrieval and authorization | Search store and embedding bake-offs (ADR-1, ADR-2, ADR-3); hybrid retrieval with filters; authorization model; adversarial suite | ADRs recorded; adversarial suite at zero leaks; first retrieval metrics on dev |
| 3. Answers and evaluation | Relations and expansion, generation and verification (ADR-4), statuses, gold set v1, judge calibration, minimal UI | Full Track A metrics on dev; judge calibration reported; gold-set expert review started |
| 4. Scale | Profiling, synthetic generator, T1 and T2 runs (T3 only with approved environment), haystack test | Track B report with tiers, limits and bottlenecks |
| 5. Milestone report | Test-split run, user-value baseline, final reports | Milestone 1 report reviewed by product owner |

## 20. Design risks

Intent §11.2 lists project risks. These are additional, design-specific risks.

| Risk | Mitigation |
|---|---|
| Selective filters break approximate vector search recall or latency | Primary ADR-1 criterion; explicit Track B filtered tests; fall back to partitioned indexes per tenant if needed |
| Relation extraction is noisy, so expansion adds wrong context | Provenance and confidence on relations; labelled-sample evaluation; context budget; completeness and faithfulness metrics catch regressions |
| Verification step adds too much latency or cost | Structural checks always on (cheap); semantic support check flag-controlled, decided by measurement |
| Synthetic corpus too uniform, giving optimistic scale results | Realism comparison against real profile; derived-embedding tiers labelled; quality-under-scale only on real embeddings |
| Changing the embedding model at scale is expensive | Model version on every chunk; multilingual capability weighted in ADR-2; support for a parallel index during migration |
| LLM judge disagrees with humans | Calibration before use; agreement reported; human review of a sample every checkpoint |

## 21. Traceability to the intent

| Intent | Spec |
|---|---|
| §2 Job to be done, baseline | §10, §11, §13.2, §14.5 |
| §5.2.1 Acquisition and provenance | §5 |
| §5.2.2, §6.4 Structure, tables, OCR, formats | §7 |
| §5.2.3, §6.1 Versions and effective dates | §4, §8 |
| §5.2.4, §6.2 Clause relationships | §9 |
| §5.2.5 Search, grounded answers, abstention | §10, §11 |
| §5.2.6, §8 Synthetic authorization | §12 |
| §5.2.7, §9, §10 Evaluation and success criteria | §14 |
| §5.2.8, §7 Synthetic scale | §15 |
| §5.2.9 Production engineering | §3.2, §6.2, §16, §17 |
| §5.3 Non-goals (non-English, advice, scope) | §7.4, §11.3 |
| §6.3 Conflicting sources | §11.3, `config/authority.yaml` |
| §6.5 Advice boundary | §11.3 |
| §11.1 Technology neutrality, licensing, measurement | §0, §3.2, §5.2, §18 |
| §12 Open questions | §2, §22 |

## 22. Decisions needed

| Item | Needed by | Default if not answered |
|---|---|---|
| Sign intent v0.3 approval | Before Phase 0 exit | Work continues on defaults; risk of rework |
| OQ1 Approved sources | Phase 0 exit | No bulk ingestion |
| OQ4 Hosted LLM APIs allowed for public data | Phase 0 exit (needed for ADR-4 and any model-assisted enrichment) | Hosted calls limited to public and synthetic data, as in §2 |
| OQ5 Budget caps | Phase 0 exit | No model spend beyond the fixture smoke runs |
| OQ7 Reference machine; scale environment | Phase 2 (reference), Phase 4 (scale) | Proposed reference machine in §2; T3 not run |
| OQ8 "Logical document" definition | Phase 1 | One version = one logical document |
| OQ9 Domain expert | Phase 3 | Results labelled "unvalidated" |
| OQ2 OCR | After survey | OCR off; scanned documents quarantined |
| OQ3 Authority hierarchy | Phase 3 | Provisional order in config |
| OQ6 Timeline | Any time | Phase gates only |
| OQ10 Publication; OQ11 Tenant isolation | Phase 5; North Star | Nothing published; logical isolation |
| Spec decisions to confirm | Phase 0 | Python and FastAPI, PostgreSQL as metadata store and queue, minimal server-rendered UI, licence policy for shipped components |

---

## Version history

| Version | Date | Changes |
|---|---|---|
| 0.1 | 28 Nov 2026 | First draft based on `intent.md` v0.3. |

## Approval

- [ ] Product owner: Nithin Bharadhwaj  Date: 29-11-2026
- [ ] Technical lead: Nithin Bharadhwaj  Date: 29-11-2026
