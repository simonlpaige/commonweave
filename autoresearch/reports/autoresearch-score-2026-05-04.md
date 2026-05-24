# Commonweave Autoresearch Score - 2026-05-04

Generated: 2026-05-04T22:20:29.468Z
Inputs: 82 leads, 83 queue entries

## Overall

| Dimension | Score | Notes |
|---|---|---|
| Eval recall | 0.759 | 11/16 cases recalled |
| Connector quality | 1.000 | 78.0% connector share |
| Source diversity | 1.000 | 35 distinct domains, top=kcdigitaldrive.org |
| Geography repair | 1.000 | non-anglo=26.1%, hybrid=75.2% |
| Legibility balance | 0.069 | dominance=97.9% |
| Rural/off-grid model value | 0.561 | rural=9.1%, connector=9.1%, visibility-risk hits=5 |
| Template coverage | 0.927 | 76/82 attributed |

## Eval recall (per case)

| Case | Category | Weight | Recalled | Hits |
|---|---|---|---|---|
| EZLN / Zapatistas | indigenous-autonomy | 3 | yes | 27 |
| Kansas City Digital Drive | digital-equity | 2 | yes | 30 |
| KC Digital Equity Coalition | digital-equity | 2 | yes | 18 |
| Rhizomatica | community-networks | 3 | yes | 22 |
| Congreso Nacional Indígena (CNI) | indigenous-autonomy | 3 | yes | 19 |
| Open Food Network regional instances | food-cooperatives | 2 | no | 0 |
| Connector type: federations | connector | 1 | no | 0 |
| Connector type: coalitions | connector | 1 | yes | 46 |
| Connector type: alliance maps | connector | 1 | yes | 12 |
| Connector type: member directories | connector | 1 | yes | 132 |
| Connector type: community network hubs | community-networks | 2 | yes | 7 |
| Rural broadband cooperatives / community networks | rural-offgrid-resilience | 2 | yes | 7 |
| Community solar microgrids / energy democracy | rural-offgrid-resilience | 2 | no | 0 |
| Food sovereignty and rural resilience networks | rural-offgrid-resilience | 2 | yes | 4 |
| Rural community land trusts | rural-offgrid-resilience | 1 | no | 0 |
| Rural disaster mutual aid / resilience hubs | rural-offgrid-resilience | 1 | no | 0 |

Recall rate: 75.9% (weighted), 11/16 cases.

## Connector quality

```
{
  "score": 1,
  "connector_share": 0.78,
  "counts": {
    "network-connector": 40,
    "directory-source": 24,
    "candidate-org-lead": 9,
    "source-lead": 9,
    "other": 0
  },
  "queue_connector_like_count": 63,
  "total_leads": 82
}
```

## Source diversity

```
{
  "score": 1,
  "distinct_domains": 35,
  "total_leads": 82,
  "top_domain": {
    "host": "kcdigitaldrive.org",
    "count": 13
  },
  "dominance_ratio": 0.159
}
```

## Geography repair

```
{
  "score": 1,
  "non_anglo_share": 0.261,
  "hybrid_term_share": 0.752,
  "sampled_items": 165
}
```

## Legibility balance

```
{
  "score": 0.069,
  "available": true,
  "buckets": {
    "formal": 0,
    "informal": 1,
    "hybrid": 47,
    "unknown": 35,
    "missing": 0
  },
  "dominance_share": 0.979
}
```

## Rural/off-grid model value

```
{
  "score": 0.561,
  "rural_offgrid_share": 0.091,
  "rural_connector_share": 0.091,
  "visibility_risk_hits": 5,
  "sampled_items": 165,
  "guardrail": "Public-presence only; human review before mapping/promoting sensitive rural, Indigenous, land-defense, migrant, or mutual-aid groups."
}
```

## Template coverage

```
{
  "score": 0.927,
  "available": true,
  "attributed": 76,
  "total_leads": 82,
  "per_template": {
    "known-org-recovery": 0,
    "low-country-repair": 8,
    "connector-discovery": 47,
    "informal-hybrid-movement": 0,
    "digital-equity-civic-tech": 21,
    "rural-offgrid-resilience": 0
  },
  "note": null
}
```

## Notes

- This report is read-only. It does not promote anything to the directory DB.
- Recall hits include weak matches (term anywhere in title/url/snippet/raw_json). Treat per-case `hits` as evidence for review, not truth.
- Template coverage is best-effort until leads start carrying a `template_id` field.
