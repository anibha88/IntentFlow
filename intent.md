# Intent: InsureDocs

**Status:** Draft — awaiting product-owner approval
**Version:** 0.3
**Created:** 27 November 2026
**Last updated:** 28 November 2026

---

## 1. Purpose

InsureDocs is primarily a **technical portfolio and benchmarking project**. It shows enterprise-scale retrieval-augmented generation (RAG) engineering on a real, demanding domain: Indian health insurance compliance. Vincreda may turn it into a commercial product later. That possibility shapes how the system is engineered, but it does not add customer-facing scope to Milestone 1.

This document records purpose, users, outcomes and constraints. It does not select technologies; those choices belong in the specification.

## 2. The user problem

**First user:** an Insurance Compliance / Product Governance Analyst working on Indian health insurance.

**Job to be done:** *"When I review a health insurance product, or respond to a regulatory change, I need to find the regulatory requirements and product clauses that apply, as they stood on a given date. I must be able to show exactly where each conclusion came from, so that my review can stand up to internal and external scrutiny."*

Typical tasks (assumed; to be validated with a domain expert):

- Check whether a product wording's definitions, exclusions, waiting periods or sub-limits are consistent with applicable regulatory guidance.
- Find which regulatory documents affect a given topic, and whether a newer document has superseded or amended them.
- Locate equivalent clauses across several products for comparison.
- Produce an evidence trail (document, version, effective date, page or section) for each finding.

**Why this is hard today (assumed; no baseline has been measured):**

- Relevant material is spread across regulatory circulars, regulations, guidelines, product wordings, prospectuses, endorsements and other documents, in a variety of formats.
- Meaning depends on context. A coverage clause is changed by definitions, exclusions, sub-limits and endorsements, so reading one passage on its own can mislead.
- Documents are amended, superseded or withdrawn, so finding the version in force on a date is part of the task.
- Keyword search misses paraphrased or differently worded provisions. General-purpose LLM answers are not traceable and may fabricate content.

Milestone 1 should record a simple baseline, such as time and completeness for a set of representative tasks done with manual search. Improvement claims can then be measured against it.

## 3. Proposed solution (direction, not design)

The platform lets authorized users search an approved collection of documents and ask natural-language questions. It returns relevant passages and, when it answers, cites every material claim back to its source document, version and page or section. It states clearly when evidence is missing, conflicting, outdated or insufficient, and it does not fill gaps by inventing content.

## 4. Decisions, assumptions and outstanding decisions

### 4.1 Confirmed decisions (product owner, v0.3)

| # | Decision |
|---|----------|
| D1 | Purpose: technical portfolio and benchmark first; possible future commercial productization by Vincreda. |
| D2 | First user: Insurance Compliance / Product Governance Analyst. |
| D3 | Jurisdiction: India. |
| D4 | Segment: Health insurance. |
| D5 | Initial deployment: local-first using Docker, following production engineering practices. |
| D6 | Long-term deployment vision: shared multi-tenant SaaS and dedicated enterprise deployments. |
| D7 | Initial data: publicly available, English-language Indian health insurance documents. |
| D8 | 10 million logical documents is the North Star capacity objective. It is not a claim about the size of the initial public corpus. |

### 4.2 Assumptions (to be validated)

- A1. Enough public English-language Indian health insurance documents exist to build a meaningful evaluation corpus. Its size and composition are **unknown** until sources are surveyed.
- A2. Some public documents may be scanned images, contain complex tables, or be published only in non-English languages.
- A3. The usage terms of at least some public sources permit processing and storing documents for non-commercial benchmarking. Commercial use may require separate review.
- A4. Effective dates, supersession and amendment relationships can be extracted or curated for at least the regulatory part of the corpus. Some of this may need manual curation.
- A5. A qualified domain expert can be engaged to validate the evaluation dataset (see §9).
- A6. The public corpus will be far smaller than 10 million documents. Scale must therefore be tested with synthetic or augmented data (see §7).

### 4.3 Outstanding decisions

See §12.

## 5. Scope

### 5.1 North Star (long-term objectives)

- Support up to 10 million logical documents, including versions, with measured and acceptable quality, latency, throughput and cost.
- Run as a shared multi-tenant SaaS and as a dedicated single-enterprise deployment, with appropriate tenant isolation.
- Support private tenant documents, including sensitive data, under suitable security, privacy and residency controls.
- Support multiple insurance segments, multiple languages (including Hindi and other Indian languages), and potentially other jurisdictions.
- Support more user groups: claims and underwriting research, legal support, audit, and analysts.

### 5.2 Milestone 1

**Goal:** a working, measured, local, Docker-based system for the first user on a real public corpus. Scale behaviour is characterized separately on synthetic data.

In scope:

1. Acquisition of approved public English-language Indian health insurance documents, with source and usage-terms provenance recorded for each document.
2. Processing that preserves document structure: sections, clauses, page references and **tables**, such as benefit schedules and sub-limits.
3. **Version and effective-date awareness** (see §6.1).
4. **Clause-relationship awareness** for definitions, exclusions and endorsements (see §6.2).
5. Search by keyword, identifier, filter and natural-language question. Grounded answers with citations and abstention.
6. A **synthetic authorization model** enforced in retrieval (see §8).
7. A repeatable evaluation suite covering retrieval, answers, citations, abstention, version correctness, access control, latency and cost (see §9–10).
8. Synthetic scale benchmarks at stepped corpus sizes (see §7).
9. Production engineering practices: automated tests, observability, recoverable ingestion, secrets hygiene and reproducible environments.

### 5.3 Non-goals

Permanent:

- Approving or rejecting claims, making underwriting decisions, or giving personalized insurance, legal or regulatory advice. The system finds and cites evidence; the analyst draws the conclusion.
- Certifying a product as compliant. The system supports a compliance review; it does not replace one.

For Milestone 1 only:

- Private policyholder, claimant, medical or other personal data.
- Real customers, real tenants, or a multi-tenant SaaS deployment.
- Cloud or production deployment, and any claim of production capacity at 10 million documents.
- Non-English document processing. Non-English documents are detected and excluded with a logged reason.
- Insurance segments other than health, and jurisdictions other than India.
- Passage- or field-level access control (see §8).
- Automated detection of regulatory non-compliance.

## 6. Domain requirements

### 6.1 Versions and effective dates

- Each document version carries its own metadata: issue date, effective date, and withdrawal or superseded date where known; identifiers such as reference or circular numbers; and relationships (supersedes, amends, amended-by).
- By default, retrieval prefers versions currently in force. Users can ask "as of" a date.
- Answers state which version and effective date each cited passage comes from. They flag when a cited source has been superseded or amended, and when version status is unknown.
- Re-ingesting a new version never silently overwrites earlier versions.

### 6.2 Clause relationships

- A clause's meaning can depend on defined terms, exclusions, sub-limits, waiting periods and endorsements elsewhere in the same document or in related documents.
- When an answer depends on such related provisions, the system should retrieve and cite them. If it cannot, it should state that the answer may be incomplete.
- A citation that is correct but incomplete counts as a quality failure in evaluation, not as a success.

### 6.3 Conflicting sources

- When sources conflict, the system shows the conflict and does not silently pick one.
- A **source-authority hierarchy** (for example, regulation, then circular or guideline, then product document, then commentary) is needed to present conflicts consistently. Its exact form needs domain-expert input (see §12).

### 6.4 Document formats

- Digitally generated PDFs and common text formats are in scope for Milestone 1.
- Tables must keep their row and column meaning so that values such as sub-limits are cited correctly.
- Scanned or image-only documents need OCR. Whether OCR is in Milestone 1 scope depends on how common such documents are in the approved corpus (see §12). Either way, documents with low-confidence extraction are flagged and never silently indexed as if reliable.
- The design must not preclude adding multilingual support later.

### 6.5 Advice boundary behaviour

When a user asks a personalized question ("Is my claim covered?"), the system says it cannot decide coverage or give advice. It may still show relevant source passages.

## 7. Evaluation and scale strategy

Two separate tracks, so that neither is mistaken for the other:

| | Track A: Real public corpus | Track B: Synthetic scale |
|---|---|---|
| **Purpose** | Quality: retrieval, answers, citations, abstention, version correctness | Behaviour as corpus size grows: latency, throughput, ingestion rate, resource use, cost |
| **Data** | Approved public Indian health insurance documents | Synthetic or augmented documents with realistic size and structure, at stepped tiers |
| **Environment** | Local Docker | Local Docker for lower tiers. Higher tiers need a larger environment (see §12) |
| **What it proves** | Quality on real documents for the first user | Scaling trends and bottlenecks up to the tier actually tested |

Rules:

- Quality results from Track A are not extrapolated to claim quality at 10 million documents.
- Track B results show trends only up to the tier actually tested. **Local benchmarks do not prove 10-million-document production capacity.** Any statement about 10 million documents must be backed by a measurement at that tier, in an environment representative of production.
- Track B also checks that retrieval quality holds as the corpus grows. For example, insert the Track A corpus into larger synthetic corpora and measure how much quality degrades.
- Results report corpus size, hardware, configuration and date, so that they can be reproduced.

## 8. Synthetic authorization model (Milestone 1)

Public documents have nothing real to protect. A synthetic model is used to test enforcement:

- **Tenants:** at least two synthetic organizations.
- **Collections:** documents grouped into collections; each collection belongs to one tenant or is shared.
- **Roles:** for example, Analyst (read assigned collections), Collection Admin (manage collection content and membership), Platform Operator (operations, no document read by default), Auditor (read-only access to the audit log).
- **Granularity:** tenant, collection and document level for Milestone 1. Passage-level access control is a North Star consideration.
- **Enforcement:** deny by default. Authorization is enforced in the application and retrieval layers before any content reaches the language model. It also applies to search results, citations, caches, logs and evaluation outputs.
- **Testing:** a dedicated adversarial test suite, including cross-tenant queries, revoked access, and prompts that try to extract restricted content.
- **What it proves:** that enforcement logic works for the modelled roles and collections. It does not prove production-grade tenant isolation, which depends on the North Star isolation decision (see §12).

## 9. Evaluation dataset ownership and validation

- **Owner:** the product owner is accountable for the evaluation dataset; a named curator maintains it.
- **Contents:** representative compliance tasks and questions, with expected source passages and versions. It includes unanswerable questions, "as of date" questions, questions that depend on definitions, exclusions or endorsements, table-value questions, conflicting-source questions, and advice-boundary questions.
- **Domain-expert validation:** a qualified health insurance compliance professional must review a defined sample of the gold set before any results are published. Results without that review are labelled "unvalidated."
- **Hygiene:** the gold set is versioned and kept separate from development tuning data to avoid overfitting. Changes are logged.

## 10. Success criteria (provisional)

All thresholds are **provisional starting points**. They will be recalibrated after the first baseline measurement and confirmed by the product owner. Only the access-control criterion is fixed. Latency targets apply to a reference machine that is not yet defined (see §12); until it is, they are placeholders.

| Area | Measure | Provisional target |
|---|---|---|
| Access control | Unauthorized content returned in any channel across the adversarial suite | **0 (fixed)** |
| Retrieval | Recall@10 for expected source passages on the gold set | ≥ 0.85 |
| Citation faithfulness | Share of cited claims fully supported by the cited passage | ≥ 95% |
| Completeness | Share of clause-dependent questions where required definitions, exclusions or endorsements are cited | ≥ 80% |
| Abstention | Correct abstention on unanswerable questions / false abstention on answerable ones | ≥ 90% / ≤ 10% |
| Version correctness | "As of date" and current-version questions citing the correct version | ≥ 95% |
| Ingestion integrity | Documents ending without a recorded final status (indexed, rejected, failed or quarantined) | 0 |
| Latency (local, Track A) | p95 search / p95 answer | < 2 s / < 10 s |
| Cost | Ingestion cost per document and cost per query, measured and reported | Target to be set after baseline |
| Scale (Track B) | Latency, throughput and quality trend per tier, with bottlenecks identified | Reported per tier; no pass threshold until targets are agreed |
| User value | Time and completeness against the manual-search baseline on representative tasks | Target to be set after baseline |

## 11. Constraints, risks and ownership

### 11.1 Constraints

- **Licensing:** a document being publicly reachable does not mean it may be copied, processed, stored or redistributed. Every source's usage terms are reviewed and recorded before ingestion. Commercial productization may need a separate review.
- **Trust:** answers are grounded in retrieved evidence, cited, and able to abstain.
- **Security:** authorization is never delegated to the language model.
- **Technology neutrality:** no embedding model, vector or search store, or LLM provider is chosen in this document. The specification will choose, with evidence. The design should keep these components replaceable, because dedicated deployments may need self-hosted or in-region options.
- **Measurement:** no capacity, latency, throughput, quality or cost claim is made without a reproducible measurement.

### 11.2 Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Public corpus too small, too narrow, or under restrictive terms | Weak quality evaluation | Survey sources early; record counts and terms before committing |
| No access to a domain expert | Unvalidated gold set; results can't be relied on | Line up an expert early; label results "unvalidated" until reviewed |
| Version and effective-date metadata unavailable or inconsistent | Wrong-version answers | Curate metadata for core regulatory documents; flag unknown status |
| Scanned documents and complex tables | Extraction errors leading to miscited values | Measure extraction quality; quarantine low-confidence documents |
| Synthetic data not realistic | Scale results misleading | Model synthetic documents on real corpus statistics; state limits openly |
| Correctly cited but incomplete answers | Misleading compliance conclusions | Clause-relationship retrieval; completeness metric |
| Scope creep toward the North Star | Milestone 1 slips | Hold to the non-goals; change scope only through intent revisions |
| LLM hosting or residency constraints found late | Rework | Keep the model layer replaceable; resolve the open question early |
| Portfolio results read as production guarantees | Reputational risk | Report environment and tier with every result; follow the Track B rules |

### 11.3 Ownership

| Role | Responsibility | Assigned |
|---|---|---|
| Product owner | Approves intent, scope, success criteria and the evaluation dataset | _To be confirmed_ |
| Technical lead | Specification, architecture, benchmarks | _To be confirmed_ |
| Evaluation dataset curator | Builds and maintains the gold set | _To be confirmed_ |
| Domain expert (health insurance compliance) | Validates the gold set and the source-authority hierarchy | _To be identified_ |
| Source and licensing reviewer | Approves sources and records usage terms | _To be confirmed_ |

## 12. Open questions

1. **Corpus sources:** which public sources and collections are approved, and what are their actual size, format mix and usage terms? (Not yet surveyed.)
2. **OCR scope:** is OCR in Milestone 1, depending on how common scanned documents are in approved sources?
3. **Source-authority hierarchy:** what precedence applies when sources conflict? (Needs domain-expert input.)
4. **LLM hosting and data residency:** are hosted third-party LLM APIs acceptable for Milestone 1? What residency or self-hosting constraints should be designed for, ahead of dedicated enterprise deployments?
5. **Budget:** what are the monthly limits for LLM and API usage, compute and storage, in Milestone 1 and in Track B scale testing?
6. **Timeline:** what is the target date for Milestone 1, and are there intermediate checkpoints?
7. **Reference and scale environments:** what is the reference local machine (CPU, memory, storage, GPU or none) for Milestone 1 measurements? Which environment, and what budget, are available for Track B tiers beyond local Docker capacity? What is the highest tier Milestone 1 should attempt?
8. **"Logical document" definition:** does each version count separately? How are duplicates and endorsements counted? What are the assumed average size, pages and update rate for synthetic data?
9. **Domain expert:** who will validate the gold set, and how much of their time is available?
10. **Publication:** may benchmark results, the corpus manifest and the gold set be published as portfolio material, subject to source terms?
11. **Tenant isolation (North Star):** what isolation level is expected for shared SaaS compared with dedicated deployments? (Not needed for Milestone 1 but affects design choices.)

---

## Version history

| Version | Date | Changes |
|---|---|---|
| 0.1 | — | Not recorded. |
| 0.2 | 27 Nov 2026 | Initial structured draft: problem, outcome, users, constraints, success description, open questions. |
| 0.3 | 28 Nov 2026 | Applied product-owner decisions D1–D8 and the critical-review findings. Separated the user problem from the solution. Defined the first user and job to be done. Split North Star from Milestone 1. Added assumptions, non-goals, risks and ownership. Added provisional measurable success criteria. Added the two-track evaluation and scale strategy. Added version and effective-date awareness, clause relationships, conflicting-source handling, tables, OCR and multilingual requirements. Added the synthetic authorization model. Added evaluation dataset ownership and expert validation. Recorded open questions on LLM hosting, residency, budget, timeline, and reference and scale environments. Stated the limits of what the synthetic authorization model proves. Closed v0.2 questions 1, 3 (Milestone 1 language), 4 and 5. Carried questions 2, 6, 7 and 8 forward, in revised form. |

## Product-owner approval

Please confirm the decisions in §4.1, review the assumptions in §4.2 and the provisional targets in §10, assign the roles in §11.3, and resolve the open questions you consider blocking. After that, approve this intent so the specification can be written.

- [ ] Approved by: Nithin Bharadhwaj  Date: 29-11-2026
