# Commonweave Claims Ledger

> A claim is something Commonweave says is true about the world or about itself. Each claim should be specific, cited where possible, and falsifiable.
>
> If a claim cannot be falsified, either weaken it or remove it.

This file is a working document. Add claims, weaken claims, contest claims. Status moves from `draft` to `supported`, `disputed`, or `unresolved` as evidence accumulates.

---

## Format

```
C<n>. <Claim, in one sentence>

Status: draft / supported / disputed / unresolved
Confidence: low / medium / high
Evidence: <what backs this up; cite sources>
Falsifiers: <what would prove this wrong>
Related files: <where the claim lives in the repo>
Needed work: <what would resolve this>
```

---

## Active Claims

### C1. The directory is skewed toward formal registry-visible organizations.

Status: weakened
Confidence: high (on the formal-skew framing); medium (on the geographic-skew framing as of 2026-04-25)
Evidence: As of 2026-04-25 (verified directly against `data/commonweave_directory.db`), the directory holds 164,783 records across 172 countries. US+UK now account for ~13.2% (21,697 records). Brazil, Australia, and Bulgaria became the top non-US/UK sources after the April 2026 ingest waves (mapa_oscs_brazil, acnc_charity_register, wikidata_bg_npo). The geographic-skew claim that drove this entry has been substantially weakened by the new ingest. The *formal-registry-skew* claim is unchanged: ~138,803 records (~84%) carry `legibility=formal`, almost all from registries (Brazil mapa_oscs, Australia ACNC, UK Charity Commission, IRS BMF, Wikidata NPO classes). Informal and hybrid coverage remains thin.
Falsifiers: A data audit showing comparable depth of *informal* and *hybrid* coverage (e.g. >5,000 records each, with `legibility` honestly classified, from non-registry sources -- mutual aid networks, community-list curation, indigenous/caste-community networks where appropriate to make visible).
Related files: README.md (What Exists Today), data/commonweave_directory.db, data/search/, data/ingest_acnc.py, data/ingest_brazil_oscs.py, data/ingest_bulgaria_npo.py
Needed work: Audit the auto-classified `legibility=formal` records for accuracy. Continue informal/hybrid source expansion (mutual aid, indigenous community networks, hybrid forms in countries where formal registries don't capture commons work). Re-evaluate this claim quarterly.

### C2. The governance mode for trending-toward-abundance goods is commons-based distribution.

Status: draft
Confidence: medium
Evidence: README "Selective Abundance" governance matrix names solar, open-source software, community gardens with commons-based distribution as the operative governance mode. Real-world examples cited (Centre for Renewable Energy and Action on Climate Change [NG]).
Falsifiers: A persistent pattern where commons-based distribution of these goods leads to under-provision or capture more often than market or state distribution does. A study of 50 community energy projects showing >50% revert to private/state ownership within 10 years would meaningfully weaken this.
Related files: README.md (Selective Abundance section)
Needed work: Cite at least 3 longitudinal studies of commons-based distribution outcomes for energy, software, or food. Add to RESEARCH.md.
2026-11-26 note: one relevant case was source-checked. UK community energy growth collapsed when the feed-in tariff closed; 97% of new community capacity in 2019 had depended on it (SOLUTION-CIRCUITS.md, Community energy transition). That is one country and one policy, so the status stays draft, but it points toward the falsifier. See also C11.

### C3. A large care network relying on volunteers alone will struggle to sustain skilled care without excess burnout.

- **Status** — draft, low confidence.
- **Evidence** — [Unglamorous work](OPEN-PROBLEMS.md#unglamorous-work) reviews care work, time credits and worker ownership. Those cases do not isolate the effect of a wage premium.
- **Falsifier** — [F-FW-2](FALSIFIERS.md#f-fw-2-skilled-care-work-cannot-be-sustained-as-voluntary-surplus).
- **Needed work** — compare networks serving similar needs. The [README](README.md#tensions-and-tradeoffs) budgets for paid backup as a precaution. Whether hard shifts require extra pay is unresolved.

### C4. Directory entries with alignment_score >= 5 reflect organizations actually doing what the framework predicts.

Status: draft
Confidence: low
Evidence: Alignment scoring is a multi-pass keyword scoring against framework mechanisms. 3,657 entries score >=5. Spot-checked manually during initial filtering, but no systematic external validation.
Falsifiers: A blind audit where domain experts review a random sample of 100 high-alignment records and find that <70% actually match the framework area's predicted behavior. Or a finding that alignment_score correlates poorly with independent expert classification.
Related files: data/commonweave_directory.db, data/audit_pass*.py
Needed work: Run a blind external validation on a random sample. Document the precision/recall of the alignment scoring.

### C5. Mycelial Strategy (connective tissue across phases) is necessary for the framework to function.

Status: draft
Confidence: low
Evidence: Asserted in framework. No empirical test in the directory yet.
Falsifiers: Historical case studies where commons-based transitions succeeded without explicit cross-phase connective infrastructure. Or evidence that connective infrastructure failed to prevent capture or fragmentation.
Related files: README.md (The Framework in 90 Seconds), DEEP-DIVE.md
Needed work: Identify 5+ historical commons transitions and assess whether they had Mycelial-equivalent infrastructure and whether it correlates with outcome.

### C6. The directory can reveal a real transition network rather than a loose pile of NGOs.

Status: unresolved
Confidence: low
Evidence: Network edges (2,687) exist between organizations, but edges currently lack provenance — they may be keyword artifacts rather than real-world relationships.
Falsifiers:
  - High-scoring organizations do not actually share mechanisms, relationships, or strategy.
  - Most edges are keyword artifacts rather than real relationships.
  - Non-Western, informal, or hybrid groups are systematically missing.
  - Users cannot find useful collaborators through the map.
Related files: data/build_map_v2.py, map.html
Needed work: Add edge provenance (cw-edge-provenance-001), then sample 50 edges and verify whether the connection is real-world or keyword-only.

### C7. Selective abundance (not post-scarcity) is the honest framing for this transition.

Status: supported
Confidence: medium
Evidence: README explicitly distinguishes goods trending cheap (energy, info, food) from persistently scarce (land, water, care, attention). Backed by Doughnut Economics framing and Ostrom's commons work.
Falsifiers: Evidence that all framework-relevant goods become non-rival within a near-term horizon (no longer requiring governance for scarcity). This is unlikely on physical-resource grounds but should be re-examined as automation advances.
Related files: README.md (Selective Abundance section)
Needed work: Add a 5-year and 25-year scarcity forecast for each goods category, with cited sources.

### C8. Visibility is not legitimacy: a registered organization is not necessarily aligned, and an unregistered group is not necessarily fringe.

Status: supported
Confidence: high
Evidence: The CRITIQUE.md and the legibility column design explicitly acknowledge this. Directory holds candidate (Tier D) and registry-backed (Tier B) records separately.
Falsifiers: Evidence that registry-backed orgs match framework behavior at a rate indistinguishable from informal groups (would suggest the legibility distinction is not informative).
Related files: README.md, CRITIQUE.md, data/commonweave_directory.db (legibility column)
Needed work: Once legibility backfill is done, compare framework-fit rates across formal/hybrid/informal groups.

### C9. Some combinations of organization types have a documented record of addressing a specific problem together.

Status: supported (for 12 of 21 listed combinations); draft (for 7); unsupported (for 2)
Confidence: medium
Evidence: SOLUTION-CIRCUITS.md grades each combination. Twelve have at least one source showing the listed kinds of organization working together (for example union-sponsored cooperative housing, tenant purchase laws, anchor procurement). Seven have evidence for the parts only. Two carry no checked precedent. Sources were opened by an automated pass on 2026-11-26 and have not been re-checked by a person.
Falsifiers: A human re-check that finds more than one in five cited sources does not say what is quoted. Or, for any single combination, the test written under "What would count against it" in SOLUTION-CIRCUITS.md.
Related files: SOLUTION-CIRCUITS.md, data/circuits.yaml, OPEN-PROBLEMS.md
Needed work: Human source re-check (cw-circuit-source-recheck-001). Find or remove the two hypothesis circuits (cw-circuit-hypothesis-evidence-001).

### C10. The directory can find, in one place, the organizations a combination needs.

Status: disputed
Confidence: high (that it mostly cannot, on the April 2026 release)
Evidence: `data/map/circuit-coverage.json`. Of 21 combinations, 7 have no recorded city where every role has a rule match, 19 have fewer than ten, and the median is one city. The roles most often missing are cooperative lenders (188 release records), tenant organizations (21), food hubs (34) and time banks (3). The United States release holds 26 records modelled as labor unions and 136 under the labor-union activity code, of which 84 are joint labor-management funds, so union locals are nearly absent.
Falsifiers: This claim would be supported if, after targeted ingest of the missing roles, at least half the combinations show 25 or more cities with every role and a local reviewer confirms the role assignments in a sample (FRAMEWORK-OPERATING-MODEL.md "useful suggestions" gate).
Related files: data/build_circuits.py, data/map/circuit-coverage.json, data/audit/circuit-role-precision.json
Needed work: cw-union-locals-ingest-001; ingest of credit unions and tenant organizations with consent-appropriate sources; a second, blind review of role rules (cw-role-rule-precision-001).

### C11. Working examples of meeting needs outside the market mostly depend on continuing public funding or enabling law.

Status: draft
Confidence: medium
Evidence: OPEN-PROBLEMS.md (Partial abundance). Checked cases where provision shrank or stopped when support was withdrawn: Eugene's crisis service (2025), UK community energy after the feed-in tariff closed, Finland's homelessness rise after benefit cuts (2025), grant dependence among US food hubs. Each circuit lists what it needs that the directory cannot supply.
Falsifiers: A sample of 20 commons-based services that lost their main public funding line, of which more than half were still operating at similar scale two years later.
Related files: OPEN-PROBLEMS.md, SOLUTION-CIRCUITS.md, README.md (Selective Abundance)
Needed work: Build the sample. This claim cuts against a reading of C2 in which commons provision is self-sustaining.

### C12. In a specified broadband rollout, a cheaper comparable cooperative offer will meet its year-one switching target and every subscriber class will gain a binding say over rates.

- **Status** — unresolved, low confidence. No rollout selected or results claimed.
- **Source of the prediction** — a narrower version of [parallel institution-building in the README](README.md#the-framework-in-90-seconds) and [Mechanism 4](THEORY-OF-CHANGE.md#mechanism-4-parallel-institution-building). The general prediction of automatic migration has been withdrawn.
- **Counterexample to counting members as voters** — [Rural Broadband Cooperative bylaws](https://ruralbroadbandcoop.org/bylaws/), sections 1.2 and 3.6. Check the Basic Member exclusion alongside the general voting rule. The text alone cannot establish current practice.
- **Falsifier and needed work** — [F-FW-6](FALSIFIERS.md#f-fw-6-broadband-switching-and-control). Register one forecast before launch and trace the first rate decision. Report both results even if they diverge.

---

## Adding a claim

When you add a claim:

1. Number it sequentially.
2. Quote or precisely reference the source location in the repo.
3. Set confidence honestly. Default to `low` if unsure.
4. Provide at least one concrete falsifier. If you can't, the claim is too vague.
5. Identify what work would resolve the claim's status.

A claim with no falsifier is not a claim. It's a vibe.
