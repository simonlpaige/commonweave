# The Loom - v0.1 Adopted Build Plan

Date: 2026-05-05  
Parent: Commonweave  
Site deliverable: `commonweave.earth/the-loom` or `commonweave.earth/loom`  
Status: adopted plan after DeepSeek + Claude red-team

## 1. Product definition

**The Loom** is a Commonweave deliverable: shared operating memory for small communities.

It helps a neighborhood, nonprofit coalition, or civic group keep track of:

- local organizations and resources
- places and public assets
- projects
- meetings
- commitments
- source records
- what changed this week

The Loom is not a separate brand competing with Commonweave. It is the concrete local-coordination product inside Commonweave.

Public description:

> The Loom turns local civic knowledge into shared operating memory: directories, maps, project boards, meeting follow-ups, and careful changelogs for communities that want to coordinate without losing the thread.

## 2. Red-team changes adopted

DeepSeek and Claude converged on the same warning: the first build plan had too much AI and a surveillance-shaped data model.

Adopted changes:

- Remove all Palantir framing from public and internal copy.
- v0.1 is not link analysis.
- v0.1 has no generic `relationships` table.
- v0.1 has no top-level `people`, `needs`, or `issues` objects.
- v0.1 has no AI weekly brief, grant matcher, AI resource matcher, AI public-page generator, or AI directory verification.
- v0.1 allows only one AI workflow: local-only highlight suggestions from meeting notes, returning verbatim spans, not generated claims.
- No outbound LLM calls in v0.1.
- No pgvector in v0.1.
- Municipality pilots are not the v0.1 wedge.
- A pilot disqualification rubric, data steward role, audit log, and ethics board are launch requirements, not decorations.

Tiny goblin summary: make the product useful, but bad at being a surveillance machine on purpose.

## 3. Banned use doctrine

The Loom must never support:

- predictive policing
- protest monitoring
- immigration enforcement
- suspicious-person mapping
- individual risk scoring
- resident dossiers
- scraping private groups without consent
- automated adverse decisions about people
- hidden scoring of residents, volunteers, clients, or organizations
- health, housing, legal, minors, domestic violence, or immigration case management in v0.1

This is enforced in copy, schema, import rules, controlled vocabularies, pilot screening, and tests.

## 4. v0.1 wedge

Launch as:

> The Loom: living directory, project memory, and weekly changelog for small communities.

First pilot target:

- West Waldo / WaldoNet-style civic group
- nonprofit coalition with public resource coordination needs
- community association with meetings/projects/commitments

Not first:

- police departments
- city-wide municipal deployments
- homelessness enforcement workflows
- sensitive case-management organizations
- any buyer asking for people tracking

## 5. v0.1 feature scope

Ship only:

1. Organization/resource directory
2. Places map
3. Project board
4. Meeting notes archive
5. Highlight-only meeting-note assist
6. Human-written commitments with acknowledgment
7. Deterministic weekly changelog
8. Source records and provenance
9. Append-only audit events
10. Public Commonweave landing page and demo

Do not ship in v0.1:

- AI weekly brief
- grant matcher
- AI resource matcher
- AI public page generator
- AI directory verification
- generic relationship graph
- people database
- needs database
- issues tracker
- sentiment analysis
- city-wide open-data ingestion
- cross-tenant analytics

## 6. v0.1 data model

Tables:

- `organizations`
- `places`
- `resources`
- `projects`
- `meetings`
- `meeting_attendance`
- `meeting_dissent`
- `commitments`
- `documents`
- `source_records`
- `record_versions`
- `audit_events`
- `ai_outputs`
- `data_subject_requests`

Typed junction tables only:

- `org_provides_resource`
- `org_serves_place`
- `project_assigned_to_org`
- `meeting_produced_commitment`
- `commitment_owned_by_org`
- `document_supports_project`

No generic `relationships` table.

Universal fields:

- `id`
- `created_at`
- `updated_at`
- `created_by`
- `current_version_id`
- `privacy_level`
- `provenance_class`
- `verification_status`
- `last_verified_at`
- `source_id`
- `retention_expires_at`

Privacy levels:

- `public`
- `community_shared`
- `private`

v0.1 rejects sensitive/restricted records instead of pretending to handle them safely.

Provenance class examples:

- `official_public_record`
- `public_website`
- `meeting_note`
- `manual_entry`
- `partner_submitted`
- `synthetic_demo`

## 7. Contacts without a people database

v0.1 stores contact-bearing fields only on organization or project records, not as independent person records.

Each contact-bearing record requires:

- `record_purpose`: `directory_contact`, `public_official`, or `project_coordinator`
- `consent_basis`: `public_self_representation`, `public_duty`, or `opt_in`
- `contact_visibility`: `public`, `community_shared`, or `private`

Bulk imports fail if these fields are missing.

## 8. Controlled vocabulary

No freetext tags in v0.1.

Each object type gets an approved vocabulary. Vocabulary additions require curator approval.

Server-side blocklist rejects surveillance-coded terms, including:

- suspect
- suspicious
- wanted
- risk
- risk-score
- illegal
- non-compliant
- troublesome
- offender
- transient
- encampment-watch
- watchlist

## 9. AI scope

Only one AI workflow exists in v0.1:

**Meeting note highlight assist**

Input:

- pasted meeting notes or uploaded text

Output:

- candidate commitment spans copied verbatim from the input

Rules:

- model returns spans only, not rewritten text
- span must match source input exactly or it is rejected
- human writes the actual commitment
- assignee must be selected from `meeting_attendance`
- assignee must acknowledge before the commitment is tracked
- no per-person overdue shaming
- no outbound LLM calls
- local Ollama only, model/version pinned

Everything else is deterministic query/reporting.

## 10. Weekly changelog

v0.1 has a deterministic weekly changelog, not an AI brief.

It lists:

- new organizations
- updated resources
- new/closed projects
- meeting notes added
- commitments created/acknowledged/completed
- upcoming deadlines
- records needing verification

No sentiment analysis. No “community concern” summaries. No vibes in a cardigan.

## 11. Governance requirements

Before any pilot:

1. Publish banned-use doctrine.
2. Publish pilot disqualification rubric.
3. Assign data steward separate from platform admin.
4. Create append-only audit log.
5. Create daily steward audit digest.
6. Create data-subject request workflow.
7. Publish warrant canary.
8. Form Civic Data Ethics Board with veto authority.

Ethics board minimum:

- one privacy/security person
- one community representative
- one domain practitioner familiar with harm from bad data

## 12. Pilot disqualification rubric

Reject or pause any pilot that asks for:

- police/law-enforcement integration
- tracking individuals
- mapping “problem people”
- sensitive case management
- private social media ingestion
- city-wide resident analytics
- location pattern analysis
- scoring people or neighborhoods
- bypassing opt-in contact rules
- private data without a named steward

## 13. Infrastructure

v0.1 stack:

- Postgres
- PostGIS
- Next.js or Astro + dashboard islands
- MapLibre
- Caddy reverse proxy
- Docker Compose single-tenant deployment
- local Ollama only for highlight assist

Do not use in v0.1:

- pgvector
- Neo4j
- outbound DeepSeek/OpenAI calls
- Cloudflare Tunnel for data plane
- cross-tenant analytics

Security:

- append-only audit table at database permission level
- nightly encrypted backup
- restore test before pilot
- dependency scan weekly
- privacy-invariants test suite
- synthetic abuse fixture
- abuse runbook

## 14. Build phases

### Phase 0 - Doctrine and static demo

Duration: 3-5 days

Deliverables:

- The Loom landing section/page for Commonweave
- banned-use doctrine
- pilot disqualification rubric
- static West Waldo synthetic demo
- seed JSON dataset
- privacy-invariants tests
- abuse runbook
- data-plane diagram

Exit criteria:

- someone understands The Loom in 5 minutes
- privacy promise appears before feature hype
- demo shows directory, map, projects, meetings, commitments, changelog

### Phase 1 - Database and admin shell

Duration: 1 week

Deliverables:

- Postgres schema
- typed junction tables
- source records
- record versions
- append-only audit events
- CSV import with consent/provenance validation
- admin CRUD for orgs, places, resources, projects

Exit criteria:

- imports fail safely
- every edit creates an audit event
- visibility rules work

### Phase 2 - Map, projects, meetings

Duration: 1 week

Deliverables:

- MapLibre places map
- project board
- meeting notes archive
- meeting attendance
- meeting dissent capture
- manual commitments
- commitment acknowledgment

Exit criteria:

- no people database exists
- commitments cannot be tracked until acknowledged
- no per-person overdue shame view

### Phase 3 - Highlight-only assist and changelog

Duration: 1 week

Deliverables:

- local-only meeting highlight assist
- verbatim-span rejection gate
- human approval UI
- 50-item eval set
- deterministic weekly changelog

Exit criteria:

- model cannot create commitments directly
- hallucinated spans are rejected
- weekly changelog contains only database facts

### Phase 4 - Public Commonweave deliverable

Duration: 3-5 days

Deliverables:

- commonweave.earth The Loom page
- demo screenshots
- governance docs
- pilot intake form
- setup/support offer

Exit criteria:

- The Loom is visibly part of Commonweave
- pilot partner can understand scope and boundaries
- no one can mistake it for a surveillance dashboard unless they skipped the giant warning labels

## 15. West Waldo demo dataset

Use synthetic people and sourced/synthetic organizations unless public contact data is already approved.

Seed:

- 25 organizations
- 25 places/resources
- 5 projects
- 3 meetings
- 10 commitments
- deterministic weekly changelog

Demo projects:

- WaldoNet AI readiness class
- West Waldo emergency check-in network
- neighborhood cleanup
- small-business web refresh corridor
- community grant preparation

## 16. v0.1 definition of done

The Loom v0.1 is done when:

- Commonweave has a public The Loom page.
- West Waldo demo runs from seed data.
- Directory, map, projects, meetings, commitments, and changelog work.
- No generic graph explorer exists.
- No top-level people/needs/issues tables exist.
- Audit log is append-only.
- Source records and record versions exist.
- Imports require provenance and consent basis.
- Highlight-only AI passes the eval gate.
- Pilot disqualification rubric is public.
- Ethics board and data steward roles exist.
- Privacy-invariants tests pass.
- DeepSeek and Claude critiques are saved and triaged.

## 17. Files in this package

- `C:\Users\simon\.openclaw\workspace\commonweave\docs\the-loom\BUILD-PLAN.md`
- `C:\Users\simon\.openclaw\workspace\commonweave\docs\the-loom\BUILD-PLAN-ADOPTED.md`
- `C:\Users\simon\.openclaw\workspace\commonweave\docs\the-loom\DEEPSEEK-REDTEAM-2026-05-05.md`
- `C:\Users\simon\.openclaw\workspace\commonweave\docs\the-loom\CLAUDE-REDTEAM-2026-05-05.md`
- `C:\Users\simon\.openclaw\workspace\commonweave\docs\the-loom\REDTEAM-TRIAGE-2026-05-05.md`

## 18. Next build action

Build Phase 0:

1. Create seed JSON.
2. Create static demo page.
3. Create banned-use page.
4. Create pilot disqualification rubric.
5. Add The Loom page/section to Commonweave.
6. Run web audit before deploy.
7. Capture screenshot of live Commonweave URL after deploy.
