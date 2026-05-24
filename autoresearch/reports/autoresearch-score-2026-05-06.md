# Commonweave Autoresearch Score - 2026-05-06

Generated: 2026-05-06T22:20:29.208Z
Inputs: 395 leads, 388 queue entries

## Overall

| Dimension | Score | Notes |
|---|---|---|
| Eval recall | 1.000 | 16/16 cases recalled |
| Connector quality | 1.000 | 84.1% connector share |
| Source diversity | 1.000 | 189 distinct domains, top=en.wikipedia.org |
| Geography repair | 1.000 | non-anglo=11.5%, hybrid=82.1% |
| Legibility balance | 0.014 | dominance=99.6% |
| Rural/off-grid model value | 1.000 | rural=43.3%, connector=42.9%, visibility-risk hits=114 |
| Template coverage | 0.916 | 362/395 attributed |

## Eval recall (per case)

| Case | Category | Weight | Recalled | Hits |
|---|---|---|---|---|
| EZLN / Zapatistas | indigenous-autonomy | 3 | yes | 31 |
| Kansas City Digital Drive | digital-equity | 2 | yes | 30 |
| KC Digital Equity Coalition | digital-equity | 2 | yes | 20 |
| Rhizomatica | community-networks | 3 | yes | 24 |
| Congreso Nacional Indígena (CNI) | indigenous-autonomy | 3 | yes | 21 |
| Open Food Network regional instances | food-cooperatives | 2 | yes | 20 |
| Connector type: federations | connector | 1 | yes | 89 |
| Connector type: coalitions | connector | 1 | yes | 159 |
| Connector type: alliance maps | connector | 1 | yes | 90 |
| Connector type: member directories | connector | 1 | yes | 530 |
| Connector type: community network hubs | community-networks | 2 | yes | 151 |
| Rural broadband cooperatives / community networks | rural-offgrid-resilience | 2 | yes | 169 |
| Community solar microgrids / energy democracy | rural-offgrid-resilience | 2 | yes | 55 |
| Food sovereignty and rural resilience networks | rural-offgrid-resilience | 2 | yes | 71 |
| Rural community land trusts | rural-offgrid-resilience | 1 | yes | 22 |
| Rural disaster mutual aid / resilience hubs | rural-offgrid-resilience | 1 | yes | 20 |

Recall rate: 100.0% (weighted), 16/16 cases.

## Connector quality

```
{
  "score": 1,
  "connector_share": 0.841,
  "counts": {
    "network-connector": 166,
    "directory-source": 166,
    "candidate-org-lead": 32,
    "source-lead": 31,
    "other": 0
  },
  "queue_connector_like_count": 323,
  "total_leads": 395
}
```

## Source diversity

```
{
  "score": 1,
  "distinct_domains": 189,
  "total_leads": 395,
  "top_domain": {
    "host": "en.wikipedia.org",
    "count": 17
  },
  "dominance_ratio": 0.043
}
```

## Geography repair

```
{
  "score": 1,
  "non_anglo_share": 0.115,
  "hybrid_term_share": 0.821,
  "sampled_items": 783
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
    "hybrid": 234,
    "unknown": 153,
    "missing": 0
  },
  "dominance_share": 0.996
}
```

## Rural/off-grid model value

```
{
  "score": 1,
  "rural_offgrid_share": 0.433,
  "rural_connector_share": 0.429,
  "visibility_risk_hits": 114,
  "sampled_items": 783,
  "guardrail": "Public-presence only; human review before mapping/promoting sensitive rural, Indigenous, land-defense, migrant, or mutual-aid groups."
}
```

## Template coverage

```
{
  "score": 0.916,
  "available": true,
  "attributed": 362,
  "total_leads": 395,
  "per_template": {
    "known-org-recovery": 0,
    "low-country-repair": 112,
    "connector-discovery": 200,
    "informal-hybrid-movement": 0,
    "digital-equity-civic-tech": 31,
    "rural-offgrid-resilience": 19
  },
  "note": null
}
```

## Notes

- This report is read-only. It does not promote anything to the directory DB.
- Recall hits include weak matches (term anywhere in title/url/snippet/raw_json). Treat per-case `hits` as evidence for review, not truth.
- Template coverage is best-effort until leads start carrying a `template_id` field.
