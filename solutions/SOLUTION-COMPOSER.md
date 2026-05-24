# Commonweave Solution Composer

Generated: 2026-05-04

## Short version

Yes: Commonweave should not only catalog organizations. It should learn how to compose them.

The useful unit is not "an org". The useful unit is a **solution circuit**: a set of tools, org models, policies, infrastructure, and funding loops that attack several root causes at once.

The labor + land trust housing guide is the pattern:

1. Land trust removes land from speculation.
2. Worker coop turns repair/construction spend into local ownership and skills.
3. Housing coop or CLT homes keep the benefit permanent.
4. Anchor contracts create demand.
5. Community wealth fund catches surplus and buys the next asset.

That is not a program. It is a flywheel.

## What changed in Commonweave

This folder adds a first-pass composition layer:

- `C:\Users\simon\.openclaw\workspace\commonweave\solutions\solution-primitives.json`
  - reusable building blocks like CLTs, worker coops, energy coops, broadband coops, CHW networks, resilience hubs, anchor procurement, participatory budgeting, tool libraries, shared back offices.

- `C:\Users\simon\.openclaw\workspace\commonweave\solutions\root-problems.json`
  - root-problem maps for housing insecurity, rural disconnection, care deserts, local wealth leakage, food/land fragility, and democratic legitimacy gaps.

- `C:\Users\simon\.openclaw\workspace\commonweave\solutions\solution-recipes.json`
  - 8 composable recipes that string primitives together.

- `C:\Users\simon\.openclaw\workspace\commonweave\solutions\evaluate-compositions.js`
  - deterministic scoring, no model calls, no DB writes.

- `C:\Users\simon\.openclaw\workspace\commonweave\solutions\reports\solution-composer-score-2026-05-04.md`
  - ranked report from the evaluator.

## The method

For any deep problem, the composer asks:

1. What are the symptoms?
2. What are the root causes?
3. Which primitives hit those causes directly?
4. Which primitives depend on each other?
5. What coalition could realistically hold the bundle?
6. What is the smallest pilot that proves the circuit?
7. What are the failure modes?
8. What directory queries would find real-world examples?

## Current recipe set

### 1. Labor + land trust housing engine

A CLT owns land, a worker-owned repair/retrofit coop improves homes, limited-equity housing keeps affordability permanent, anchor procurement creates demand, and a community wealth fund buys the next property.

Solves at once: affordability, good jobs, housing quality, skills, energy burden, local wealth retention.

### 2. Rural microgrid + broadband + care stack

A trusted rural hub combines backup power, community broadband, telehealth, community health workers, tool library, and emergency coordination.

Solves at once: outages, broadband gaps, telehealth access, emergency vulnerability, social isolation, local repair capacity.

### 3. Food + health + land prescription loop

A land commons supports producers, a cooperative food hub manages logistics, schools/hospitals buy reliably, and health workers prescribe food access.

Solves at once: food insecurity, farm income, preventive health, land access, local procurement.

### 4. Anchor procurement cooperative foundry

Hospitals, universities, cities, and large nonprofits carve out contracts for worker coops, backed by shared bookkeeping/legal/admin infrastructure.

Solves at once: stable demand, worker ownership, local wealth, skills, admin burden.

### 5. Vacant lot to resilience commons

A land bank/CLT turns vacant parcels into food, shade, tool libraries, repair days, cooling sites, and neighborhood governance practice.

Solves at once: vacancy, heat resilience, food access, repair access, civic trust, land stewardship.

### 6. Platform coop for care and repair

A locally owned platform bundles home repair, accessibility modifications, wellness checks, meal support, and care referrals. Start concierge-style, not app-first.

Solves at once: care access, aging in place, worker ownership, home safety, platform rent extraction.

### 7. Indigenous autonomy infrastructure shield

Community-led, consent-governed infrastructure support for communications, energy, food, and emergency resilience. Commonweave only documents public models or helps if invited.

Solves at once: infrastructure dependence, data extraction, food/energy fragility, emergency vulnerability.

### 8. Open-source civic operating system

A local open-source civic stack connects problems, assets, budgets, working groups, Commonweave examples, and shared services.

Solves at once: coordination cost, civic legitimacy, org discovery, admin burden, replication of proven models.

## First evaluator result

The deterministic score favored lower-capital, faster pilots:

1. Vacant lot to resilience commons - 6.28/10
2. Labor + land trust housing engine - 6.17/10
3. Anchor procurement cooperative foundry - 6.16/10

This is not a truth oracle. It is a bias check. It makes assumptions visible.

## Opinion

The directory should become a **pattern language for material sufficiency**.

A plain directory answers: "Who exists?"

A better Commonweave answers:

- Who exists?
- What problem do they solve?
- What tools do they use?
- What do they need next?
- Who should they partner with?
- What bundle would solve three problems instead of one?
- Has anyone already proven that bundle somewhere else?

That is the leap from database to coordination engine.

## Guardrails

- Do not auto-promote recipes to truth.
- Do not expose sensitive groups to maps or attention without review.
- Do not confuse a coalition diagram with actual trust between people.
- Do not make software the protagonist.
- Every recipe needs at least one boring first pilot.
- Every recipe needs a failure-mode list before it gets a pretty diagram.

## Next build

1. Add `composition_tags` to candidate leads, probably inside `raw_json` first to avoid schema churn.
2. Patch source discovery so leads get tagged as primitives when text matches CLT, worker coop, broadband coop, food hub, etc.
3. Add a `compose-for-problem.js` tool:
   - input: root problem + geography
   - output: local org candidates + missing primitives + recipes + query seeds
4. Add eval cases for real circuits, not just individual orgs:
   - CLT + workforce + housing
   - broadband + rural care
   - food hub + health worker
   - anchor procurement + worker coop
5. Create a human-review workflow for promoting a recipe from speculative to documented.

## DeepSeek red-team patch notes

DeepSeek caught several strong misses. Adopted:

### 1. Context preconditions

Recipes now carry `context_preconditions`. CLTs, anchor procurement, vacant-lot commons, and broadband coops are not universal Lego bricks. They depend on law, tenure, public authority, capital access, and political safety.

Important correction: in customary, communal, Indigenous, or state-tenure land contexts, "community land trust" may be the wrong frame. Added primitive:

- `customary-land-stewardship`

### 2. Power and antagonists

The first draft treated barriers too much like coordination gaps. Real circuits face opponents: landlords, telecoms, utilities, zoning boards, procurement incumbents, extractive industries, and sometimes the state.

Added primitives:

- `tenant-union`
- `policy-campaign`
- `legal-defense-fund`

Recipes now include `antagonists` where obvious.

### 3. Capital and class

The first draft underplayed the class filter. Many recipes require upfront capital. Grants and philanthropy can quietly steer the whole thing.

Added primitive:

- `solidarity-finance`

This covers non-extractive patient capital, loss reserves, mutual credit-adjacent thinking, and financing that does not demand venture-style extraction.

### 4. Data sovereignty and consent

A policy note is not enough. If Commonweave tags, maps, or composes sensitive groups, consent/visibility has to be a system feature.

Added primitive:

- `data-governance-consent`

Recipes now carry `consent_visibility`, and the Indigenous autonomy recipe is explicitly consent-first with contest/remove/obscure rights.

### 5. Care work and the informal economy

The first draft made care too schedulable and formal. Survival often happens through informal, relational, feminized, disabled, migrant, family, and neighbor networks that should not be forced into platform logic.

Added primitive:

- `informal-care-mutual-aid`

### 6. Evaluator humility

The score dropped after adding friction, which is good. The evaluator is not an oracle. It currently rewards speed and feasibility enough that deep, slow, high-capital transformations can be undervalued.

Every score report should be read as: "given these assumptions, this is less silly," not "this is correct."

## Failure modes of the Composer itself

- **Recipe tourism:** funders, cities, or AI agents copy a recipe without local trust.
- **Central-planner cosplay:** the tool quietly becomes a top-down recommendation engine.
- **Directory as surveillance:** tags and maps expose groups that should stay fuzzy.
- **Funder shopping list:** ranked recipes become what grants fund, narrowing imagination.
- **Primitive flattening:** CLT/co-op/hub labels erase culturally distinct forms.
- **Software theater:** building dashboards replaces organizing.
- **Context collapse:** a circuit proven in one legal/cultural setting gets exported badly.
- **Professional-manager capture:** assets accumulate under respectable local insiders while precarious residents stay outside.
- **Burnout transfer:** the tool creates more planning work for the people already carrying the crisis.

## Boring first pilot for the Composer itself

Do not start global.

Pick one geography and one problem. Suggested pilot:

- Geography: Kansas City / West Waldo / Missouri region
- Problem: housing insecurity + home repair + local wealth leakage
- Recipe: labor + land trust housing engine
- Inputs:
  - 10 local orgs from the Commonweave DB / source queue
  - 5 outside model examples from the directory
  - 3 missing primitives
  - 1 actual first pilot proposal
- Human review:
  - Simon reviews the output before anything public.
  - No outreach, no publishing, no mapping sensitive groups.

Success criteria:

1. It finds at least 3 plausible local actors.
2. It names at least 2 missing primitives honestly.
3. It produces a smaller first pilot than a human would naturally over-plan.
4. It lists who would oppose or block it.
5. It avoids claiming the coalition exists before relationships exist.

## Architecture rule

Commonweave can recommend **questions and missing pieces** before it recommends **solutions**.

Better output:

> "This region has a CLT-like actor and repair demand, but no visible tenant power org or non-extractive finance source. The next useful search is not another housing nonprofit. It is tenant organizing + solidarity finance + city land-bank policy."

Worse output:

> "Launch a CLT/worker-coop housing engine."

The first helps. The second is a grant proposal wearing a fake mustache.

## Solution Autoresearch / Karpathy eval loop

Added at `C:\Users\simon\.openclaw\workspace\commonweave\solutions\autoresearch\`. This is the Composer's gradebook: eval cases for whole solution circuits, composition/search strategies, and deterministic scoring that flags missing primitives, weak pilots, consent risk, antagonist blindness, and overclaiming.

Run:

```powershell
node C:\Users\simon\.openclaw\workspace\commonweave\solutions\autoresearch\score-compositions.js --json
node C:\Users\simon\.openclaw\workspace\commonweave\solutions\autoresearch\run-autoresearch.js
```

It writes reports to `C:\Users\simon\.openclaw\workspace\commonweave\solutions\autoresearch\reports\`. It does not call models, write the DB, publish recommendations, or promote recipes to truth.

