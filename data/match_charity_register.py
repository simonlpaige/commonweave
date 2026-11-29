"""
Place UK rows on the map by matching them to the Charity Commission register.

place_centroid_rows.py left about 11,400 UK rows off the map because their only
coordinates were the country centroid. The database has a name for them, and
no town, postcode or charity number. Most came from the register of charities
for England and Wales, so the register can say where they are.

For each active row with country_code = 'GB' and location_precision =
'country', this script looks the row's name up in the register extract:

  * The name must be the same as the registered name, ignoring only letter
    case and runs of spaces. Nothing is matched on similar wording.
  * A row is placed only when that name belongs to exactly one charity that is
    on the register today. A name shared by several registered charities
    stays off the map. So does a name found only on a charity that has been
    removed, or only on a linked charity (a fund registered under another
    charity's number, which has no address of its own), or not found at all.
  * A register entry is given to one row. If two rows match the same charity,
    or its number is already on another row, neither is placed.
  * The published map file cuts names at 80 characters, and some rows were
    rebuilt from it. So a registered name longer than that is also known by
    its first 80 characters, under the same rule.

A matched row is placed at the centroid of the postcode district of the
charity's published contact postcode (data/sources/uk_postcode_districts.json,
built from Ordnance Survey open data by build_uk_postcode_districts.py). It
gets location_precision = 'postcode_district' and geo_source =
'postcode_district_centroid'. Some entries have the postcode typed into an
address line; a line that is nothing but a postcode is read the same way.

If the charity has no usable postcode but a line of its address is a town the
database can already place (the test place_centroid_rows.py uses: at least
three other rows there with coordinates of their own), the row goes to that
town's centroid with location_precision = 'city'. A town name is not used when
more than one in twenty of its rows lie over 40 km from their own centroid,
because it is probably two towns with one name (Ashford, Newport). Otherwise
the row keeps its coordinates and stays off the map.

Every matched row records the registered charity number in registration_id,
with registration_type = 'charity_commission_ew' (the value the original
ingest in ingest_gov_registry.py wrote).

Nothing is geocoded from an organization's name, no service is called, and no
full postcode is stored or geocoded: for a small charity the contact address
is often a trustee's home. No row is deleted or merged, and no country code,
tier or description is changed.

The register covers England and Wales. Scottish and Northern Irish charities
are on other registers (OSCR, CCNI), so unmatched rows that mention a Scottish
or Northern Irish place are counted, not forced into a match.

Get the extract (Open Government Licence v3.0) from
https://register-of-charities.charitycommission.gov.uk/register/full-register-download
and keep it out of git:

    curl -L -o data/sources/ccew-register-cache/publicextract.charity.zip \\
        https://ccewuksprdoneregsadata1.blob.core.windows.net/data/json/publicextract.charity.zip

    COMMONWEAVE_DB=/path/to.db python data/match_charity_register.py --dry-run
    COMMONWEAVE_DB=/path/to.db python data/match_charity_register.py --report-dir reports/some-run
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import map_rows
import place_centroid_rows
from build_map_v2 import haversine_km
from phase1_geocode import COUNTRY_CENTROIDS

DATA_DIR = Path(__file__).resolve().parent
DEFAULT_REGISTER = DATA_DIR / 'sources' / 'ccew-register-cache' / 'publicextract.charity.zip'
DEFAULT_DISTRICTS = DATA_DIR / 'sources' / 'uk_postcode_districts.json'
REGISTER_URL = 'https://ccewuksprdoneregsadata1.blob.core.windows.net/data/json/publicextract.charity.zip'
REGISTER_PAGE = 'https://register-of-charities.charitycommission.gov.uk/register/full-register-download'
REGISTER_LICENCE = 'Open Government Licence v3.0'
REGISTRATION_TYPE = 'charity_commission_ew'
COUNTRY = 'GB'
EXPORT_NAME_LIMIT = 80  # build_map_v2.py writes name[:80]
MAX_TOWN_SPREAD_KM = 40

REGISTER_FIELDS = (
    'date_of_extract', 'registered_charity_number', 'linked_charity_number', 'charity_name',
    'charity_registration_status', 'charity_contact_address1', 'charity_contact_address2',
    'charity_contact_address3', 'charity_contact_address4', 'charity_contact_address5',
    'charity_contact_postcode', 'charity_contact_web', 'charity_activities')

# Outcomes. The first three mean the name matched exactly one registered charity.
PLACED_DISTRICT = 'placed_at_postcode_district'
PLACED_CITY = 'placed_at_city_centroid'
MATCHED_NO_LOCATION = 'matched_but_no_usable_location'
AMBIGUOUS = 'name_matches_several_registered_charities'
SHARED = 'several_rows_match_one_charity'
TAKEN = 'charity_number_already_on_another_row'
LINKED = 'name_matches_only_a_linked_charity'
REMOVED = 'name_matches_only_removed_charities'
NO_MATCH = 'no_match_in_the_register'
MATCHED = (PLACED_DISTRICT, PLACED_CITY, MATCHED_NO_LOCATION)
OUTCOMES = MATCHED + (AMBIGUOUS, SHARED, TAKEN, LINKED, REMOVED, NO_MATCH)

POSTCODE = re.compile(r'([A-Z]{1,2}[0-9][A-Z0-9]?) ?([0-9][A-Z]{2})')

# Words that suggest a row belongs on the Scottish (OSCR) or Northern Irish
# (CCNI) register. Used only to count unmatched rows, never to match or place.
SCOTLAND = re.compile(
    r'\b(scotland|scottish|glasgow|edinburgh|aberdeen|aberdeenshire|dundee|inverness|stirling|'
    r'highlands?|hebrides|hebridean|orkney|shetland|fife|lothian|ayrshire|lanarkshire|argyll|moray|'
    r'perthshire|dumfries|galloway|falkirk|paisley|renfrewshire|skye)\b|\.scot\b', re.I)
NORTHERN_IRELAND = re.compile(
    r'\b(northern ireland|belfast|ulster|londonderry|derry|antrim|armagh|fermanagh|tyrone|lisburn|'
    r'newry|craigavon|ballymena|coleraine|omagh|enniskillen)\b', re.I)


def name_key(value):
    """A name with letter case and runs of spaces ignored. Nothing else is ignored."""
    return ' '.join((value or '').split()).casefold()


def postcode_district(value):
    """'ls6 1aa' -> 'LS6'. None unless the whole value has the shape of a UK postcode."""
    found = POSTCODE.fullmatch(' '.join((value or '').upper().split()))
    return found.group(1) if found else None


def web_key(value):
    text = (value or '').strip().casefold()
    text = re.sub(r'^https?://', '', text)
    return re.sub(r'^www\.', '', text).rstrip('/')


def load_register(path):
    """The register's main table, from the published .zip or the .json inside it."""
    path = Path(path)
    if path.suffix.lower() == '.zip':
        with zipfile.ZipFile(path) as archive:
            member = next(n for n in archive.namelist() if n.lower().endswith('.json'))
            raw = archive.read(member)
    else:
        raw = path.read_bytes()
    slim = lambda record: {field: record.get(field) for field in REGISTER_FIELDS}
    return json.loads(raw.decode('utf-8-sig'), object_hook=slim)


class Register:
    """Registered names -> the charities that hold them."""

    def __init__(self, records):
        self.records = 0
        self.extract_dates = Counter()
        self.registered = defaultdict(list)      # name -> entries on the register today
        self.registered_cut = defaultdict(list)  # first 80 characters of a longer name -> the same
        self.removed = set()                     # names (whole and cut) of removed entries
        numbers = set()
        for record in records:
            self.records += 1
            self.extract_dates[(record.get('date_of_extract') or '')[:10]] += 1
            name = (record.get('charity_name') or '').strip()
            if not name:
                continue
            cut = name_key(name[:EXPORT_NAME_LIMIT]) if len(name) > EXPORT_NAME_LIMIT else None
            if record.get('charity_registration_status') == 'Registered':
                self.registered[name_key(name)].append(record)
                if cut:
                    self.registered_cut[cut].append(record)
                if not record.get('linked_charity_number'):
                    numbers.add(record['registered_charity_number'])
            else:
                self.removed.add(name_key(name))
                if cut:
                    self.removed.add(cut)
        self.registered_charities = len(numbers)

    @property
    def extract_date(self):
        return self.extract_dates.most_common(1)[0][0] if self.extract_dates else ''

    def candidates(self, name):
        key = name_key(name)
        return list(self.registered.get(key, ())) + list(self.registered_cut.get(key, ()))

    def look_up(self, name):
        """(outcome, entry). The entry is the charity's own record when exactly one charity holds the name."""
        found = self.candidates(name)
        numbers = {record['registered_charity_number'] for record in found}
        if len(numbers) > 1:
            return AMBIGUOUS, None
        if len(numbers) == 1:
            own = [record for record in found if not record.get('linked_charity_number')]
            return (None, own[0]) if own else (LINKED, None)
        return (REMOVED if name_key(name) in self.removed else NO_MATCH), None


def load_districts(path):
    table = json.loads(Path(path).read_text(encoding='utf-8'))
    return {district: (value[0], value[1]) for district, value in table['districts'].items()}


def placeable_towns(db, country, centroid, columns):
    """Towns the database can place, less any whose rows are too far apart to be one town."""
    known = place_centroid_rows.city_centroids(db, country, centroid, columns)
    points = place_centroid_rows.city_points(db, country, centroid, columns)
    def far_rows(key):
        lat, lon, _support = known[key]
        return sum(1 for a, b in points[key] if haversine_km(lat, lon, a, b) > MAX_TOWN_SPREAD_KM)
    return {key: value for key, value in known.items() if far_rows(key) * 20 <= value[2]}


def city_spellings(db, country, known):
    """How the database itself most often writes each city it can place."""
    spellings = defaultdict(Counter)
    for (city,) in db.execute(
            "SELECT city FROM organizations WHERE country_code = ? AND status = 'active' "
            "AND city IS NOT NULL AND TRIM(city) != ''", (country,)):
        key = place_centroid_rows.city_key(city)
        if key in known:
            spellings[key][' '.join(city.split())] += 1
    return {key: counts.most_common(1)[0][0] for key, counts in spellings.items()}


def locate(entry, districts, known_cities):
    """(outcome, lat, lon, district, city key, reason it could not be placed)."""
    raw = (entry.get('charity_contact_postcode') or '').strip()
    lines = [entry.get(f'charity_contact_address{n}') for n in (5, 4, 3, 2, 1)]
    district = postcode_district(raw) or next(filter(None, map(postcode_district, lines)), None)
    if district in districts:
        lat, lon = districts[district]
        return PLACED_DISTRICT, lat, lon, district, None, None
    for line in lines:  # last line first: the town is usually at the end of the address
        key = place_centroid_rows.city_key(line)
        if key and key in known_cities:
            lat, lon, _support = known_cities[key]
            return PLACED_CITY, lat, lon, None, key, None
    if not district and not raw:
        reason = 'no_postcode_published'
    elif not district:
        reason = 'postcode_not_a_uk_shape'
    else:
        reason = 'district_not_in_the_great_britain_table'
    return MATCHED_NO_LOCATION, None, None, district, None, reason


def agreement(row, entry):
    """Which other fields the row and the register entry share. A check on the match, not part of it."""
    shared = []
    described = name_key(row['description'])[:150]
    if described and name_key(entry.get('charity_activities')).startswith(described):
        shared.append('description')
    if web_key(row['website']) and web_key(row['website']) == web_key(entry.get('charity_contact_web')):
        shared.append('website')
    if shared:
        return '+'.join(shared)
    return 'neither' if described or web_key(row['website']) else 'nothing_to_compare'


def match(db, register, districts, dry_run=False):
    """Match and place. Returns (summary, decisions); writes unless dry_run."""
    columns = map_rows.table_columns(db)
    missing = {'location_precision', 'registration_id', 'registration_type'} - columns
    if missing:
        raise RuntimeError(
            f"organizations lacks {', '.join(sorted(missing))}; run data/migrations/005_recovered_schema_columns.py "
            'and data/migrations/006_registration_columns.py first')
    db.row_factory = sqlite3.Row
    centroid = COUNTRY_CENTROIDS[COUNTRY]
    known_cities = placeable_towns(db, COUNTRY, centroid, columns)
    spellings = city_spellings(db, COUNTRY, known_cities)

    rows = db.execute(
        f"""SELECT rowid AS _rowid, id, name, description, website, source, registration_id
            FROM organizations
            WHERE country_code = ? AND location_precision = 'country' AND {map_rows.active_sql(columns)}
            ORDER BY rowid""", (COUNTRY,)).fetchall()
    skipped = db.execute(
        f"""SELECT COUNT(*) FROM organizations
            WHERE country_code = ? AND location_precision = 'country' AND NOT {map_rows.active_sql(columns)}""",
        (COUNTRY,)).fetchone()[0]
    rowids = {row['_rowid'] for row in rows}
    held_elsewhere = {str(number) for number, rowid in db.execute(
        "SELECT registration_id, rowid FROM organizations WHERE registration_type = ? "
        "AND registration_id IS NOT NULL AND registration_id != ''", (REGISTRATION_TYPE,))
        if rowid not in rowids}

    decisions = []
    claims = Counter()
    for row in rows:
        outcome, entry = register.look_up(row['name'])
        decision = {'rowid': row['_rowid'], 'id': row['id'], 'name': row['name'], 'source': row['source'],
                    'outcome': outcome, 'entry': entry, 'row': row}
        if entry:
            claims[entry['registered_charity_number']] += 1
        decisions.append(decision)

    for decision in decisions:
        entry, row = decision.pop('entry'), decision.pop('row')
        if not entry:
            if decision['outcome'] == NO_MATCH:
                text = ' '.join(filter(None, (row['name'], row['description'], row['website'])))
                decision['looks_scottish'] = bool(SCOTLAND.search(text))
                decision['looks_northern_irish'] = bool(NORTHERN_IRELAND.search(text))
            elif decision['outcome'] == AMBIGUOUS:
                agreeing = {c['registered_charity_number'] for c in register.candidates(row['name'])
                            if not c.get('linked_charity_number')
                            and agreement(row, c) not in ('neither', 'nothing_to_compare')}
                decision['one_candidate_agrees'] = len(agreeing) == 1
            continue
        number = str(entry['registered_charity_number'])
        decision['charity_number'] = number
        decision['agreement'] = agreement(row, entry)
        decision['cut_name'] = name_key(entry['charity_name']) != name_key(row['name'])
        if claims[entry['registered_charity_number']] > 1:
            decision['outcome'] = SHARED
        elif number in held_elsewhere:
            decision['outcome'] = TAKEN
        else:
            (decision['outcome'], decision['lat'], decision['lon'], decision['district'],
             city, decision['not_placed_because']) = locate(entry, districts, known_cities)
            decision['city'] = spellings.get(city) if city else None

    if not dry_run:
        now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        stamp = ', updated_at = ?' if 'updated_at' in columns else ''
        extra = (now,) if stamp else ()
        for d in decisions:
            if d['outcome'] == PLACED_DISTRICT:
                db.execute(
                    f"""UPDATE organizations SET lat = ?, lon = ?, location_precision = 'postcode_district',
                               geo_source = 'postcode_district_centroid', registration_id = ?,
                               registration_type = ?{stamp}
                        WHERE rowid = ? AND location_precision = 'country'""",
                    (d['lat'], d['lon'], d['charity_number'], REGISTRATION_TYPE) + extra + (d['rowid'],))
            elif d['outcome'] == PLACED_CITY:
                db.execute(
                    f"""UPDATE organizations SET lat = ?, lon = ?, city = ?, location_precision = 'city',
                               geo_source = 'city_centroid', registration_id = ?, registration_type = ?{stamp}
                        WHERE rowid = ? AND location_precision = 'country'""",
                    (d['lat'], d['lon'], d['city'], d['charity_number'], REGISTRATION_TYPE) + extra + (d['rowid'],))
            elif d['outcome'] == MATCHED_NO_LOCATION:
                db.execute(
                    f"""UPDATE organizations SET registration_id = ?, registration_type = ?{stamp}
                        WHERE rowid = ? AND (registration_id IS NULL OR registration_id != ?)""",
                    (d['charity_number'], REGISTRATION_TYPE) + extra + (d['rowid'], d['charity_number']))
        db.commit()

    return summarize(decisions, register, skipped, dry_run), decisions


def summarize(decisions, register, skipped, dry_run):
    counts = Counter(d['outcome'] for d in decisions)
    matched = [d for d in decisions if d['outcome'] in MATCHED]
    placed = [d for d in decisions if d['outcome'] in (PLACED_DISTRICT, PLACED_CITY)]
    unmatched = [d for d in decisions if d['outcome'] == NO_MATCH]
    return {
        'country': COUNTRY,
        'register': {
            'name': 'Charity Commission for England and Wales, register of charities (publicextract.charity)',
            'page': REGISTER_PAGE,
            'url': REGISTER_URL,
            'licence': REGISTER_LICENCE,
            'date_of_extract': register.extract_date,
            'records': register.records,
            'charities_on_the_register': register.registered_charities,
        },
        'rows_considered': len(decisions),
        'rows_skipped_because_not_active': skipped,
        'matched_exactly_one_registered_charity': len(matched),
        'placed': len(placed),
        'outcomes': {outcome: counts.get(outcome, 0) for outcome in OUTCOMES},
        'left_off_the_map': len(decisions) - len(placed),
        'matched_through_a_name_cut_at_80_characters': sum(1 for d in matched if d.get('cut_name')),
        'matched_but_not_placed_because': dict(sorted(Counter(
            d['not_placed_because'] for d in matched if d.get('not_placed_because')).items())),
        'postcode_districts_used': len({d['district'] for d in placed if d.get('district')}),
        'largest_number_of_rows_in_one_postcode_district': max(Counter(
            d['district'] for d in placed if d.get('district')).values(), default=0),
        'check_on_matched_rows': dict(sorted(Counter(d['agreement'] for d in matched).items())),
        'check_explained': 'For each matched row, whether its description is the start of the register entry\'s '
                           'activities text and whether its website equals the registered one. Not used to match.',
        'no_match_rows_that_mention_a_scottish_place': sum(1 for d in unmatched if d.get('looks_scottish')),
        'no_match_rows_that_mention_a_northern_irish_place': sum(1 for d in unmatched if d.get('looks_northern_irish')),
        'several_charities_rows_where_one_candidate_agrees_on_description_or_website':
            sum(1 for d in decisions if d.get('one_candidate_agrees')),
        'no_match_by_source': dict(sorted(Counter(d['source'] or '' for d in unmatched).items())),
        'dry_run': dry_run,
    }


def write_reports(directory, summary, decisions):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    fields = {
        'placed.csv': ('id', 'charity_number', 'outcome', 'district', 'city', 'lat', 'lon', 'agreement'),
        'not_placed.csv': ('id', 'name', 'source', 'outcome', 'charity_number', 'not_placed_because',
                           'looks_scottish', 'looks_northern_irish', 'one_candidate_agrees'),
    }
    placed = (PLACED_DISTRICT, PLACED_CITY)
    for filename, columns in fields.items():
        wanted = [d for d in decisions if (d['outcome'] in placed) == (filename == 'placed.csv')]
        with open(directory / filename, 'w', encoding='utf-8', newline='') as handle:
            writer = csv.writer(handle, lineterminator='\n')
            writer.writerow(columns)
            for d in wanted:
                writer.writerow(['' if d.get(c) is None else d.get(c) for c in columns])


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--db', default=os.environ.get('COMMONWEAVE_DB'),
                    help='database to change (default: COMMONWEAVE_DB); there is no implicit default')
    ap.add_argument('--register', default=str(DEFAULT_REGISTER),
                    help='publicextract.charity.zip or .json from the Charity Commission download page')
    ap.add_argument('--districts', default=str(DEFAULT_DISTRICTS), help='postcode district centroid table')
    ap.add_argument('--dry-run', action='store_true', help='report only; write nothing to the database')
    ap.add_argument('--report-dir', help='also write summary.json, placed.csv and not_placed.csv here')
    args = ap.parse_args()
    if not args.db:
        sys.exit('Name the database: set COMMONWEAVE_DB or pass --db. Nothing was changed.')
    path = Path(args.db).resolve()
    if not path.is_file():
        sys.exit(f'Database missing: {path}. Nothing was changed.')
    for label, needed in (('Register extract', args.register), ('Postcode district table', args.districts)):
        if not Path(needed).is_file():
            sys.exit(f'{label} missing: {needed}. Nothing was changed.')

    register = Register(load_register(args.register))
    districts = load_districts(args.districts)
    db = sqlite3.connect(path.as_uri() + ('?mode=ro' if args.dry_run else '?mode=rw'), uri=True)
    try:
        summary, decisions = match(db, register, districts, dry_run=args.dry_run)
    except RuntimeError as error:
        sys.exit(f'{error}. Nothing was changed.')
    finally:
        db.close()
    summary['database'] = path.name  # the file name only: reports are committed, local paths are not
    summary['register']['file'] = Path(args.register).name
    summary['register']['file_sha256'] = sha256(args.register)
    summary['postcode_district_table'] = str(Path(args.districts).name)

    out = summary['outcomes']
    print(f"{'[DRY RUN] ' if args.dry_run else ''}{COUNTRY} rows with only a country centroid: "
          f"{summary['rows_considered']:,} (register extract of {summary['register']['date_of_extract']})")
    print(f"  name matches exactly one registered charity: {summary['matched_exactly_one_registered_charity']:,}")
    print(f"    placed at a postcode district centroid: {out[PLACED_DISTRICT]:,}")
    print(f"    placed at a city centroid:              {out[PLACED_CITY]:,}")
    print(f"    no usable location, left off the map:   {out[MATCHED_NO_LOCATION]:,}")
    print(f"  name matches several registered charities, left off: {out[AMBIGUOUS]:,}")
    print(f"  several rows match one charity, left off:            {out[SHARED]:,}")
    print(f"  charity number already on another row, left off:     {out[TAKEN]:,}")
    print(f"  name matches only a linked charity, left off:        {out[LINKED]:,}")
    print(f"  name matches only removed charities, left off:       {out[REMOVED]:,}")
    print(f"  no match in the register, left off:                  {out[NO_MATCH]:,}")
    print(f"    of which mention a Scottish place: {summary['no_match_rows_that_mention_a_scottish_place']:,}; "
          f"a Northern Irish place: {summary['no_match_rows_that_mention_a_northern_irish_place']:,}")
    print(f"  check on matched rows (description / website also agree): {summary['check_on_matched_rows']}")
    if args.report_dir:
        write_reports(args.report_dir, summary, decisions)
        print(f'  reports: {args.report_dir}')


if __name__ == '__main__':
    main()
