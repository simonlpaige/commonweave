"""
Fuzzy dedup/merge pass for the Commonweave directory.

Groups candidates by normalized name + country code. Then splits each group:

  * AUTO-MERGE tier: candidates share a location signal (same city OR
    lat/lng within ~5 km). Safe to collapse to one canonical row.
  * REVIEW tier: candidates have no matching location, or locations
    conflict. These are written to a review file for a human to inspect.
    The script will NOT auto-merge them.

Why the safeguard: "Farmers Cooperative Society" exists in thousands of
Indian villages. A name + country match is not enough to prove two rows
are the same org. Without location agreement, we could obliterate real
distinct grassroots groups. So we wait for evidence.

Soft-deletes merged rows with status='merged' and a merged_into pointer
to the canonical row. Nothing is deleted.

Both source identities survive a merge. The merged row keeps its own
source, source_id and evidence_url, and the surviving row records them in
`merged_sources` (a JSON list), so an export that only reads surviving rows
can still say where each one was also listed.

Rules that hold in every mode:

  * Only active rows are compared. A candidate or quarantined row is not a
    published identity to fold another row into.
  * A row with no id is never merged, in either direction, and is not
    given one. It is counted and left alone.
  * A row with no country code is never grouped. Its country is not
    guessed from its name or coordinates.
  * Coordinates that are only a country centroid (location_precision =
    'country') are not a location. They cannot make two rows agree, and a
    surviving row that has only such coordinates takes the merged row's
    real ones.

Options:

  --source NAME        Only groups that contain at least one row from this
                       source, and only that source's rows are merged away.
                       Use it after an ingest, so the pass resolves the new
                       rows' overlaps and leaves the rest of the directory
                       alone. Rows from other sources are preferred as the
                       surviving row, so published ids stay stable.
  --website-evidence   Also merge a row that has no location of its own into
                       the one row in its group that has the same website
                       address (host and path). Never applied when both rows
                       have locations, when the address is only the front
                       page of a shared platform, or when more than one row
                       in the group has that address.

Usage:
    python dedup_merge.py                    # full DB, apply auto-merges
    python dedup_merge.py --dry-run          # report only, no writes
    python dedup_merge.py --country IN       # scope to one country
    python dedup_merge.py --dry-run --source murmurations --website-evidence
"""
import argparse
import json
import math
import os
import sys
from datetime import datetime, timezone
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import ensure_column, get_db, normalize_name, trim_audit_path


# Max km apart for two rows to count as the same location
SAME_LOCATION_KM = 5.0

# Hosts many unrelated groups share. Sharing one proves nothing.
SHARED_HOSTS = {
    'facebook.com', 'm.facebook.com', 'fb.com', 'fb.me', 'instagram.com', 'twitter.com', 'x.com',
    'linkedin.com', 'youtube.com', 'youtu.be', 'tiktok.com', 'linktr.ee', 'sites.google.com',
    'docs.google.com', 'forms.gle', 'bit.ly', 'tinyurl.com', 'wordpress.com', 'blogspot.com',
    'wixsite.com', 'weebly.com', 'github.io', 'github.com', 'gofundme.com', 'opencollective.com',
    'meetup.com', 'eventbrite.com', 'chat.whatsapp.com', 'discord.gg', 't.me', 'wikipedia.org',
    'en.wikipedia.org', 'wikidata.org', 'nextdoor.com', 'mailchi.mp', 'medium.com', 'tumblr.com',
}


def id_is_integer(db):
    info = list(db.execute('PRAGMA table_info(organizations)'))
    return next((str(row[2] or '').upper() for row in info if row[1] == 'id'), '') == 'INTEGER'


def run_migration(db):
    ensure_column(db, 'organizations', 'merged_into', 'INTEGER' if id_is_integer(db) else 'TEXT')
    ensure_column(db, 'organizations', 'merged_sources', 'TEXT')


def _col(row, name):
    """Safe sqlite3.Row column access that returns None if column missing."""
    try:
        return row[name]
    except (IndexError, KeyError):
        return None


def has_id(row):
    value = _col(row, 'id')
    return value is not None and str(value).strip() != ''


def real_coords(row):
    """(lat, lon) when the row has coordinates that mean a location, else None."""
    lat, lon = _col(row, 'lat'), _col(row, 'lon')
    if lat is None or lon is None or _col(row, 'location_precision') == 'country':
        return None
    try:
        return float(lat), float(lon)
    except (TypeError, ValueError):
        return None


def website_key(row):
    """The row's website as host + path, or '' when it identifies nothing.

    Two rows agree only when the whole address agrees. Pages under one
    umbrella site (a network's directory, a federation's branch pages) are
    different addresses, and the bare front page of a shared platform is no
    address at all.
    """
    raw = (_col(row, 'website') or '').strip()
    if not raw:
        return ''
    if '://' not in raw:
        raw = 'https://' + raw
    try:
        parts = urlsplit(raw)
        host = (parts.hostname or '').lower()
    except ValueError:
        return ''
    if host.startswith('www.'):
        host = host[4:]
    path = parts.path.rstrip('/').lower()
    if path.endswith('.php') and parts.query:
        path += '?' + parts.query.lower()
    shared = host in SHARED_HOSTS or any(host.endswith('.' + name) for name in SHARED_HOSTS)
    if not host or (shared and not path):
        return ''
    return host + path


def score_row(row):
    """Higher score = more complete = better canonical pick."""
    fields = [
        _col(row, 'description'), _col(row, 'website'), _col(row, 'email'),
        real_coords(row), _col(row, 'framework_area'),
    ]
    filled = sum(1 for f in fields if f)
    desc_len = len(_col(row, 'description') or '')
    return filled * 10 + desc_len


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2
         + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2))
         * math.sin(dlon / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(a))


def same_location(a, b):
    """True if rows a and b share a trustworthy location signal."""
    # Lat/lng within 5 km
    ca_xy, cb_xy = real_coords(a), real_coords(b)
    if ca_xy and cb_xy:
        return haversine_km(ca_xy[0], ca_xy[1], cb_xy[0], cb_xy[1]) <= SAME_LOCATION_KM
    # Same city (non-empty)
    ca = _col(a, 'city')
    cb = _col(b, 'city')
    if ca and cb and ca.strip().lower() == cb.strip().lower():
        return True
    # Same state_province as weaker fallback
    sa = _col(a, 'state_province')
    sb = _col(b, 'state_province')
    ca_ci = (ca or '').strip().lower()
    cb_ci = (cb or '').strip().lower()
    if sa and sb and sa.strip().lower() == sb.strip().lower() and ca_ci == cb_ci:
        return True
    return False


def has_any_location(row):
    return bool(
        real_coords(row)
        or _col(row, 'city')
        or _col(row, 'state_province')
    )


def partition_by_location(group):
    """
    Split a same-name group into clusters where each cluster shares a
    location signal. Rows with NO location at all go to a separate 'no-loc'
    bucket so we never auto-merge them.
    """
    clusters = []  # each cluster is a list of rows that co-locate
    no_loc = []

    for row in group:
        if not has_any_location(row):
            no_loc.append(row)
            continue
        placed = False
        for cluster in clusters:
            if same_location(cluster[0], row):
                cluster.append(row)
                placed = True
                break
        if not placed:
            clusters.append([row])

    return clusters, no_loc


def source_identity(row):
    """What must survive about a row that is merged away."""
    identity = {'id': _col(row, 'id'), 'source': _col(row, 'source')}
    for field in ('source_id', 'evidence_url', 'name'):
        value = _col(row, field)
        if value:
            identity[field] = value
    return identity


def merge_fields(canonical, dup, c, dry_run, state=None):
    """Copy non-empty fields from dup into canonical where canonical is empty,
    and record dup's source identity on canonical. Returns the fields copied.

    `state` remembers what earlier merges in this run already gave the same
    surviving row, because `canonical` was read before any of them happened.
    It also carries the identities already folded into `dup` during this run,
    so a chain of merges does not drop one.
    """
    state = state if state is not None else {}
    seen = state.setdefault(canonical['id'], {'filled': set(), 'sources': None})
    updates = {}
    candidate_fields = (
        'website', 'email', 'description',
        'phone', 'city', 'state_province',
    )
    keys = canonical.keys()
    for field in candidate_fields:
        if field not in keys or field in seen['filled']:
            continue
        if not canonical[field] and _col(dup, field):
            updates[field] = dup[field]
    # Coordinates travel as a pair, with where they came from. A country
    # centroid on the surviving row does not count as having coordinates.
    if not real_coords(canonical) and 'lat' not in seen['filled'] and real_coords(dup):
        updates['lat'], updates['lon'] = dup['lat'], dup['lon']
        for field in ('geo_source', 'location_precision'):
            if field in keys:
                updates[field] = _col(dup, field)
    seen['filled'].update(updates)

    sources = seen['sources']
    if sources is None:
        sources = []
        if 'merged_sources' in keys and canonical['merged_sources']:
            try:
                sources = json.loads(canonical['merged_sources'])
            except ValueError:
                sources = []
        seen['sources'] = sources
    identity = source_identity(dup)
    if identity not in sources:
        sources.append(identity)
    # A row merged earlier into dup now hangs off canonical too.
    earlier_sources = (state.get(dup['id']) or {}).get('sources')
    if earlier_sources is None and _col(dup, 'merged_sources'):
        try:
            earlier_sources = json.loads(dup['merged_sources'])
        except ValueError:
            earlier_sources = []
    for earlier in earlier_sources or []:
        if earlier not in sources:
            sources.append(earlier)

    if not dry_run:
        writes = dict(updates)
        if 'merged_sources' in keys:
            writes['merged_sources'] = json.dumps(sources, ensure_ascii=False)
        if writes:
            set_clause = ', '.join(f'{k}=?' for k in writes)
            c.execute(f'UPDATE organizations SET {set_clause} WHERE id=?',
                      list(writes.values()) + [canonical['id']])
    return updates


def pick_canonical(rows, prefer_not_source=None):
    """Most complete row wins. With prefer_not_source, a row from any other
    source outranks a row from that source, so an ingest folds into what was
    already published instead of replacing its id."""
    def rank(row):
        established = 1 if prefer_not_source and _col(row, 'source') != prefer_not_source else 0
        return (established, score_row(row), str(_col(row, 'id')))
    ordered = sorted(rows, key=rank, reverse=True)
    return ordered[0], ordered[1:]


def process_country(db, cc, dry_run, merge_log, review_log, source=None, website_evidence=False, stats=None):
    if not (cc or '').strip():
        return (0, 0, 0)  # rows with no country are never grouped
    c = db.cursor()
    c.execute("SELECT * FROM organizations WHERE status = 'active' AND country_code = ?", (cc,))
    rows = c.fetchall()
    if not rows:
        return (0, 0, 0)
    stats = stats if stats is not None else {}

    # Group by (normalized_name, country_code)
    groups = {}
    for row in rows:
        if not has_id(row):
            stats['rows_without_id_skipped'] = stats.get('rows_without_id_skipped', 0) + 1
            continue
        key = (normalize_name(row['name']),
               (row['country_code'] or '').upper())
        groups.setdefault(key, []).append(row)

    merged_count = 0
    auto_groups = 0
    review_groups = 0
    merge_state = {}

    def do_merge(canonical, dup, why):
        nonlocal merged_count
        updates = merge_fields(canonical, dup, c, dry_run, merge_state)
        if not dry_run:
            c.execute(
                "UPDATE organizations "
                "SET status='merged', merged_into=? WHERE id=?",
                (canonical['id'], dup['id'])
            )
            # Rows merged into dup earlier now point at the row that survives.
            c.execute("UPDATE organizations SET merged_into=? WHERE merged_into=?",
                      (canonical['id'], dup['id']))
        merged_count += 1
        stats[f'merged_by_{why}'] = stats.get(f'merged_by_{why}', 0) + 1
        if 'lat' in updates:
            stats['merges_that_gave_the_surviving_row_coordinates'] = \
                stats.get('merges_that_gave_the_surviving_row_coordinates', 0) + 1
        stats.setdefault('merges', []).append({
            'country': cc, 'evidence': why,
            'kept_id': canonical['id'], 'kept_source': _col(canonical, 'source'),
            'merged_id': dup['id'], 'merged_source': _col(dup, 'source'),
            'copied': sorted(updates),
        })
        merge_log.append(
            f"  merge ({why}): [{cc}] '{dup['name']}' "
            f"(id={dup['id']}, source={_col(dup, 'source')}) -> '{canonical['name']}' "
            f"(id={canonical['id']}, source={_col(canonical, 'source')}) copied={sorted(updates)}"
        )

    for (norm_name, group_cc), group in groups.items():
        if len(group) < 2:
            continue
        if not norm_name:
            continue  # Don't merge blank-normalized names
        if source and not any(_col(r, 'source') == source for r in group):
            continue
        stats['groups_considered'] = stats.get('groups_considered', 0) + 1
        stats['rows_in_groups_considered'] = stats.get('rows_in_groups_considered', 0) + len(group)
        if source:
            stats['source_rows_in_groups'] = stats.get('source_rows_in_groups', 0) + \
                sum(1 for r in group if _col(r, 'source') == source)

        clusters, no_loc = partition_by_location(group)
        merged_ids = set()

        # Each multi-row cluster with shared location = auto-merge candidate
        for cluster in clusters:
            if len(cluster) < 2:
                continue
            if source and not any(_col(r, 'source') == source for r in cluster):
                continue  # co-located rows from other sources are not this pass's business
            canonical, dups = pick_canonical(cluster, prefer_not_source=source)
            if source:
                # Fold the new source's rows in; two co-located rows from other
                # sources are left as they were.
                dups = [d for d in dups if _col(d, 'source') == source]
            if not dups:
                continue
            auto_groups += 1
            for dup in dups:
                do_merge(canonical, dup, 'location')
                merged_ids.add(dup['id'])

        # Website evidence: a row with no location of its own joins the one
        # surviving row in the group that has the same website address.
        settled = set()  # surviving rows whose open question a merge answered
        if website_evidence:
            survivors = [r for r in group if r['id'] not in merged_ids]
            for row in list(no_loc):
                if row['id'] in merged_ids:
                    continue
                address = website_key(row)
                if not address:
                    continue
                matches = [r for r in survivors if r['id'] != row['id'] and r['id'] not in merged_ids
                           and website_key(r) == address]
                if len(matches) != 1:
                    continue
                other = matches[0]
                canonical, dups = pick_canonical([row, other], prefer_not_source=source)
                if source and _col(dups[0], 'source') != source:
                    continue
                do_merge(canonical, dups[0], 'website')
                merged_ids.add(dups[0]['id'])
                settled.add(canonical['id'])

        # Ambiguous groups (missing location, or multiple distinct clusters) go to review.
        # Rows merged away, and rows a merge has just settled, are not listed.
        review_members = [r for r in no_loc if r['id'] not in merged_ids and r['id'] not in settled]
        standing = [cluster_rep(cluster, merged_ids) for cluster in clusters
                    if any(r['id'] not in merged_ids for r in cluster)]
        if len(standing) > 1:
            # multiple distinct location clusters inside same name+country:
            # flag the cluster representatives for review too
            review_members.extend(standing)
        elif len(standing) == 1 and review_members:
            # One located cluster plus rows with no location: show the located
            # row too, so the reviewer sees what the others might join.
            review_members.append(standing[0])

        if len(review_members) >= 2:
            review_groups += 1
            stats['rows_left_for_review'] = stats.get('rows_left_for_review', 0) + len(review_members)
            if source:
                stats['source_rows_left_for_review'] = stats.get('source_rows_left_for_review', 0) + \
                    sum(1 for r in review_members if _col(r, 'source') == source)
            review_log.append(
                f"## [{group_cc}] name='{norm_name}' - {len(review_members)} candidates"
            )
            for r in review_members:
                loc_bits = []
                if r['city']:
                    loc_bits.append(f"city={r['city']}")
                if _col(r, 'state_province'):
                    loc_bits.append(f"state={_col(r, 'state_province')}")
                xy = real_coords(r)
                if xy:
                    loc_bits.append(f"latlng=({xy[0]:.3f},{xy[1]:.3f})")
                if not loc_bits:
                    loc_bits.append('no-location')
                review_log.append(
                    f"  - id={r['id']} source={_col(r, 'source')} name='{r['name']}' "
                    f"website={r['website'] or '-'} {' '.join(loc_bits)}"
                )
            review_log.append('')

    if not dry_run:
        db.commit()

    return auto_groups, merged_count, review_groups


def cluster_rep(cluster, merged_ids):
    """The row of a cluster that is still standing after merges."""
    for row in cluster:
        if row['id'] not in merged_ids:
            return row
    return cluster[0]


def main():
    ap = argparse.ArgumentParser(
        description='Location-aware fuzzy dedup/merge for Commonweave'
    )
    ap.add_argument('--dry-run', action='store_true',
                    help='Report only, do not write changes')
    ap.add_argument('--country', help='Limit to one country code, e.g. IN')
    ap.add_argument('--source', help='Only groups containing a row from this source')
    ap.add_argument('--website-evidence', action='store_true',
                    help='Also merge a row with no location into the one row with the same website address')
    ap.add_argument('--report', help='Also write a JSON summary to this file')
    args = ap.parse_args()

    db = get_db()
    if not args.dry_run:
        run_migration(db)

    c = db.cursor()
    c.execute("SELECT COUNT(*) FROM organizations "
              "WHERE status NOT IN ('merged', 'removed')")
    before_total = c.fetchone()[0]
    print(f'Before: {before_total:,} non-merged orgs')

    merge_log = []
    review_log = []
    stats = {}
    if args.country:
        countries = [args.country.upper()]
    elif args.source:
        c.execute("SELECT DISTINCT country_code FROM organizations "
                  "WHERE status = 'active' AND source = ?", (args.source,))
        countries = sorted(r[0] for r in c.fetchall() if r[0])
        c.execute("SELECT COUNT(*) FROM organizations WHERE status = 'active' AND source = ? "
                  "AND (country_code IS NULL OR country_code = '')", (args.source,))
        stats['source_rows_without_country_not_grouped'] = c.fetchone()[0]
    else:
        c.execute("SELECT DISTINCT country_code FROM organizations "
                  "WHERE status = 'active'")
        countries = sorted(r[0] for r in c.fetchall() if r[0])

    total_auto_groups = 0
    total_merged = 0
    total_review_groups = 0
    country_stats = []

    for cc in countries:
        auto, merged, review = process_country(
            db, cc, args.dry_run, merge_log, review_log,
            source=args.source, website_evidence=args.website_evidence, stats=stats
        )
        if merged or review:
            country_stats.append((cc, merged, review))
        total_auto_groups += auto
        total_merged += merged
        total_review_groups += review

    c.execute("SELECT COUNT(*) FROM organizations "
              "WHERE status NOT IN ('merged', 'removed')")
    after_total = c.fetchone()[0]
    db.close()

    mode = '[DRY RUN]' if args.dry_run else 'DONE'
    print(f'{mode}: {total_auto_groups} auto-merge groups, '
          f'{total_merged} rows soft-deleted, '
          f'{total_review_groups} groups queued for human review')
    print(f'After: {after_total:,} non-merged orgs (was {before_total:,})')
    for key in sorted(k for k in stats if k != 'merges'):
        print(f'  {key}: {stats[key]:,}')

    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')

    # Main audit log
    log_path = trim_audit_path('dedup')
    with open(log_path, 'w', encoding='utf-8') as f:
        f.write(f'# Dedup/Merge Audit - {today}\n\n')
        f.write(f'Mode: {"dry-run" if args.dry_run else "applied"}\n\n')
        if args.source:
            f.write(f'Scope: groups containing a row from source `{args.source}`\n\n')
        f.write('| Metric | Value |\n|---|---|\n')
        f.write(f'| Before | {before_total:,} |\n')
        f.write(f'| After  | {after_total:,} |\n')
        f.write(f'| Auto-merge groups | {total_auto_groups:,} |\n')
        f.write(f'| Rows merged | {total_merged:,} |\n')
        f.write(f'| Review-needed groups | {total_review_groups:,} |\n\n')
        f.write('Auto-merge requires same name + country + a matching '
                'location signal (city OR lat/lng within '
                f'{SAME_LOCATION_KM} km). Groups without that evidence '
                'go to the review file, not the merge stream.\n\n')
        if country_stats:
            f.write('## Per-country\n\n')
            f.write('| Country | Merged | Review |\n|---|---|---|\n')
            for cc, merged, review in sorted(
                country_stats, key=lambda x: -(x[1] + x[2])
            ):
                f.write(f'| {cc} | {merged} | {review} |\n')
            f.write('\n')
        if merge_log:
            f.write('## Merge log\n\n```\n')
            for line in merge_log:
                f.write(line + '\n')
            f.write('```\n')
    print(f'Log written: {log_path}')

    # Review file (only if there are review candidates)
    review_path = None
    if review_log:
        review_path = trim_audit_path('dedup-review')
        with open(review_path, 'w', encoding='utf-8') as f:
            f.write(f'# Dedup Review Candidates - {today}\n\n')
            f.write('These name+country groups have location conflicts or '
                    'missing locations. A human has to decide whether to '
                    'merge them. Nothing in this file has been modified in '
                    'the database.\n\n')
            for line in review_log:
                f.write(line + '\n')
        print(f'Review file: {review_path}')

    if args.report:
        summary = {
            'dry_run': args.dry_run,
            'source_scope': args.source,
            'website_evidence': args.website_evidence,
            'countries_scanned': len(countries),
            'non_merged_rows_before': before_total,
            'non_merged_rows_after': after_total,
            'auto_merge_groups': total_auto_groups,
            'rows_merged': total_merged,
            'groups_left_for_review': total_review_groups,
        }
        summary.update(stats)
        os.makedirs(os.path.dirname(os.path.abspath(args.report)), exist_ok=True)
        with open(args.report, 'w', encoding='utf-8') as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
            f.write('\n')
        print(f'Report: {args.report}')


if __name__ == '__main__':
    main()
