# Commonweave Autoresearch Score - 2026-05-07

Generated: 2026-05-07T22:20:30.084Z
Inputs: 407 leads, 400 queue entries

## Overall

| Dimension | Score | Notes |
|---|---|---|
| Eval recall | 1.000 | 16/16 cases recalled |
| Connector quality | 1.000 | 84.3% connector share |
| Source diversity | 1.000 | 194 distinct domains, top=en.wikipedia.org |
| Geography repair | 1.000 | non-anglo=11.4%, hybrid=82.0% |
| Legibility balance | 0.014 | dominance=99.6% |
| Rural/off-grid model value | 1.000 | rural=43.7%, connector=43.4%, visibility-risk hits=116 |
| Template coverage | 0.914 | 372/407 attributed |

## Eval recall (per case)

| Case | Category | Weight | Recalled | Hits |
|---|---|---|---|---|
| EZLN / Zapatistas | indigenous-autonomy | 3 | yes | 33 |
| Kansas City Digital Drive | digital-equity | 2 | yes | 32 |
| KC Digital Equity Coalition | digital-equity | 2 | yes | 20 |
| Rhizomatica | community-networks | 3 | yes | 24 |
| Congreso Nacional Indígena (CNI) | indigenous-autonomy | 3 | yes | 21 |
| Open Food Network regional instances | food-cooperatives | 2 | yes | 20 |
| Connector type: federations | connector | 1 | yes | 93 |
| Connector type: coalitions | connector | 1 | yes | 165 |
| Connector type: alliance maps | connector | 1 | yes | 90 |
| Connector type: member directories | connector | 1 | yes | 544 |
| Connector type: community network hubs | community-networks | 2 | yes | 153 |
| Rural broadband cooperatives / community networks | rural-offgrid-resilience | 2 | yes | 171 |
| Community solar microgrids / energy democracy | rural-offgrid-resilience | 2 | yes | 61 |
| Food sovereignty and rural resilience networks | rural-offgrid-resilience | 2 | yes | 77 |
| Rural community land trusts | rural-offgrid-resilience | 1 | yes | 22 |
| Rural disaster mutual aid / resilience hubs | rural-offgrid-resilience | 1 | yes | 20 |

Recall rate: 100.0% (weighted), 16/16 cases.

## Connector quality

```
{
  "score": 1,
  "connector_share": 0.843,
  "counts": {
    "network-connector": 171,
    "directory-source": 172,
    "candidate-org-lead": 33,
    "source-lead": 31,
    "other": 0
  },
  "queue_connector_like_count": 334,
  "total_leads": 407
}
```

## Source diversity

```
{
  "score": 1,
  "distinct_domains": 194,
  "total_leads": 407,
  "top_domain": {
    "host": "en.wikipedia.org",
    "count": 18
  },
  "dominance_ratio": 0.044
}
```

## Geography repair

```
{
  "score": 1,
  "non_anglo_share": 0.114,
  "hybrid_term_share": 0.82,
  "sampled_items": 807
}
```

## Legibility balance

```
{
  "score": 0.014,
  "available": true,
  "buckets": {
    "formal": 0,
    "informal": 1,
    "hybrid": 239,
    "unknown": 160,
    "missing": 0
  },
  "dominance_share": 0.996
}
```

## Rural/off-grid model value

```
{
  "score": 1,
  "rural_offgrid_share": 0.437,
  "rural_connector_share": 0.434,
  "visibility_risk_hits": 116,
  "sampled_items": 807,
  "guardrail": "Public-presence only; human review before mapping/promoting sensitive rural, Indigenous, land-defense, migrant, or mutual-aid groups."
}
```

## Template coverage

```
{
  "score": 0.914,
  "available": true,
  "attributed": 372,
  "total_leads": 407,
  "per_template": {
    "known-org-recovery": 0,
    "low-country-repair": 115,
    "connector-discovery": 206,
    "informal-hybrid-movement": 0,
    "digital-equity-civic-tech": 32,
    "rural-offgrid-resilience": 19
  },
  "note": null
}
```

## Notes

- This report is read-only. It does not promote anything to the directory DB.
- Recall hits include weak matches (term anywhere in title/url/snippet/raw_json). Treat per-case `hits` as evidence for review, not truth.
- Template coverage is best-effort until leads start carrying a `template_id` field.
