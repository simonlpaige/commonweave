"""Rules for placing UK rows from the Charity Commission register
(data/match_charity_register.py) and for the postcode district table it reads
(data/build_uk_postcode_districts.py). Every test builds its own small
database and its own register records; none reads a download or a real database."""
import importlib.util
import math
import sqlite3
import sys
import unittest
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / 'data'
sys.path.insert(0, str(DATA))

import build_map_v2
import build_uk_postcode_districts as districts_build
import map_rows
import match_charity_register as mcr
import repair_map_points


def load_migration(filename):
    spec = importlib.util.spec_from_file_location(filename[:3], DATA / 'migrations' / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


migration_005 = load_migration('005_recovered_schema_columns.py')
migration_006 = load_migration('006_registration_columns.py')

RECOVERED_SCHEMA = """
CREATE TABLE organizations (
    id TEXT PRIMARY KEY, name TEXT, description TEXT, website TEXT, city TEXT,
    state_province TEXT, country TEXT, country_code TEXT, ntee_code TEXT,
    framework_area TEXT, model_type TEXT, tier TEXT, source TEXT, source_file TEXT,
    annual_revenue REAL, lat REAL, lon REAL, geo_source TEXT,
    status TEXT DEFAULT 'active', legibility TEXT DEFAULT 'unknown', raw_json TEXT,
    created_at TEXT, updated_at TEXT, risk_context TEXT DEFAULT 'normal')
"""
GB_CENTROID = (55.38, -3.44)
DISTRICTS = {'LS6': (53.8201, -1.5708), 'SE1': (51.4991, -0.0915)}


def new_db(registration_columns=True):
    db = sqlite3.connect(':memory:')
    db.row_factory = sqlite3.Row
    db.execute(RECOVERED_SCHEMA)
    migration_005.migrate(db)
    if registration_columns:
        migration_006.migrate(db)
    return db


def add(db, org_id, name, **fields):
    row = {'id': org_id, 'name': name, 'country_code': 'GB', 'status': 'active', 'tier': 'B',
           'lat': GB_CENTROID[0], 'lon': GB_CENTROID[1], 'location_precision': 'country'}
    row.update(fields)
    db.execute(f"INSERT INTO organizations ({','.join(row)}) VALUES ({','.join('?' for _ in row)})",
               list(row.values()))


def one(db, org_id):
    return db.execute('SELECT * FROM organizations WHERE id=?', (org_id,)).fetchone()


def dump(db):
    return [tuple(row) for row in db.execute('SELECT * FROM organizations ORDER BY id')]


def charity(number, name, postcode='LS6 1AA', status='Registered', linked=0, address=(), **over):
    record = {'date_of_extract': '2026-11-29T00:00:00', 'registered_charity_number': number,
              'linked_charity_number': linked, 'charity_name': name, 'charity_registration_status': status,
              'charity_contact_postcode': postcode, 'charity_contact_web': None, 'charity_activities': None}
    for n in range(1, 6):
        record[f'charity_contact_address{n}'] = address[n - 1] if n <= len(address) else None
    record.update(over)
    return record


def run(db, records, dry_run=False):
    summary, decisions = mcr.match(db, mcr.Register(records), DISTRICTS, dry_run=dry_run)
    return summary, {d['id']: d for d in decisions}


def unplaced(test, db, org_id):
    row = one(db, org_id)
    test.assertEqual((row['lat'], row['lon'], row['location_precision']), GB_CENTROID + ('country',), org_id)
    return row


class MatchTests(unittest.TestCase):
    def test_a_name_held_by_one_registered_charity_is_placed_at_its_postcode_district(self):
        db = new_db()
        add(db, 'rec_1', 'HEADINGLEY  community Trust', description='Runs a hall')
        summary, decisions = run(db, [
            charity(1000001, 'Headingley Community Trust', postcode='ls6 1aa',
                    address=('1 Example Street', 'LEEDS')),
            charity(1000002, 'Another Trust', postcode='SE1 7PB')])
        row = one(db, 'rec_1')
        self.assertEqual((row['lat'], row['lon']), DISTRICTS['LS6'])
        self.assertEqual((row['location_precision'], row['geo_source']),
                         ('postcode_district', 'postcode_district_centroid'))
        self.assertEqual((row['registration_id'], row['registration_type']), ('1000001', 'charity_commission_ew'))
        self.assertEqual(decisions['rec_1']['district'], 'LS6')
        self.assertEqual((summary['placed'], summary['outcomes'][mcr.PLACED_DISTRICT]), (1, 1))
        self.assertEqual(summary['register']['date_of_extract'], '2026-11-29')
        stored = ' '.join(str(value) for value in tuple(row)).upper()
        self.assertNotIn('1AA', stored, 'the full postcode is never stored')
        self.assertNotIn('EXAMPLE STREET', stored, 'nor is the street address')
        self.assertEqual((row['tier'], row['description'], row['city']), ('B', 'Runs a hall', None))

    def test_a_name_held_by_several_registered_charities_stays_off_the_map(self):
        db = new_db()
        add(db, 'rec_1', 'Friends of the Park')
        before = dump(db)
        summary, decisions = run(db, [charity(1000001, 'Friends of the Park'),
                                      charity(1000002, 'FRIENDS OF THE PARK', postcode='SE1 7PB')])
        self.assertEqual(dump(db), before)
        self.assertEqual(decisions['rec_1']['outcome'], mcr.AMBIGUOUS)
        self.assertEqual((summary['placed'], summary['outcomes'][mcr.AMBIGUOUS]), (0, 1))

    def test_a_name_that_is_not_on_the_register_stays_off_the_map(self):
        db = new_db()
        add(db, 'rec_none', 'West Granton Housing Co-operative', description='Housing in Edinburgh')
        add(db, 'rec_near', 'Headingley Community Trust Ltd')
        add(db, 'rec_gone', 'Closed Charity')
        add(db, 'rec_fund', 'Hospital Patients Welfare Fund')
        before = dump(db)
        summary, decisions = run(db, [
            charity(1000001, 'Headingley Community Trust'),
            charity(1000002, 'Closed Charity', status='Removed'),
            charity(1000003, 'Hospital Charity'),
            charity(1000003, 'Hospital Patients Welfare Fund', linked=4, postcode=None)])
        self.assertEqual(dump(db), before)
        self.assertEqual({org_id: d['outcome'] for org_id, d in decisions.items()},
                         {'rec_none': mcr.NO_MATCH, 'rec_near': mcr.NO_MATCH,
                          'rec_gone': mcr.REMOVED, 'rec_fund': mcr.LINKED})
        self.assertEqual(summary['placed'], 0)
        self.assertEqual(summary['left_off_the_map'], 4)
        self.assertEqual(summary['no_match_rows_that_mention_a_scottish_place'], 1)
        self.assertEqual(summary['no_match_rows_that_mention_a_northern_irish_place'], 0)

    def test_dry_run_writes_nothing_and_reports_the_same_counts(self):
        db = new_db()
        add(db, 'rec_1', 'Headingley Community Trust')
        add(db, 'rec_2', 'No Postcode Trust')
        before = dump(db)
        records = [charity(1000001, 'Headingley Community Trust'), charity(1000002, 'No Postcode Trust', postcode=None)]
        rehearsal, _ = run(db, records, dry_run=True)
        self.assertEqual(dump(db), before)
        self.assertTrue(rehearsal['dry_run'])
        self.assertEqual((rehearsal['placed'], rehearsal['outcomes'][mcr.MATCHED_NO_LOCATION]), (1, 1))
        real, _ = run(db, records)
        self.assertEqual(real['outcomes'], rehearsal['outcomes'])
        self.assertNotEqual(dump(db), before)

    def test_a_register_entry_is_given_to_one_row_only(self):
        db = new_db()
        add(db, 'rec_a', 'Twice Listed Trust')
        add(db, 'rec_b', 'TWICE LISTED TRUST')
        add(db, 'rec_c', 'Already Recorded Trust')
        add(db, 'rec_held', 'Already Recorded Trust (Leeds office)', lat=53.8, lon=-1.55, location_precision=None,
            registration_id='1000002', registration_type='charity_commission_ew')
        before = dump(db)
        _, decisions = run(db, [charity(1000001, 'Twice Listed Trust'), charity(1000002, 'Already Recorded Trust')])
        self.assertEqual(dump(db), before)
        self.assertEqual([decisions[i]['outcome'] for i in ('rec_a', 'rec_b', 'rec_c')],
                         [mcr.SHARED, mcr.SHARED, mcr.TAKEN])

    def test_a_charity_and_its_own_linked_fund_of_the_same_name_are_one_charity(self):
        db = new_db()
        add(db, 'rec_1', 'Parish Hall Charity')
        run(db, [charity(1000001, 'Parish Hall Charity'),
                 charity(1000001, 'Parish Hall Charity', linked=1, postcode=None)])
        self.assertEqual(one(db, 'rec_1')['registration_id'], '1000001')
        self.assertEqual(one(db, 'rec_1')['location_precision'], 'postcode_district')

    def test_a_name_cut_at_80_characters_matches_only_one_longer_registered_name(self):
        long_name = 'ROYAL SOCIETY FOR THE PREVENTION OF CRUELTY TO ANIMALS STOURBRIDGE AND DISTRICT BRANCH'
        other = 'THE EXAMPLE ASSOCIATION FOR THE ADVANCEMENT OF COMMUNITY EDUCATION IN THE NORTH RIDING OF YORKSHIRE'
        db = new_db()
        add(db, 'rec_cut', long_name[:80].strip())
        add(db, 'rec_two', other[:80])
        _, decisions = run(db, [charity(1000001, long_name),
                                charity(1000002, other), charity(1000003, other[:80] + ' AND DISTRICT')])
        self.assertEqual(one(db, 'rec_cut')['registration_id'], '1000001')
        self.assertTrue(decisions['rec_cut']['cut_name'])
        self.assertEqual(decisions['rec_two']['outcome'], mcr.AMBIGUOUS)
        unplaced(self, db, 'rec_two')

    def test_only_active_gb_rows_on_the_country_centroid_are_considered(self):
        db = new_db()
        add(db, 'rec_de', 'Same Name', country_code='DE')
        add(db, 'rec_merged', 'Same Name', status='merged', merged_into='rec_x')
        add(db, 'rec_located', 'Same Name', lat=51.5, lon=-0.12, location_precision=None)
        before = dump(db)
        summary, decisions = run(db, [charity(1000001, 'Same Name')])
        self.assertEqual(dump(db), before)
        self.assertEqual(decisions, {})
        self.assertEqual((summary['rows_considered'], summary['rows_skipped_because_not_active']), (0, 1))

    def test_database_without_the_registration_columns_is_refused_with_the_fix_named(self):
        db = new_db(registration_columns=False)
        add(db, 'rec_1', 'Headingley Community Trust')
        before = dump(db)
        with self.assertRaisesRegex(RuntimeError, '006_registration_columns'):
            run(db, [charity(1000001, 'Headingley Community Trust')])
        self.assertEqual(dump(db), before)
        self.assertNotIn('registration_id', map_rows.table_columns(db))

    def test_agreement_is_reported_and_never_decides_a_match(self):
        db = new_db()
        add(db, 'rec_1', 'Headingley Community Trust', description='Something else entirely',
            website='https://other.example')
        summary, decisions = run(db, [charity(1000001, 'Headingley Community Trust',
                                              charity_activities='Runs a hall', charity_contact_web='hall.example')])
        self.assertEqual(decisions['rec_1']['agreement'], 'neither')
        self.assertEqual(one(db, 'rec_1')['location_precision'], 'postcode_district')
        self.assertEqual(summary['check_on_matched_rows'], {'neither': 1})


class LocationTests(unittest.TestCase):
    def setUp(self):
        self.db = new_db()
        for i, (lat, lon) in enumerate([(53.79, -1.54), (53.80, -1.55), (53.81, -1.56)]):
            add(self.db, f'leeds_{i}', f'Leeds group {i}', city='Leeds', lat=lat, lon=lon, location_precision=None)
        # One name, two towns: Ashford in Kent and Ashford in Surrey.
        for i, (lat, lon) in enumerate([(51.15, 0.87), (51.14, 0.88), (51.43, -0.46)]):
            add(self.db, f'ashford_{i}', f'Ashford group {i}', city='Ashford', lat=lat, lon=lon,
                location_precision=None)

    def test_postcode_shapes(self):
        for raw, district in (('LS6 1AA', 'LS6'), ('ls61aa', 'LS6'), (' SW1A  2AA ', 'SW1A'), ('M1 1AE', 'M1'),
                              ('E11AA', 'E1'), ('EC1V 9BD', 'EC1V')):
            self.assertEqual(mcr.postcode_district(raw), district, raw)
        for raw in ('', None, 'Cumbria', 'LONDON', 'LS6', 'LS6 1A', '12345', 'LS6 1AA UK'):
            self.assertIsNone(mcr.postcode_district(raw), raw)

    def test_a_postcode_typed_into_an_address_line_is_read(self):
        add(self.db, 'rec_1', 'Misfiled Postcode Trust')
        run(self.db, [charity(1000001, 'Misfiled Postcode Trust', postcode='Essex',
                              address=('1 Example Road', 'BARKING', None, 'se1 7pb'))])
        row = one(self.db, 'rec_1')
        self.assertEqual((row['lat'], row['lon'], row['location_precision']), DISTRICTS['SE1'] + ('postcode_district',))

    def test_without_a_postcode_a_town_the_database_can_place_is_used(self):
        add(self.db, 'rec_1', 'No Postcode Trust')
        _, decisions = run(self.db, [charity(1000001, 'No Postcode Trust', postcode=None,
                                             address=('C/O 72', 'Redwood Way', 'Yeadon', 'LEEDS'))])
        row = one(self.db, 'rec_1')
        self.assertEqual((row['lat'], row['lon'], row['location_precision'], row['geo_source'], row['city']),
                         (53.8, -1.55, 'city', 'city_centroid', 'Leeds'))
        self.assertEqual(row['registration_id'], '1000001')
        self.assertEqual(decisions['rec_1']['outcome'], mcr.PLACED_CITY)

    def test_a_match_with_no_usable_location_keeps_its_number_and_stays_off_the_map(self):
        add(self.db, 'rec_bt', 'Bangor Trust')
        add(self.db, 'rec_none', 'Nowhere Trust')
        add(self.db, 'rec_two_towns', 'Ashford Trust')
        summary, decisions = run(self.db, [
            charity(1000001, 'Bangor Trust', postcode='BT19 1GU', address=('13 Example Lane', 'BANGOR')),
            charity(1000002, 'Nowhere Trust', postcode=None),
            charity(1000003, 'Ashford Trust', postcode='Kent', address=('1 High Street', 'Ashford'))])
        for org_id, number, reason in (('rec_bt', '1000001', 'district_not_in_the_great_britain_table'),
                                       ('rec_none', '1000002', 'no_postcode_published'),
                                       ('rec_two_towns', '1000003', 'postcode_not_a_uk_shape')):
            row = unplaced(self, self.db, org_id)
            self.assertEqual((row['registration_id'], row['registration_type']), (number, 'charity_commission_ew'))
            self.assertEqual(decisions[org_id]['not_placed_because'], reason)
        self.assertEqual((summary['matched_exactly_one_registered_charity'], summary['placed']), (3, 0))
        stamped = one(self.db, 'rec_bt')['updated_at']
        again, _ = run(self.db, [charity(1000001, 'Bangor Trust', postcode='BT19 1GU')])
        self.assertEqual(again['outcomes'][mcr.MATCHED_NO_LOCATION], 1, 'a second run still finds the row')
        self.assertEqual(one(self.db, 'rec_bt')['updated_at'], stamped, 'and has nothing new to write')


class DistrictTableTests(unittest.TestCase):
    def test_grid_conversion_matches_the_ordnance_survey_worked_example(self):
        # "A Guide to Coordinate Systems in Great Britain", worked example for the
        # National Grid: E 651409.903, N 313177.270 is 52d39'27.2531"N 1d43'4.5177"E on Airy 1830.
        lat, lon = districts_build.grid_to_airy(651409.903, 313177.270)
        self.assertAlmostEqual(math.degrees(lat), 52 + 39 / 60 + 27.2531 / 3600, places=6)
        self.assertAlmostEqual(math.degrees(lon), 1 + 43 / 60 + 4.5177 / 3600, places=6)
        # The same point in ETRS89 (the guide's OSTN example) is 52d39'28.8282"N 1d42'57.8663"E.
        # The Helmert transformation is documented as good to about 5 m, so allow 0.0001 degrees.
        wgs_lat, wgs_lon = districts_build.grid_to_wgs84(651409.903, 313177.270)
        self.assertAlmostEqual(wgs_lat, 52 + 39 / 60 + 28.8282 / 3600, delta=0.0001)
        self.assertAlmostEqual(wgs_lon, 1 + 42 / 60 + 57.8663 / 3600, delta=0.0001)

    def test_a_district_centroid_is_the_mean_of_its_located_postcodes(self):
        rows = [('LS6 1AA', '10', '428000', '436000'), ('LS6 2ZZ', '10', '428200', '436400'),
                ('LS6 9XX', '90', '0', '0'),            # no coordinates: ignored
                ('SW1A2AA', '10', '530047', '179951')]
        table = districts_build.district_centroids(rows)
        self.assertEqual(sorted(table), ['LS6', 'SW1A'])
        self.assertEqual(table['LS6'][2], 2)
        expected = districts_build.grid_to_wgs84(428100, 436200)
        self.assertEqual(table['LS6'][:2], (round(expected[0], 4), round(expected[1], 4)))
        self.assertAlmostEqual(table['SW1A'][0], 51.5034, delta=0.002)   # Downing Street
        self.assertAlmostEqual(table['SW1A'][1], -0.1276, delta=0.002)

    def test_the_committed_table_names_its_source_and_licence(self):
        import json
        table = json.loads(mcr.DEFAULT_DISTRICTS.read_text(encoding='utf-8'))
        self.assertEqual(table['licence'], 'Open Government Licence v3.0')
        self.assertTrue(any('Ordnance Survey' in line for line in table['attribution']))
        self.assertEqual(table['district_count'], len(table['districts']))
        lat, lon, units = table['districts']['SW1A']
        self.assertTrue(51.49 < lat < 51.52 and -0.15 < lon < -0.11 and units > 0)
        self.assertFalse(any(d.startswith('BT') for d in table['districts']), 'Great Britain only')


class MapTests(unittest.TestCase):
    def test_a_district_placed_row_is_exported_with_its_precision(self):
        db = new_db()
        add(db, 'rec_1', 'Headingley Community Trust', framework_area='food')
        add(db, 'rec_2', 'Nowhere Trust', framework_area='food')
        run(db, [charity(1000001, 'Headingley Community Trust'), charity(1000002, 'Nowhere Trust', postcode=None)])
        points, _ = build_map_v2.build_map_points(db, map_rows.table_columns(db))
        self.assertEqual([(p['id'], p['la'], p['lo'], p['pr']) for p in points],
                         [('rec_1',) + DISTRICTS['LS6'] + ('postcode_district',)])
        self.assertNotIn('registration_id', points[0])

    def test_crowded_coordinates_are_counted_apart_from_recorded_centroids(self):
        on_centroid = [{'la': 51.4991, 'lo': -0.0915, 'pr': 'postcode_district'} for _ in range(60)]
        unexplained = [{'la': 46.82, 'lo': 8.23} for _ in range(51)]
        shared = build_map_v2.coordinate_sharing(on_centroid + unexplained)
        self.assertEqual(shared['coordinates_shared_by_more_than_50'], 2)
        self.assertEqual(shared['coordinates_with_more_than_50_points_not_recorded_as_a_centroid'], 1)
        self.assertEqual(shared['points_by_precision'], {'not_recorded': 51, 'postcode_district': 60})

    def test_the_map_check_accepts_a_crowded_postcode_district_centroid(self):
        feature = lambda i, lon, lat: {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [lon, lat]},
                                       'properties': {'id': f'rec_{i}', 't': 'B', 'cc': 'GB'}}
        features = [feature(i, -0.0915, 51.4991) for i in range(60)]
        _, warnings = repair_map_points.find_defects(features, [])
        self.assertEqual(len(warnings), 1)
        errors, warnings = repair_map_points.find_defects(features, [], {(-0.0915, 51.4991)})
        self.assertEqual((errors, warnings), ([], []))
        self.assertIn((-0.0915, 51.4991), repair_map_points.load_district_centroids())


class MigrationTests(unittest.TestCase):
    def test_adds_the_two_columns_once_and_keeps_rows(self):
        db = new_db(registration_columns=False)
        add(db, 'rec_1', 'Kept')
        self.assertEqual(migration_006.migrate(db, dry_run=True)[0], ['registration_id', 'registration_type'])
        self.assertNotIn('registration_id', map_rows.table_columns(db))
        self.assertEqual(migration_006.migrate(db), (['registration_id', 'registration_type'], []))
        self.assertEqual(migration_006.migrate(db), ([], ['registration_id', 'registration_type']))
        self.assertEqual(db.execute('SELECT COUNT(*) FROM organizations').fetchone()[0], 1)
        self.assertIsNone(one(db, 'rec_1')['registration_id'])


if __name__ == '__main__':
    unittest.main()
