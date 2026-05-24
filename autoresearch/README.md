# Commonweave Autoresearch Layer

A Karpathy-style eval/autoresearch loop that lives **on top of** the existing
30-minute `source-discovery-loop.js`. It does not import anything to the DB.
It measures whether the discovery loop is finding the right things, week over
week, and gives us deterministic scores to tune queries against.

## What's here

```
autoresearch/
├── eval-cases.json         # Hand-curated recall targets (orgs + connector types)
├── query-templates.json    # Strategy templates with intent + risk notes
├── score-discovery.js      # Deterministic scorer: leads/queue -> JSON + Markdown report
├── run-autoresearch.js     # Daily orchestrator: discovery once, then score
├── reports/                # Daily output: autoresearch-score-YYYY-MM-DD.{json,md}
└── README.md               # This file
```

## How the loop works

```
                source-discovery-loop.js (every 30m, cron)
                     |  appends leads to source_discovery_leads.jsonl
                     |  appends queue entries to ingest_queue.json
                     v
        run-autoresearch.js (daily 22:20 CT, cron)
                     |  runs discovery one more time
                     |  then runs score-discovery.js
                     v
        score-discovery.js (read-only)
                     |  reads eval-cases.json + query-templates.json
                     |  reads leads + queue
                     |  writes reports/autoresearch-score-YYYY-MM-DD.{json,md}
```

The scorer reports six dimensions:

1. **Eval recall** — fraction of weighted eval cases whose expected terms or
   domains appear in any lead/queue entry.
2. **Connector quality** — share of leads classified as `network-connector` or
   `directory-source` (vs raw `source-lead`).
3. **Source diversity** — distinct domains across leads, with a guardrail
   against any one host dominating.
4. **Geography repair** — share of leads/queue that mention non-anglosphere
   countries or hybrid/indigenous movement vocabulary.
5. **Legibility balance** — distribution of `legibility` values in queue. Marked
   unavailable if the queue lacks legibility data.
6. **Query template coverage** — best-effort attribution of leads to a template
   strategy. Marked unknown if leads carry no strategy/query metadata.

## Safety boundaries

- **No DB writes.** Neither `score-discovery.js` nor `run-autoresearch.js`
  opens `commonweave_directory.db`. Promotion to the directory remains a
  separate, human-gated step (see `tools/ingest-candidates.js`).
- **No LLM calls.** The scorer is pure string matching + arithmetic. Reading
  the same inputs twice produces the same report.
- **No secrets in cron payload.** The cron body invokes `node` against a
  workspace path — no env vars, no API keys. Verified via
  `tools/secrets-guard.js --check-payload`.
- **Read-only on registry/leads.** The runner never mutates the registry,
  state, or leads files; only the underlying `source-discovery-loop.js` (which
  it invokes once per day) does that, exactly as it does on the every-30m run.

## Running it manually

```bash
# Score only (fast, no network)
node commonweave/autoresearch/score-discovery.js

# Discovery + score (calls web-search; can take 30-90s)
node commonweave/autoresearch/run-autoresearch.js

# Score only via the runner (skip the discovery step)
node commonweave/autoresearch/run-autoresearch.js --skip-discovery
```

Reports land in `commonweave/autoresearch/reports/`. Open the `.md` for the
human view, the `.json` for diffs and trend tracking.

## When to update the eval set

Add a new case to `eval-cases.json` whenever:

- Simon flags a known-missing org or connector by name.
- A regional federation ships a member directory we should be reaching.
- A connector pattern (federation / coalition / alliance map / member dir /
  community network hub) appears in a query but no lead surfaces it.

Each case needs `id`, `label`, `type`, `expected_terms`, optional
`expected_domains`, `category`, `weight`, and a `why` line explaining what the
case is testing. Keep weights modest (1–3) so a single case can't dominate the
recall score.

## Cron

The autoresearch runner is scheduled in
`C:/Users/simon/wormhole/cron.d/commonweave-autoresearch.toml`, daily at
22:20 America/Chicago. Activation depends on the wormhole loader picking up
the file — verify with the wormhole CLI before assuming it's live.
