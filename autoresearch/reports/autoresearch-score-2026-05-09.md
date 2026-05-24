# Commonweave Autoresearch Score - 2026-05-09

Generated: 2026-05-09T22:20:29.757Z
Inputs: 421 leads, 436 queue entries

## Overall

| Dimension | Score | Notes |
|---|---|---|
| Eval recall | 1.000 | 16/16 cases recalled |
| Connector quality | 1.000 | 83.8% connector share |
| Source diversity | 1.000 | 198 distinct domains, top=en.wikipedia.org |
| Geography repair | 1.000 | non-anglo=11.2%, hybrid=82.8% |
| Legibility balance | 0.013 | dominance=99.6% |
| Rural/off-grid model value | 1.000 | rural=43.8%, connector=43.3%, visibility-risk hits=128 |
| Template coverage | 0.914 | 385/421 attributed |

## Eval recall (per case)

| Case | Category | Weight | Recalled | Hits |
|---|---|---|---|---|
| EZLN / Zapatistas | indigenous-autonomy | 3 | yes | 33 |
| Kansas City Digital Drive | digital-equity | 2 | yes | 32 |
| KC Digital Equity Coalition | digital-equity | 2 | yes | 20 |
| Rhizomatica | community-networks | 3 | yes | 24 |
| Congreso Nacional Indígena (CNI) | indigenous-autonomy | 3 | yes | 21 |
| Open Food Network regional instances | food-cooperatives | 2 | yes | 20 |
| Connector type: federations | connector | 1 | yes | 108 |
| Connector type: coalitions | connector | 1 | yes | 168 |
| Connector type: alliance maps | connector | 1 | yes | 92 |
| Connector type: member directories | connector | 1 | yes | 580 |
| Connector type: community network hubs | community-networks | 2 | yes | 169 |
| Rural broadband cooperatives / community networks | rural-offgrid-resilience | 2 | yes | 187 |
| Community solar microgrids / energy democracy | rural-offgrid-resilience | 2 | yes | 63 |
| Food sovereignty and rural resilience networks | rural-offgrid-resilience | 2 | yes | 77 |
| Rural community land trusts | rural-offgrid-resilience | 1 | yes | 24 |
| Rural disaster mutual aid / resilience hubs | rural-offgrid-resilience | 1 | yes | 20 |

Recall rate: 100.0% (weighted), 16/16 cases.

## Connector quality

```
{
  "score": 1,
  "connector_share": 0.838,
  "counts": {
    "network-connector": 177,
    "directory-source": 176,
    "candidate-org-lead": 36,
    "source-lead": 32,
    "other": 0
  },
  "queue_connector_like_count": 343,
  "total_leads": 421
}
```

## Source diversity

```
{
  "score": 1,
  "distinct_domains": 198,
  "total_leads": 421,
  "top_domain": {
    "host": "en.wikipedia.org",
    "count": 18
  },
  "dominance_ratio": 0.043
}
```

## Geography repair

```
{
  "score": 1,
  "non_anglo_share": 0.112,
  "hybrid_term_share": 0.828,
  "sampled_items": 857
}
```

## Legibility balance

```
{
  "score": 0.013,
  "available": true,
  "buckets": {
    "formal": 0,
    "informal": 1,
    "hybrid": 248,
    "unknown": 187,
    "missing": 0
  },
  "dominance_share": 0.996
}
```

## Rural/off-grid model value

```
{
  "score": 1,
  "rural_offgrid_share": 0.438,
  "rural_connector_share": 0.433,
  "visibility_risk_hits": 128,
  "sampled_items": 857,
  "guardrail": "Public-presence only; human review before mapping/promoting sensitive rural, Indigenous, land-defense, migrant, or mutual-aid groups."
}
```

## Template coverage

```
{
  "score": 0.914,
  "available": true,
  "attributed": 385,
  "total_leads": 421,
  "per_template": {
    "known-org-recovery": 0,
    "low-country-repair": 121,
    "connector-discovery": 212,
    "informal-hybrid-movement": 0,
    "digital-equity-civic-tech": 32,
    "rural-offgrid-resilience": 20
  },
  "note": null
}
```

## Notes

- This report is read-only. It does not promote anything to the directory DB.
- Recall hits include weak matches (term anywhere in title/url/snippet/raw_json). Treat per-case `hits` as evidence for review, not truth.
- Template coverage is best-effort until leads start carrying a `template_id` field.
