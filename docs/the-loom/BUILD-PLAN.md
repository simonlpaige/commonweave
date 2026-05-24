# The Loom - Commonweave Small-Community Operating Layer

Status: build plan v0.1  
Parent: Commonweave  
Site deliverable: commonweave.earth/the-loom or /loom  
Working description: a trusted civic memory and coordination system for small communities.

## 1. One-sentence product

The Loom is a Commonweave deliverable that helps a neighborhood, nonprofit coalition, or small municipality see its local resources, projects, commitments, and gaps in one governed operating map.

It is Palantir-shaped only in the boring useful way: ontology, messy data ingestion, relationship mapping, workflows, permissions, audit trails, and AI helpers. It is explicitly not surveillance software.

## 2. What The Loom is for

Small communities usually do not lack goodwill. They lack shared memory.

The Loom answers:

- Who is already helping with this?
- What resources exist nearby?
- Which projects are active?
- What did we promise at the last meeting?
- What is blocked?
- Who should coordinate?
- What grants or partners fit this need?
- What changed this week?

The product is not a chatbot over civic data. It is a living coordination layer.

## 3. Position inside Commonweave

Commonweave has two existing pillars:

1. The framework: why an effortless economy needs democratic, commons-based systems.
2. The directory: who is already building pieces of that transition.

The Loom becomes the third pillar:

3. The local operating layer: how one community actually coordinates work, resources, meetings, and decisions.

Relationship:

- Commonweave directory provides broad source data.
- The Loom adds local verification, relationships, workflows, maps, projects, and AI briefs.
- commonweave.earth presents The Loom as a concrete deliverable, not a separate shiny squirrel.

Public copy:

> The Loom turns local civic knowledge into shared operating memory: directories, maps, project boards, meeting follow-ups, and AI-assisted briefs for communities that want to coordinate without losing the thread.

## 4. Banned use doctrine

The Loom must not become civic surveillance wearing a cardigan.

Banned uses:

- predictive policing
- protest monitoring
- immigration enforcement
- person-level risk scoring
- suspicious-person maps
- individual dossiers
- scraping private groups without permission
- health, housing, legal, or domestic-violence case management without specialist governance
- automated adverse decisions about people
- hidden scoring of residents, volunteers, clients, or organizations

The Loom is for resource coordination and collective memory, not population control.

## 5. Privacy model

Every record has `privacy_level`:

- `public`: public website, open data, approved public page
- `community_shared`: visible to approved partner members
- `private`: internal team notes and draft work
- `sensitive`: housing, health, legal, minors, domestic violence, immigration, hardship, or vulnerable-person context
- `restricted`: named-person access only

Rules:

- People records start opt-in unless they are public officials or public organization contacts.
- Sensitive records are excluded from AI summaries unless explicitly allowed for a specific workflow.
- Public pages are generated only from approved public fields.
- All AI output is draft until human-approved.
- Every import stores source, timestamp, confidence, and reviewer state.
- Every sensitive view/edit writes an audit event.

## 6. MVP wedge

Do not launch as “Palantir for neighborhoods.” That phrase sounds like a drone trying to join a block party.

Launch as:

> The Loom: living directory, project memory, and weekly brief for small communities.

MVP customer/pilot:

- West Waldo / WaldoNet context first
- then one nonprofit coalition or neighborhood association
- then one community foundation/chamber/small municipality demo

MVP features:

1. Local organization/resource directory
2. Community map
3. Project board
4. Meeting memory and commitments
5. Weekly AI brief with citations
6. Grant/opportunity matcher-lite
7. Privacy labels and audit log

## 7. Initial ontology

Objects:

- `organizations`
- `people`
- `places`
- `resources`
- `needs`
- `projects`
- `events`
- `meetings`
- `commitments`
- `issues`
- `grants`
- `documents`
- `relationships`
- `source_records`
- `audit_events`
- `ai_outputs`

Universal fields:

- `id`
- `type`
- `name` or `title`
- `description`
- `privacy_level`
- `source_id`
- `source_url`
- `confidence`
- `verification_status`
- `last_verified_at`
- `owner_id`
- `status`
- `tags`
- `created_at`
- `updated_at`

Relationship examples:

- organization provides resource
- organization serves place
- project needs resource
- meeting produced commitment
- commitment assigned to person or organization
- grant may fund project
- issue affects place
- document supports project
- person represents organization

## 8. Technical architecture

Default stack:

- Backend: Node.js/TypeScript or Python/FastAPI
- Database: Postgres with PostGIS and pgvector
- Relationship model: Postgres relationship tables first, graph DB later only if needed
- Frontend: Next.js or Astro plus React dashboard islands
- Maps: MapLibre
- Jobs: simple queue/cron worker
- Documents: local/S3-compatible object store
- AI: local Ollama for classification/summarization, DeepSeek/OpenAI for harder synthesis when allowed
- Deployment: Docker Compose single-tenant first, Cloudflare tunnel or VPS
- Backups: nightly encrypted database dump plus restore test

Opinionated choice: start with Postgres + PostGIS + pgvector. Neo4j waits. Most graph-database urges are just schema anxiety in a trench coat.

## 9. Data ingestion plan

Phase 1 sources:

- Commonweave directory seed records
- manual CSV upload
- Google Sheet export/import
- public websites
- city open data
- public event calendars
- meeting notes uploaded by users
- grants/opportunity feeds

Later sources:

- email forwards, opt-in only
- Airtable connector
- 311/open-data APIs
- volunteer forms
- referral logs, only with specialist governance

Never ingest:

- private Facebook groups without explicit admin/member permission
- raw private messages
- full mailbox dumps
- resident social graphs
- employer/client confidential data

## 10. AI workflows

AI jobs in v1:

1. Meeting-to-actions
   - input: notes/transcript
   - output: decisions, commitments, owners, deadlines, unresolved questions

2. Weekly brief
   - input: project changes, commitments, events, directory updates
   - output: what changed, what is blocked, what needs human attention

3. Directory verification assist
   - input: known org + public website/record
   - output: possible changed phone/hours/status, confidence, source links

4. Resource matching
   - input: need + constraints
   - output: candidate resources with citations and caveats

5. Grant matching lite
   - input: project + org profile
   - output: likely fits, missing requirements, deadlines

6. Public-page draft
   - input: approved public records
   - output: ADA/SEO/AI-readable public page draft with JSON-LD

Hard rule: AI suggestions cannot update public claims, sensitive records, referrals, or outgoing messages without human approval.

## 11. Build phases

### Phase 0 - Doctrine and clickable demo

Duration: 3-5 days

Deliverables:

- this build plan
- civic data ethics page
- banned-use page
- Loom landing page section on commonweave.earth
- static clickable demo using West Waldo sample data
- seed JSON files for orgs, places, projects, meetings, commitments

Exit criteria:

- someone can understand The Loom in 5 minutes
- privacy promise is visible before feature hype
- demo shows map, directory, projects, meeting memory, and weekly brief

### Phase 1 - Local data model and dashboard

Duration: 1-2 weeks

Deliverables:

- database schema
- import scripts for CSV/Commonweave records
- admin dashboard
- directory view
- project board
- MapLibre view
- audit_events table
- privacy labels in UI

Exit criteria:

- create/edit/search orgs, places, resources, projects
- map renders local records
- every edit creates audit event
- public/private visibility works

### Phase 2 - Meeting memory and commitments

Duration: 1 week

Deliverables:

- meetings module
- commitment extraction draft workflow
- owner/deadline/status tracking
- weekly open-loop view

Exit criteria:

- upload or paste meeting notes
- AI drafts actions with citations to note lines
- human approves actions
- overdue commitments appear in weekly brief

### Phase 3 - AI weekly brief and resource matching

Duration: 1-2 weeks

Deliverables:

- weekly brief generator
- cited resource matching workflow
- human approval queue
- ai_outputs registry with prompt/version/source links

Exit criteria:

- brief distinguishes fact/read/guess
- every recommendation links to source records
- sensitive records excluded by default

### Phase 4 - Grant/opportunity matcher lite

Duration: 1 week

Deliverables:

- grants table/import
- project eligibility checklist
- missing-docs detector
- draft narrative generator

Exit criteria:

- match local projects to 10 sample opportunities
- generate a grant-readiness checklist
- no submission automation

### Phase 5 - Commonweave site deliverable

Duration: 3-5 days

Deliverables:

- commonweave.earth/the-loom landing page
- demo screenshots
- public docs
- governance/ethics docs
- pilot intake form
- “start with a living directory” offer

Exit criteria:

- The Loom is visibly part of Commonweave
- pilot partner can understand scope, data boundaries, and first-week deliverables

## 12. West Waldo demo dataset

Minimum seed:

- 25 organizations
- 25 places/resources
- 5 projects
- 3 meetings
- 10 commitments
- 10 grants/opportunities

Demo screens:

1. Map
2. Resource directory
3. Project board
4. Meeting memory
5. Weekly brief

Candidate demo projects:

- WaldoNet AI readiness class
- West Waldo emergency check-in network
- neighborhood cleanup
- small-business web refresh corridor
- community grant application

Use synthetic people and synthetic commitments unless Simon explicitly provides public/approved records.

## 13. Security and operations

Minimum controls:

- single-tenant deployments first
- role-based access control
- row-level privacy filtering
- audit log for sensitive access
- source provenance everywhere
- nightly encrypted backups
- restore test monthly
- dependency scan weekly
- domain/TLS/header monitor
- clear incident response doc
- no secrets in repo or memory files

## 14. Pricing/funding hypothesis

Possible offers:

- Demo/free: public directory snapshot and static map
- Pilot: $1,500-$5,000 setup for one coalition/neighborhood, plus $100-$500/mo hosting/support
- Foundation/civic grant: $15k-$75k for regional deployment and training
- Sponsor model: local businesses or foundations fund public resource directory

Do not depend on neighborhood associations alone. They have tiny budgets and heroic snack-table energy, not SaaS budgets.

## 15. Definition of done for v0.1

The Loom v0.1 is done when:

- The Loom has a public Commonweave landing page.
- A West Waldo demo works with synthetic/sourced records.
- Directory, map, projects, meetings, commitments, weekly brief all exist.
- Privacy labels and audit events exist from day one.
- AI outputs cite source records and require approval for public/sensitive actions.
- There is a pilot intake path.
- DeepSeek and Claude red-team critiques have been triaged.

## 16. Immediate next actions

1. Create `commonweave/docs/the-loom/` package.
2. Generate West Waldo synthetic seed JSON.
3. Build static demo first, not a full app.
4. Add The Loom page to commonweave.earth.
5. Red-team privacy/governance/scope with DeepSeek and Claude.
6. Triage critiques into STRONG / MEDIUM / PUSHBACK.
7. Build v0.1 only after critique changes are folded in.
