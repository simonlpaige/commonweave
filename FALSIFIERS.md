# Falsifiers

> Commonweave should become **easier to disprove, not harder**. A project that cannot be falsified cannot be trusted.

A good falsifier is:

- **concrete** — names a measurable thing that could be observed,
- **observable** — could be checked by a third party,
- **tied to a specific claim** — references a CLAIMS.md entry,
- **not merely a vibe** — "if it feels wrong" is not a falsifier,
- **capable of changing the project** — if the falsifier triggered, something would actually have to change.

If a claim cannot be falsified, weaken it or remove it.

---

## Project-level falsifiers

These would weaken or invalidate Commonweave as a whole, not just a single claim.

### F-PROJ-1. The directory is a loose pile, not a network.

Tied to: C6
Test: Sample 50 edges from `map.html` after edge provenance lands. Independently verify whether the two organizations in each edge have any real-world connection (shared funding, shared members, shared strategy, public collaboration). If <40% are real, the edges are keyword artifacts and the network claim collapses.
What changes if falsified: Either rebuild edge generation from a different signal, or remove the network framing from the README.

### F-PROJ-2. Informal and hybrid groups are systematically missing at a scale that makes the framework parochial.

Tied to: C1
2026-04-25 update: The geographic-skew version of this falsifier ("Non-Western groups missing") has been partly addressed by the April 2026 Wave A ingest (Brazil, Australia, Bulgaria). The *informal/hybrid* version remains live and is now the sharper question.
Test: After legibility audit and informal/hybrid source expansion, if formal-registry records still account for >75% of high-alignment entries (`alignment_score >= 5`), the directory has not corrected for its origin bias -- it has only added more registries.
What changes if falsified: Reframe Commonweave as a "registry-visible commons directory" rather than a directory of commons work generally. Or commit to a non-registry ingest pipeline (mutual-aid networks, community lists, indigenous-community networks where consent-appropriate) as a hard prerequisite for v2.

### F-PROJ-3. High-alignment organizations don't actually do what the framework predicts.

Tied to: C4
Test: Blind external review of 100 randomly sampled `alignment_score >= 5` records. If <70% of expert classifications agree with the directory's framework-area assignment, alignment scoring is unreliable.
What changes if falsified: Rebuild the scoring system, or reduce the directory's claim from "aligned organizations" to "keyword-matched candidates."

### F-PROJ-4. Users cannot find useful collaborators through the directory or map.

Tied to: C6
Test: Recruit 10 organizers, researchers, or co-op builders. Ask each to find 3 potentially useful collaborators using the directory and map alone. If <50% report at least one useful contact, the directory is not functioning as a coordination tool.
What changes if falsified: Refocus on the directory as a research artifact, not a coordination layer. Or rebuild discovery (search, filtering, recommendations).

### F-PROJ-5. Commonweave is read by humans but not improved by them.

Test: After 12 months of public visibility with a working PR template and agent-task pipeline, if the project has fewer than 10 external contributors with merged PRs, the contribution funnel is broken.
What changes if falsified: Reduce scope. Remove participation framing from the README. Either accept that Commonweave is a personal research artifact, or invest in real outreach and onboarding.

### F-PROJ-6. The directory cannot assemble a solution circuit in a real place.

Tied to: C10, C6
2026-11-26 result: this test was run on the April 2026 release and the directory mostly failed it. Seven of 21 circuits have no recorded city with a rule match for every role; the median is one city. See `data/map/circuit-coverage.json`.
Test: Rerun `python data/build_circuits.py` after each release. Separately, in one pilot locality, ask a local reviewer whether the candidates offered for each role are plausible.
What changes if falsified: Already triggered. The README now says local discovery is mostly not yet possible. If coverage does not improve after the missing roles are ingested, remove the circuit goals from the map and keep the catalogue as a reading.

---

## Framework-level falsifiers

### F-FW-1. Commons-based distribution does not solve trending-toward-abundance goods.

Tied to: C2
Test: Longitudinal study of >=50 community energy or open-source-food projects over 10+ years. If >50% are captured, defunded, or revert to private/state distribution within 10 years, commons-based distribution is fragile in a way the framework does not currently acknowledge.
What changes if falsified: Add a "fragility" section to the framework. Identify what governance interventions are needed to make commons-based distribution survive.

### F-FW-2. Skilled care work cannot be sustained as voluntary surplus.

Tied to: C3
A counterexample would be a volunteer-only skilled care network serving over 1,000 people annually for more than ten years. Compare like needs with a paid network over the same period using the same burnout measure, including leavers, missed care and unpaid family hours. If coverage holds without higher burnout or shifted work, withdraw the presumption against volunteer-only provision under those conditions. Incomplete records leave the comparison open. This test cannot establish whether an additional pay premium works.

### F-FW-3. Mycelial Strategy (cross-phase connective tissue) is necessary.

Tied to: C5
Test: At least one historical commons transition (Mondragon-style worker-cooperative federation, the Quaker network, Indian self-help group movements, etc.) that succeeded without explicit cross-phase connective infrastructure.
What changes if falsified: Reframe Mycelial Strategy as one viable connective approach among several, not a necessary feature.

### F-FW-4. Selective abundance is the honest framing.

Tied to: C7
Test: Evidence that all framework-relevant goods (including land, fresh water, skilled care, attention) become effectively non-rival within a near-term (25-year) horizon.
What changes if falsified: Move toward post-scarcity framing. Most current evidence runs the other direction (climate, demographics, attention economy), so this is unlikely — but the falsifier is on the table.

### F-FW-5. Solution circuits survive the loss of their public funding or enabling law.

Tied to: C11, C2
Test: Take 20 documented cases where a circuit's main public funding line or legal support was withdrawn. Record whether the service was operating at similar scale two years later.
What changes if falsified: If more than half survive, C11 is wrong and the "partial abundance" position in OPEN-PROBLEMS.md is too pessimistic. If fewer than a quarter survive, the framework should describe these as publicly funded services with community governance, and stop describing them as alternatives to public provision.

### F-FW-6. Broadband switching and control

[Claim C12](CLAIMS.md#c12-in-a-specified-broadband-rollout-a-cheaper-comparable-cooperative-offer-will-meet-its-year-one-switching-target-and-every-subscriber-class-will-gain-a-binding-say-over-rates) makes two predictions. This is a proposed field test, separate from the directory usability pilot.

**Before launch.** Archive the service boundary, start date, incumbent household count and the financing plan’s positive target for household switches still active at month 12. Fix comparable speed and reliability thresholds and compare first-year prices including installation, equipment and exit fees. Record prior voting rights. Without a comparable lower-cost offer, a defined cohort and a specific switch target, leave the migration forecast unresolved. Overall break-even subscriptions cannot substitute for switches.

**After 12 months.** Count confirmed retained switches from that original cohort. Keep lockouts and refusals in the denominator. Report newly connected households, business accounts, unmet demand and incumbent price changes separately. Publish safe aggregates and the counting method. An independent reviewer should be able to reproduce the bounds without publishing household records.

- If confirmed switches reach the target, the forecast holds locally.
- If confirmed plus all unknown switches fall short, withdraw the forecast and revise the financing plan before proposing expansion.
- Otherwise the forecast remains unresolved. For example, 34 confirmed and 4 unknown miss a target of 40. With 7 unknown the same forecast remains open.

**At the first rate decision.** Trace each subscriber class, including discounted users, through the bylaws, elections, minutes, vetoes and implemented rates. A gain requires a new binding vote on rates or the right to elect a board with effective authority. An excluded class, unchanged rights for a class or an outside override defeats the claim of a gain for everyone. Withdraw that claim even if subscriptions exceed the target. Missing evidence or no decision yet leaves practice unresolved.

**Interpretation.** Passing both tests supports this forecast in this place. It cannot identify why people switched or establish a general transition. When only access improves, report that narrower outcome. [Read the debate](RED-TEAM.md#who-gets-a-vote).

---

## Data-level falsifiers

### F-DATA-1. The 26,022 candidate count is inflated by duplicates or near-duplicates.

Test: Run `data/dedup_merge.py` against the current DB and report how many merges fire. If >5% of records merge, the headline count is misleading.
What changes if falsified: Update the README headline number. Annotate the difference between "rows in DB" and "distinct organizations."

### F-DATA-2. Geocoded points are concentrated in a few cities, not spread across countries.

Test: For each of the 61 countries, check what fraction of geocoded points fall within a single metro area. If >70% of countries have >50% of their points in one metro, the geographic-coverage claim is misleading at sub-country resolution.
What changes if falsified: Add a "geographic concentration" caveat to the directory description. Prioritize secondary-city ingest.

### F-DATA-3. Most "broken websites" are tracking-parameter false positives.

Test: For records flagged with broken websites, re-run liveness checks with stripped UTM/tracking parameters and a real browser User-Agent. If >40% pass after stripping, the broken-site signal is unreliable.
What changes if falsified: This was already partly addressed in lead-finder v2 (see workspace TOOLS.md). Mirror the same fix in directory liveness checks.

### F-DATA-4. Role rules are too inaccurate to support circuit coverage.

Tied to: C10
Test: A second reviewer, blind to the first review in `data/audit/circuit-role-precision.json`, judges a fresh sample of 30 matches per role using each organization's own website. If fewer than 60% are plausible for a role, that rule is unreliable.
2026-11-26 first pass (one AI reviewer, names only, 10 per role): four roles were at or below 5 of 10 (labor union, cooperative developer, workforce training, school) and anchor institution was 3 of 10.
What changes if falsified: Remove the failing role from coverage counts and from the map until its rule is rebuilt from a better field than the name.

---

## Adding a falsifier

When adding a falsifier:

1. Tie it to a specific claim in `CLAIMS.md` (or a section of `README.md` if the claim is not yet captured).
2. Make the test concrete and reproducible.
3. State explicitly what would change if the falsifier triggered.
4. Mark it `F-PROJ-`, `F-FW-`, or `F-DATA-` and number sequentially within section.

A falsifier is a promise: if the test runs and fails, the project changes. If you wouldn't honor that promise, don't add the falsifier.
