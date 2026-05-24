#!/usr/bin/env python3
"""Deterministic first-pass classifier for Commonweave recovered org rows.

This is intentionally conservative. It only fills empty tier/framework_area/model_type
when name/description/source evidence matches a small explicit rule set. No deletes.
"""
import argparse, csv, datetime as dt, json, re, sqlite3
from pathlib import Path

DB_DEFAULT = Path(r"C:/Users/simon/.openclaw/workspace/commonweave/data/commonweave_directory.db")
REPORT_DIR = Path(r"C:/Users/simon/.openclaw/workspace/commonweave/data/classification_reports")

RULES = [
    ("credit_union", r"\bcredit union\b|\bco-?operative bank\b|\bcooperative credit\b|\bmutual bank\b", "economic_democracy", "credit_union", "B"),
    ("cooperative", r"\bco-?op\b|\bcooperative\b|\bco-operative\b|\bcoop\b|cooperativa|cooperativo|cooperativ", "economic_democracy", "cooperative", "C"),
    ("mutual_aid", r"\bmutual aid\b|solidarity network|solidarity fund|community fridge|food not bombs", "universal_sufficiency", "mutual_aid", "C"),
    ("food_security", r"food bank|food pantry|community kitchen|soup kitchen|free food|alimentar|banco de alimentos", "universal_sufficiency", "food_security", "C"),
    ("farmers_market", r"local_farmersmarket|farmer market|farmers market|local farmers|fresh food|agro_empowerment", "universal_sufficiency", "food_security", "C"),
    ("human_rights_reconciliation", r"protecting human rights|promoting reconciliation|mutual respect|advancing female leaders", "democratic_sovereignty", "civic_commons", "C"),
    ("charitable_trust", r"charitable trust|community charitable trust", "democratic_sovereignty", "foundation", "C"),
    ("housing_commons", r"shared housing|cohousing|co-housing|housing co-?op|housing cooperative|housing company|community land trust|land trust|coliving|intentional community|habitat for humanity|sweat-equity homeownership|wohnungsbaugenossenschaft|wohnungsgenossenschaft|baugenossenschaft", "universal_sufficiency", "housing_commons", "C"),
    ("union", r"trade union|labor union|labour union|workers union|sindicato|sindical|federa[çc][aã]o.*trabalh|confedera[çc][aã]o", "democratic_sovereignty", "union", "B"),
    ("commons_civic", r"commons|public interest|civic tech|civil society|community foundation|community center|community centre|chitalishte|читалище|народно читалище|neighbou?rhood house|community service network", "democratic_sovereignty", "civic_commons", "C"),
    ("indigenous_commons", r"aboriginal corporation|aboriginal council|aboriginal.*community|first nations|indigenous|indígena|indigenas|quilombola|quilombolas|land council", "democratic_sovereignty", "indigenous_commons", "C"),
    ("public_benefit", r"public benevolent institution|advancing social or public welfare|advancing social welfare|purposes: other public benefit|other public benefit", "universal_sufficiency", "public_benefit", "C"),
    ("culture_commons", r"purposes: advancing culture|advancing culture|cultural association|cultural centre|cultural center|community arts|folk art|heritage society|historical society", "democratic_sovereignty", "culture_commons", "C"),
    ("education_commons", r"purposes: advancing education|advancing education|community education|adult education|literacy", "transparency_by_default", "education_commons", "C"),
    ("health_care", r"health promotion charity|purposes: advancing health|advancing health|community health|free clinic|health collective|medical cooperative", "universal_sufficiency", "care_commons", "C"),
    ("ecology", r"purposes: advancing the natural environment|advancing the natural environment|permaculture|transition town|ecovillage|eco-?village|renewable energy|solar cooperative|climate justice|watershed|conservation", "ecological_equilibrium", "ecological_commons", "C"),
    ("open_knowledge", r"open source|open data|knowledge commons|wikimedia|library|makerspace|fab lab|hackerspace", "transparency_by_default", "knowledge_commons", "C"),
    # Australia recovered charity rows. These use explicit ACNC/Wikidata purpose strings or unambiguous names.
    ("au_animal_welfare", r"purposes: animal welfare|animal welfare|wildlife rescue|animal rescue|koala|wildlife sanctuary|paws", "universal_sufficiency", "care_commons", "C"),
    ("au_emergency_rescue", r"purposes: emergency and disaster relief|emergency relief|disaster relief|rescue association|rescue squad|state emergency service|ses unit", "universal_sufficiency", "care_commons", "C"),
    ("au_aged_disability_care", r"aged care|elder care|senior citizens|senior citizen|disabilit|disabled|carer support|palliative care|hospice", "universal_sufficiency", "care_commons", "C"),
    ("au_family_youth_care", r"family support|children'?s welfare|child welfare|youth support|young people|necessitous circumstances|income support", "universal_sufficiency", "care_commons", "C"),
    ("au_neighbourhood_centre", r"neighbou?rhood centre|community centre|community hall|citizens centre|community house", "democratic_sovereignty", "civic_commons", "C"),
    ("au_rsl_veterans", r"returned services league|rsl sub branch|rsl branch|legacy club|war widows|veterans? support", "universal_sufficiency", "care_commons", "C"),
    ("au_school_education", r"school council|school association|school parents|p&c association|parents and citizens association|kindergarten|preschool", "transparency_by_default", "education_commons", "C"),
    ("au_museum_history_arts", r"museum|historical society|history group|heritage group|arts council|community arts|theatre group|choral society|music society", "democratic_sovereignty", "culture_commons", "C"),
    ("au_public_ancillary_foundation", r"public ancillary (trust|fund)|ancillary trust fund|charitable fund|charitable foundation", "democratic_sovereignty", "foundation", "C"),
    # Brazil recovered CNPJ/IPEA rows. These are explicit registry descriptors, not vibe matches.
    ("br_ipea_social_assistance", r"Areas IPEA: [^.]*Assist[eê]ncia social|Areas IPEA: [^.]*Assistencia social|CNAE primaria: (88006|87115|87204|87301)", "universal_sufficiency", "care_commons", "C"),
    ("br_ipea_education", r"Areas IPEA: [^.]*Educa[çc][aã]o e pesquisa|Areas IPEA: [^.]*Educacao e pesquisa|CNAE primaria: (85112|85139|85503|85996|85911|85121)", "transparency_by_default", "education_commons", "C"),
    ("br_ipea_health", r"Areas IPEA: [^.]*Sa[uú]de|Areas IPEA: [^.]*Saude|CNAE primaria: (86101|86909|86607|86305)", "universal_sufficiency", "care_commons", "C"),
    ("br_ipea_culture", r"Areas IPEA: [^.]*Cultura e recrea[çc][aã]o|Areas IPEA: [^.]*Cultura e recreacao|CNAE primaria: (90019|91031|91023)", "democratic_sovereignty", "culture_commons", "C"),
    ("br_ipea_rights", r"Areas IPEA: [^.]*Desenvolvimento e defesa de direitos e interesses", "democratic_sovereignty", "civic_commons", "C"),
    ("br_association", r"associa[çc][aã]o|instituto|funda[çc][aã]o|organiza[çc][aã]o n[ãa]o governamental|\bong\b|\boscip\b", "democratic_sovereignty", "civic_commons", "C"),
    ("foundation", r"\bfoundation\b|\bfundacja\b|\bfunda[çc][aã]o\b", "democratic_sovereignty", "foundation", "C"),
]
COMPILED = [(name, re.compile(pattern, re.I), area, model, tier) for name, pattern, area, model, tier in RULES]

def classify(row):
    text = " ".join(str(row.get(k) or "") for k in ("name", "description", "source", "source_file", "raw_json"))
    for rule_name, rx, area, model, tier in COMPILED:
        if rx.search(text):
            return {"rule": rule_name, "framework_area": area, "model_type": model, "tier": tier}
    return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(DB_DEFAULT))
    ap.add_argument("--limit", type=int, default=5000, help="max matching rows to update")
    ap.add_argument("--country", action="append", help="country_code filter; repeatable")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--sample", type=int, default=25)
    args = ap.parse_args()
    con = sqlite3.connect(args.db); con.row_factory = sqlite3.Row
    where = "(tier is null or tier='')"
    params = []
    if args.country:
        where += " and coalesce(country_code,country) in (%s)" % ",".join("?" for _ in args.country)
        params.extend(args.country)
    rows = con.execute(f"select rowid,* from organizations where {where} order by rowid", params).fetchall()
    matches=[]; by_rule={}; scanned=0
    for r in rows:
        scanned += 1
        d=dict(r); c=classify(d)
        if not c: continue
        matches.append((d,c)); by_rule[c['rule']] = by_rule.get(c['rule'],0)+1
        if len(matches) >= args.limit: break
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    if not args.dry_run and matches:
        with con:
            for d,c in matches:
                con.execute("update organizations set framework_area=?, model_type=?, tier=?, updated_at=? where rowid=? and (tier is null or tier='')", (c['framework_area'], c['model_type'], c['tier'], now, d['rowid']))
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime('%Y-%m-%dT%H-%M-%S')
    report = REPORT_DIR / f"classifier-pass-{stamp}.json"
    payload = {
        "generated_at": now,
        "dry_run": args.dry_run,
        "db": str(args.db),
        "country_filter": args.country or [],
        "scanned_until_limit": scanned,
        "updated_or_would_update": len(matches),
        "by_rule": by_rule,
        "sample": [
            {"id": d.get('id'), "name": d.get('name'), "country_code": d.get('country_code') or d.get('country'), "source_file": d.get('source_file'), **c}
            for d,c in matches[:args.sample]
        ]
    }
    report.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    print(f"report={report}")
if __name__ == '__main__': main()
