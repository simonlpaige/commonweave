# The Loom v0.1 — Red-Team Triage

Date: 2026-05-05
Sources: `DEEPSEEK-REDTEAM-2026-05-05.md`, `CLAUDE-REDTEAM-2026-05-05.md`
Goal: deduplicate findings, surface where the two reviewers reinforce each other, where they diverge, and produce a recommended set of adopted changes for v0.1.

---

## 1. How to read this document

Each row in §3 is a single underlying issue. "DS" indicates DeepSeek raised it; "CL" indicates Claude raised it. **Both** is the strongest signal — two independent reviewers reaching the same conclusion from different angles. **Recommended class** is the higher of the two reviewers' classifications when they overlap, or the single reviewer's class when only one raised it. **Adopt** is the call: yes, partial, defer, or no.

A finding raised by both reviewers and classified STRONG by either is a hard adoption: it does not ship without the fix.

---

## 2. Areas of strong agreement (both reviewers, both STRONG/PUSHBACK)

These are the load-bearing changes. If the team adopts only this section, v0.1 is materially safer.

1. **The data model is structurally surveillance-shaped; banned-use policy is unenforceable on its own.** DS and CL both call this out as the central issue. DS frames the fix as schema-level restrictions on `people` records and prohibited-tag blocklists. CL frames it as removing the generic `relationships` table, dropping `people` from v0.1 entirely, and making the schema *bad at link analysis on purpose*. The two fixes compose: adopt CL's structural cuts, layer DS's `record_purpose` enum and prohibited-tag blocklist on top.

2. **"Palantir-shaped" framing must be removed from public copy and internal docs.** DS treats this as PUSHBACK on framing alone. CL agrees on framing but argues the deeper PUSHBACK is structural (the model itself, not the marketing). Adopt both: remove the framing *and* restructure the schema.

3. **AI workflows in v0.1 are too many and too risky; meeting-to-actions and weekly brief in particular hallucinate consequential text.** Both reviewers say cut. DS proposes "highlight-only mode" with quote-side verification. CL proposes "zero AI text generation in v0.1; highlight-only is the single allowed workflow; no outbound LLM calls." Adopt CL's stricter version — it subsumes DS's safer-AI design as the eventual v0.2 state.

4. **Buyer pressure will distort the roadmap toward surveillance unless governance is real.** DS proposes an ethics board and an immutable feature-request policy. CL adds a written **pilot disqualification rubric** to apply *before* any pilot conversation, and identifies municipality as the highest-drift buyer that should drop from the v0.1 wedge. Adopt both.

5. **Prevent inference / link-analysis through relationships.** DS proposes inheriting privacy level from sensitive endpoints and subgraph-aware AI redaction. CL proposes eliminating the generic relationships table and replacing it with typed junction tables. Adopt CL's structural fix as primary; DS's privacy-inference test suite is the verification harness for it.

6. **Unrealistic build timeline.** Both STRONG. Same fix: cut features, defer AI, ship a manual-entry directory with audit machinery. Adopt.

---

## 3. Findings matrix

| # | Finding | Source(s) | Class | Adopt | Notes |
|---|---|---|---|---|---|
| 1 | Banned-use policy is unenforceable without schema-level defaults | DS, CL | STRONG | Yes | Adopt CL structural cuts + DS `record_purpose` and prohibited-tag blocklist. |
| 2 | Generic `relationships` table enables link analysis | DS (implied via inference), CL (explicit) | STRONG | Yes | Replace with typed junction tables only. |
| 3 | "Palantir-shaped" framing | DS, CL | PUSHBACK | Yes | Strip from all copy, internal docs, and onboarding. |
| 4 | `sensitive` collapses incompatible regimes | CL | STRONG | Yes | Adopt typed `sensitivity_class`; v0.1 rejects any value other than `none`. |
| 5 | Mandatory reporting and subpoena exposure unaddressed | CL | STRONG | Yes | App-layer encryption with steward-held key; warrant canary. |
| 6 | Audit log without designated inspector | CL | STRONG | Yes | Steward role, daily digest, anomaly alerts, append-only at DB layer. |
| 7 | `needs` + `places` + `issues` is hot-spot mapping in three rows | CL | STRONG | Yes | Drop `needs` and `issues` from v0.1; restrict `places` aggregation with k-suppression. |
| 8 | Commitments are a coercion surface | CL | STRONG | Yes | Acknowledge-before-track; no per-person overdue surfacing. |
| 9 | `people` records can be created at scale without true opt-in | DS, CL | STRONG | Yes | DS: hard technical limit on imports. CL: drop `people` as a top-level entity in v0.1; contacts as columns on `organizations`. Adopt CL for v0.1, DS for v0.2 reintroduction. |
| 10 | Inference / re-identification through relationships unmitigated | DS | STRONG | Yes | DS's privacy-invariants test suite is the harness; CL's typed junctions are the structural fix. Both. |
| 11 | Buyer-funded surveillance feature pressure | DS, CL | STRONG | Yes | Ethics board (DS) + pilot disqualification rubric (CL) + drop municipality wedge (CL). |
| 12 | Citations are not verifications; approval queue rubber-stamping | DS, CL | STRONG | Yes | Side-by-side verbatim source quote, approval friction, batch-size cap. |
| 13 | Prompt injection via user-supplied meeting notes | CL | STRONG | Yes | Highlight-only output; verbatim-span gate; isolation markers. |
| 14 | `ai_outputs` registry is a phrase, not a schema | CL | STRONG | Yes | Spec the table; v0.1 ships only `output_kind=highlight`. |
| 15 | `confidence` and `verification_status` are placeholders | CL | STRONG | Yes | Replace `confidence` with `provenance_class`; verification requires a defined verifier role. |
| 16 | No record versioning / supersession | CL | STRONG | Yes | Append-only `record_versions` shadow table. |
| 17 | Freetext `tags` is a prohibited-classification footgun | DS, CL | STRONG | Yes | Per-type controlled vocabulary + server-side blocklist (combines DS and CL fixes). |
| 18 | Universal `owner_id` collapses different ownership semantics | CL | STRONG | Yes | Per-type ownership; replace universal field with `created_by`. |
| 19 | Five+ AI workflows in v0.1 | DS, CL | STRONG | Yes | Cut to highlight-only meeting-note AI; no outbound LLM calls. |
| 20 | Cross-tenant aggregation drift via "regional deployment" | CL | MEDIUM | Yes | Publish "no cross-tenant join" rule before any regional pitch. |
| 21 | Dissent erased from meeting model | CL | MEDIUM | Yes | `meeting_dissent` field with full audit treatment. |
| 22 | Cloudflare Tunnel breaks single-tenant promise | DS, CL | MEDIUM | Yes | Self-hosted reverse proxy; data-plane diagram before pilot. |
| 23 | No testing strategy or abuse runbook | CL | MEDIUM | Yes | Privacy-invariants suite + synthetic abuse fixture as Phase 0 deliverable. |
| 24 | Stack overreach (pgvector + Ollama + external LLM) | CL | MEDIUM | Yes | Drop pgvector and external LLM from v0.1. |
| 25 | "Specialist governance" undefined | CL | MEDIUM | Yes | Define precisely or explicitly forbid in v0.1. |
| 26 | Opt-in enforcement at import | DS, CL | MEDIUM | Yes | Per-row `consent_basis` enum, refuse imports without it. |
| 27 | No data subject rights workflow | DS | MEDIUM | Yes | `data_subject_request` table + deletion workflow + immutable audit. |
| 28 | No retention / expiry defaults | DS, CL | MEDIUM | Yes | Per-type retention; daily archival job. |
| 29 | Sponsor model creates pay-to-list directory | DS, CL | MEDIUM | Yes | Platform-tier sponsorship only; no per-listing surfacing. |
| 30 | Weekly brief drifts toward sentiment scanning | DS | MEDIUM | Yes (via cut) | CL's "no AI text generation" cut subsumes this; DS's prompt-guardrail tests apply when AI brief is reintroduced. |
| 31 | Directory verification AI scrapes private data | DS | MEDIUM | Yes (via cut) | CL's "no outbound LLM, deterministic verification only" cut subsumes; DS's allowlist applies on reintroduction. |
| 32 | `meetings → commitments` chain has no attendance check | CL | MEDIUM | Yes | Require assignee in `meeting_attendance`. |
| 33 | `source_records` underspecified | CL | MEDIUM | Yes | Spec the table now; required for every AI output. |
| 34 | Uncalibrated LLM-reported confidence | CL | MEDIUM | Yes | Compute confidence from auditable signals, not LLM self-report. |
| 35 | No held-out evaluation set | CL | MEDIUM | Yes | 50-item hand-labeled meeting-note set; pre-pilot hallucination gate. |
| 36 | Ollama model unspecified | CL | MEDIUM | Yes | Pin model and version in deployment manifest. |
| 37 | Ingestion of city open data and public feeds | DS | PUSHBACK on source plan | Yes | CL's "manual CSV from approved sources only in v0.1" subsumes; DS's allowlist-not-blocklist principle is the policy for later phases. |

---

## 4. Where the reviewers diverge

The reviewers disagree in tone more than in substance. Two specific divergences worth naming:

1. **Where to put the load-bearing fix on Palantir drift.**
   - DS: framing + privacy inheritance + privacy-invariants test suite.
   - CL: structural — drop the generic relationships table, drop `people`/`needs`/`issues` from v0.1, make link analysis impossible by construction.
   - **Resolution:** these are complementary, not competing. Adopt CL's structural cuts as the primary defense. DS's invariants test suite is the verification harness that proves the cuts hold. Both ship together.

2. **How aggressive to be on cutting AI from v0.1.**
   - DS: keep highlight-only meeting-note AI with quote-side verification; cut everything else.
   - CL: same, but explicitly forbids outbound LLM calls (no DeepSeek/OpenAI) and drops pgvector entirely.
   - **Resolution:** adopt CL's harder line. Outbound LLM calls in v0.1 are unjustifiable given (a) the cost of getting prompt isolation right under pressure and (b) the data-flow story to pilots. Local-only, frozen model, single workflow. The static demo can advertise eventual outbound-LLM features as "post-v0.1."

---

## 5. Recommended adopted changes for v0.1

The list below is the set the team should treat as binding before any v0.1 code is written. It is grouped to mirror likely PRs / docs.

### A. Schema and data model
- Drop `people`, `needs`, `issues`, and the generic `relationships` table from the v0.1 schema.
- Replace `relationships` with typed junction tables: `org_provides_resource`, `project_assigned_to_org`, `meeting_produced_commitment`, `commitment_owned_by_org`, `meeting_attendance`, `org_serves_place`, `document_supports_project`, `grant_eligible_for_project`. Each carries its own privacy and audit policy.
- Replace `confidence` (scalar) with `provenance_class` (enum). Define enum values in the schema.
- Replace universal `owner_id` with `created_by` (audit-only). Per-type ownership lives in typed junction tables.
- Add `record_versions` shadow table; main records are pointers to current version; edits are append-only on the shadow.
- Add typed `sensitivity_class` (enum). v0.1 rejects any value other than `none`.
- Replace freetext `tags` with per-type controlled vocabularies. Vocabulary additions require curator approval. A server-side blocklist (`risk`, `suspect`, `wanted`, `compliant`, `non-compliant`, `troublesome`, `risk-score`, `illegal`, etc.) is enforced at insert.
- Add `record_purpose` to every contact-bearing record; allowed values: `directory_contact`, `public_official`, `project_coordinator`. Reject other values at insert.
- Specify the `source_records` schema in the build doc: `source_id`, `source_kind`, `source_url`, `retrieved_at`, `retriever_role`, `retrieval_evidence`, `expires_at`. Required for every AI output.
- Specify the `ai_outputs` schema: `id`, `workflow`, `prompt_template_id`, `prompt_template_version`, `model_id`, `model_version`, `input_hash`, `input_records[]`, `output`, `output_kind`, `confidence`, `human_reviewed_by`, `human_reviewed_at`, `decision`, `superseded_by`. v0.1 ships only `output_kind=highlight`.
- Add `meeting_dissent` capture to the meetings module.
- Per-type retention defaults; daily archival job.

### B. AI scope
- Cut from v0.1: AI weekly brief, grant matcher, AI resource matching, AI public-page draft, AI directory verification, all DeepSeek/OpenAI integration.
- The single AI workflow in v0.1 is **highlight-only** suggestion of candidate commitments in pasted meeting notes. The model returns spans of the input, not generated text. Spans that don't match the input verbatim are rejected. Humans write the commitment text and select the assignee from `meeting_attendance`.
- Local Ollama only; pin the model and version in the deployment manifest. No outbound LLM calls.
- Approval UI shows verbatim source span next to the proposed commitment. Approver must scroll past the source span to confirm. Approval batch size capped at 5 per session.
- Confidence is computed from auditable signals (`provenance_class`, `last_verified_at`, source agreement). Not LLM self-report.
- 50-item hand-labeled meeting-note evaluation set as a Phase 0 deliverable. Hallucination rate gate before any pilot.
- Drop pgvector from the v0.1 stack.

### C. Privacy, governance, and audit
- Define and document the **data steward** role separate from platform admin. Steward holds the application-layer encryption key for any future sensitive data. Steward receives daily audit digest and is the inspector for anomaly alerts.
- Audit table is append-only at the database layer (`REVOKE DELETE, UPDATE` from app role).
- Anomalous-pattern alerts: bulk export, mass relationship creation, sensitive view by an unfamiliar account, sensitive view-rate spike. Alerts block further action until acknowledged.
- Define and publish a **pilot disqualification rubric** (one page) before any pilot conversation. Drop municipality from the v0.1 wedge.
- Constitute a **Civic Data Ethics Board** (3+ members, including a domain practitioner with a hard privacy regime, an outside technologist, and a community member from a deployment site). Document veto authority. Publish at least one quarterly review.
- Publish a warrant canary on the public landing page.
- Sponsorship: platform-tier only, disclosed on the about page; no per-listing surfacing; no `sponsored` tags or badges.
- Define "specialist governance" precisely or remove it from the doctrine. v0.1 forbids the use cases it currently gates.
- Per-row `consent_basis` enum required at every contact import. Imports without it fail.
- `data_subject_request` table and workflow for access, rectification, and deletion.
- "No cross-tenant join" rule published before any regional-deployment pitch.

### D. Infrastructure
- Drop Cloudflare Tunnel from the deployment plan. Self-hosted reverse proxy (Caddy) on a single VPS per tenant. Document the data-plane in a one-page diagram.
- Encrypt sensitive fields at the application layer with the steward-held key (forward-compatible; v0.1 stores no sensitive records).
- Phase 0 deliverable: synthetic-tenant fixture, privacy-invariants test suite, and abuse runbook. v0.1 does not ship without these.
- Stack: Postgres + PostGIS + Next.js + Caddy. Drop pgvector and outbound LLMs.

### E. Copy and framing
- Remove every reference to "Palantir-shaped," "Palantir for neighborhoods," and similar metaphors from `BUILD-PLAN.md` (in a follow-up doc revision), public copy, and internal docs.
- Replace with framing oriented around shared memory, coordination, and audit (e.g., "shared operating memory for small communities").

---

## 6. Items not adopted (or partially adopted)

| Item | Source | Status | Reason |
|---|---|---|---|
| Subgraph-aware AI redaction across the relationship graph | DS | Partially adopted | The structural fix (no generic relationships, no `people`/`needs`/`issues` in v0.1) makes this less load-bearing for v0.1. Re-adopt as the AI surface grows in v0.2+. |
| Privacy-inference test suite via synthetic re-identification graphs | DS | Adopted, scoped down | v0.1 invariants suite uses the synthetic-tenant fixture with a small set of re-identification probes. Full graph-fuzz harness is a v0.2 concern. |
| Allowlist-not-blocklist for ingest sources | DS | Adopted as policy, deferred in practice | v0.1 ships with manual CSV from approved sources only, which is more restrictive than an allowlist. The allowlist principle becomes operative when feeds are reintroduced. |
| Independent governance of AI prompt guardrails (no-sentiment rules) | DS | Deferred | v0.1 has no AI text generation; the rules become operative when the brief and matcher reintroduce. |

---

## 7. Definition of v0.1 (revised)

The Loom v0.1 is done when:

- The Loom has a public Commonweave landing page.
- A West Waldo demo works with synthetic seed records.
- Directory (orgs only), map (places only), project board, meeting notes with highlight-only AI assist, manually-written acknowledged commitments, and a deterministic weekly changelog all exist.
- `record_versions`, `audit_events`, `ai_outputs`, and `source_records` schemas are specified and implemented.
- Privacy labels and audit machinery exist from day one. Audit table is append-only. Daily steward digest is implemented.
- AI outputs are highlight-only, cite verbatim source spans, and require human-written commitment text + assignee selection from attendance + assignee acknowledgment.
- Pilot disqualification rubric is published; ethics board is constituted; warrant canary is live.
- Privacy-invariants test suite is green; abuse runbook is published.
- DeepSeek and Claude red-team critiques have been triaged (this document) and adopted changes are in.

---

## 8. One-paragraph summary for the team

DeepSeek and Claude converge: the v0.1 plan ships too much AI on top of an undefined verification process and a data model that is structurally the wrong shape. The triaged answer is **cut, restructure, and add an inspector**: cut every AI workflow that produces text, restructure the schema so that link analysis is impossible by construction (no generic relationships, no `people`/`needs`/`issues` in v0.1), and assign a data steward who actually reads the audit log. Layered on top: a published pilot disqualification rubric, an ethics board with veto authority, and a stack that drops Cloudflare Tunnel, pgvector, and outbound LLM calls. With these adopted, v0.1 becomes a directory + map + project board + meeting memory with a deterministic changelog, audit trail, and a single highlight-only AI assist — defensible to a pilot, hard to drift into surveillance, and shippable in something close to the originally stated timeline.
