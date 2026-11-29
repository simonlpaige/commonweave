"""Rules for the 2026-11-29 data repair: schema migration, Murmurations ingest
on a text-keyed database, scoped dedup, tier restore, centroid placement and
the map export. Every test builds its own small database; none touches a real one."""
import importlib.util
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / 'data'
sys.path.insert(0, str(DATA))

import build_map_v2
import dedup_merge
import ingest_murmurations
import map_rows
import place_centroid_rows
import restore_tiers_from_export

_spec = importlib.util.spec_from_file_location('migration_005', DATA / 'migrations' / '005_recovered_schema_columns.py')
migration_005 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(migration_005)

# The shape of a database rebuilt from public exports: text ids, no pipeline columns.
RECOVERED_SCHEMA = """
CREATE TABLE organizations (
    id TEXT PRIMARY KEY, name TEXT, description TEXT, website TEXT, city TEXT,
    state_province TEXT, country TEXT, country_code TEXT, ntee_code TEXT,
    framework_area TEXT, model_type TEXT, tier TEXT, source TEXT, source_file TEXT,
    annual_revenue REAL, lat REAL, lon REAL, geo_source TEXT,
    status TEXT DEFAULT 'active', legibility TEXT DEFAULT 'unknown', raw_json TEXT,
    created_at TEXT, updated_at TEXT, risk_context TEXT DEFAULT 'normal')
"""


def recovered_db(migrated=True):
    db = sqlite3.connect(':memory:')
    db.row_factory = sqlite3.Row
    db.execute(RECOVERED_SCHEMA)
    if migrated:
        migration_005.migrate(db)
    return db


def add(db, **fields):
    fields.setdefault('status', 'active')
    db.execute(f"INSERT INTO organizations ({','.join(fields)}) VALUES ({','.join('?' for _ in fields)})",
               list(fields.values()))


def one(db, org_id):
    return db.execute('SELECT * FROM organizations WHERE id=?', (org_id,)).fetchone()


def murm_row(**over):
    row = {'name': 'Example Co-op', 'country_code': 'GB', 'state_province': '', 'city': 'Leeds',
           'lat': 53.8, 'lon': -1.55, 'website': 'https://example.coop', 'framework_area': 'cooperatives',
           'tags': 'Co-op', 'source_id': 'abc', 'evidence_url': 'https://index.example/profiles/abc',
           'source_updated_at': ''}
    row.update(over)
    return row


class MigrationTests(unittest.TestCase):
    def test_adds_missing_columns_once_and_keeps_rows(self):
        db = recovered_db(migrated=False)
        add(db, id='rec_1', name='Kept')
        added, present = migration_005.migrate(db)
        self.assertIn('source_id', added)
        self.assertIn('merged_into', added)
        self.assertEqual(present, [])
        again_added, again_present = migration_005.migrate(db)
        self.assertEqual(again_added, [])
        self.assertEqual(sorted(again_present), sorted(added))
        self.assertEqual(db.execute('SELECT COUNT(*) FROM organizations').fetchone()[0], 1)
        self.assertIsNone(one(db, 'rec_1')['source_id'])

    def test_dry_run_changes_nothing(self):
        db = recovered_db(migrated=False)
        added, _ = migration_005.migrate(db, dry_run=True)
        self.assertTrue(added)
        self.assertNotIn('source_id', map_rows.table_columns(db))


class IngestTests(unittest.TestCase):
    def test_text_keyed_database_gets_stable_ids_and_no_tier(self):
        db = recovered_db()
        inserted, updated = ingest_murmurations.upsert(db, [murm_row()])
        self.assertEqual((inserted, updated), (1, 0))
        row = db.execute("SELECT * FROM organizations WHERE source='murmurations'").fetchone()
        self.assertEqual(row['id'], ingest_murmurations.row_id('https://index.example/profiles/abc'))
        self.assertTrue(row['id'].startswith('murm_'))
        self.assertIsNone(row['tier'])
        self.assertEqual(row['source_id'], 'abc')
        self.assertEqual((inserted, updated), (1, 0))
        self.assertEqual(ingest_murmurations.upsert(db, [murm_row(website='https://new.example')]), (0, 1))
        self.assertEqual(db.execute('SELECT COUNT(*) FROM organizations').fetchone()[0], 1)

    def test_same_source_id_from_another_profile_never_renames_a_row(self):
        db = recovered_db()
        ingest_murmurations.upsert(db, [murm_row(name='First', source_id='murmurations.json',
                                                 evidence_url='https://a.example/murmurations.json')])
        counts = ingest_murmurations.upsert(db, [murm_row(name='Second', source_id='murmurations.json',
                                                          evidence_url='https://b.example/murmurations.json')])
        self.assertEqual(counts, (0, 0))
        self.assertEqual([r['name'] for r in db.execute('SELECT name FROM organizations')], ['First'])

    def test_unmigrated_database_is_refused_with_the_fix_named(self):
        db = recovered_db(migrated=False)
        before = map_rows.table_columns(db)
        with self.assertRaisesRegex(RuntimeError, '005_recovered_schema_columns'):
            ingest_murmurations.upsert(db, [murm_row()])
        self.assertEqual(map_rows.table_columns(db), before, 'a refused run must not alter the table')


class DedupTests(unittest.TestCase):
    def run_dedup(self, db, cc='GB', **options):
        merges, review, stats = [], [], {}
        result = dedup_merge.process_country(db, cc, False, merges, review, stats=stats, **options)
        return result, stats, review

    def test_merge_keeps_both_source_identities_and_the_published_id(self):
        db = recovered_db()
        add(db, id='org_1', name='Suma Wholefoods', country_code='GB', city='Elland', source='construction_coops',
            tier='B')
        add(db, id='murm_x', name='Suma Wholefoods Ltd', country_code='GB', city='Elland', lat=53.68, lon=-1.84,
            website='https://suma.coop', source='murmurations', source_id='cl9', evidence_url='https://p/cl9')
        (_, merged, _), _, _ = self.run_dedup(db, source='murmurations')
        self.assertEqual(merged, 1)
        kept, gone = one(db, 'org_1'), one(db, 'murm_x')
        self.assertEqual(kept['status'], 'active')
        self.assertEqual(kept['tier'], 'B')
        self.assertEqual((kept['lat'], kept['lon'], kept['website']), (53.68, -1.84, 'https://suma.coop'))
        self.assertEqual(json.loads(kept['merged_sources']),
                         [{'id': 'murm_x', 'source': 'murmurations', 'source_id': 'cl9',
                           'evidence_url': 'https://p/cl9', 'name': 'Suma Wholefoods Ltd'}])
        self.assertEqual((gone['status'], gone['merged_into'], gone['source'], gone['source_id']),
                         ('merged', 'org_1', 'murmurations', 'cl9'))

    def test_rows_without_an_id_or_a_country_are_left_alone(self):
        db = recovered_db()
        add(db, id=None, name='Same Name', country_code='IN', city='Pune', source='ingest_india_wikidata')
        add(db, id='murm_a', name='Same Name', country_code='IN', city='Pune', source='murmurations')
        add(db, id='rec_b', name='Other Name', country_code='', city='Leeds', source='x')
        add(db, id='murm_c', name='Other Name', country_code='', city='Leeds', source='murmurations')
        (_, merged, _), stats, _ = self.run_dedup(db, cc='IN', source='murmurations')
        self.assertEqual(merged, 0)
        self.assertEqual(stats['rows_without_id_skipped'], 1)
        self.assertEqual(self.run_dedup(db, cc='', source='murmurations')[0], (0, 0, 0))
        self.assertEqual(db.execute("SELECT COUNT(*) FROM organizations WHERE status='merged'").fetchone()[0], 0)
        self.assertEqual(db.execute('SELECT COUNT(*) FROM organizations WHERE id IS NULL').fetchone()[0], 1)

    def test_same_name_in_different_places_is_not_merged(self):
        db = recovered_db()
        add(db, id='rec_1', name='Farmers Cooperative Society', country_code='IN', city='Pune', lat=18.52, lon=73.86,
            source='x')
        add(db, id='murm_1', name='Farmers Cooperative Society', country_code='IN', city='Nagpur', lat=21.15,
            lon=79.09, source='murmurations', website='https://same.example')
        (_, merged, review_groups), _, review = self.run_dedup(db, cc='IN', source='murmurations',
                                                               website_evidence=True)
        self.assertEqual(merged, 0)
        self.assertEqual(review_groups, 1)
        self.assertIn('rec_1', '\n'.join(review))

    def test_scoped_pass_does_not_merge_two_rows_from_other_sources(self):
        db = recovered_db()
        for org_id, source in (('org_1', 'transition_network'), ('org_2', 'transition_network'),
                               ('murm_1', 'murmurations')):
            add(db, id=org_id, name='La Manivelle', country_code='CH', lat=46.52, lon=6.63, source=source)
        (_, merged, _), _, _ = self.run_dedup(db, cc='CH', source='murmurations')
        self.assertEqual(merged, 1)
        self.assertEqual({r['id'] for r in db.execute("SELECT id FROM organizations WHERE status='merged'")},
                         {'murm_1'})

    def test_country_centroid_is_not_a_location_and_is_replaced_by_real_coordinates(self):
        db = recovered_db()
        add(db, id='rec_1', name='Bath Street Housing Co-operative', country_code='GB', lat=55.38, lon=-3.44,
            location_precision='country', website='http://bathstreet.example/', source='wikidata', tier='B')
        add(db, id='murm_1', name='Bath Street Housing Co-operative', country_code='GB', lat=55.95, lon=-3.11,
            geo_source='murmurations', website='https://www.bathstreet.example', source='murmurations')
        self.assertEqual(self.run_dedup(db, source='murmurations')[0][1], 0,
                         'a centroid 70 km away must not count as a conflicting or agreeing location')
        (_, merged, _), stats, _ = self.run_dedup(db, source='murmurations', website_evidence=True)
        self.assertEqual(merged, 1)
        kept = one(db, 'rec_1')
        self.assertEqual((kept['lat'], kept['lon'], kept['geo_source'], kept['location_precision']),
                         (55.95, -3.11, 'murmurations', None))
        self.assertEqual(stats['merges_that_gave_the_surviving_row_coordinates'], 1)

    def test_website_evidence_needs_the_whole_address_and_a_single_match(self):
        row = lambda url: {'website': url}
        self.assertEqual(dedup_merge.website_key(row('http://www.Example.org/')), 'example.org')
        self.assertEqual(dedup_merge.website_key(row('https://facebook.com/')), '')
        self.assertEqual(dedup_merge.website_key(row('https://facebook.com/groups/123/')), 'facebook.com/groups/123')
        self.assertNotEqual(dedup_merge.website_key(row('https://transitie.be/merchtem')),
                            dedup_merge.website_key(row('https://transitie.be/gent')))
        db = recovered_db()
        add(db, id='rec_1', name='Wandsworth', country_code='GB', website='https://umbrella.example/a', source='x')
        add(db, id='murm_1', name='Wandsworth', country_code='GB', city='London', lat=51.45, lon=-0.19,
            website='https://umbrella.example/b', source='murmurations')
        self.assertEqual(self.run_dedup(db, source='murmurations', website_evidence=True)[0][1], 0)

    def test_chain_of_merges_points_at_the_survivor_and_keeps_every_identity(self):
        db = recovered_db()
        add(db, id='rec_1', name='Polmont Community Hub', country_code='GB', website='https://polmont.example',
            source='x')
        add(db, id='murm_a', name='Polmont Community Hub', country_code='GB', lat=55.99, lon=-3.70,
            website='https://polmont.example', source='murmurations', source_id='a')
        add(db, id='murm_b', name='polmont community hub', country_code='GB', lat=55.99, lon=-3.70,
            source='murmurations', source_id='b')
        (_, merged, _), _, _ = self.run_dedup(db, source='murmurations', website_evidence=True)
        self.assertEqual(merged, 2)
        self.assertEqual({r['merged_into'] for r in db.execute("SELECT merged_into FROM organizations WHERE status='merged'")},
                         {'rec_1'})
        self.assertEqual({s['id'] for s in json.loads(one(db, 'rec_1')['merged_sources'])}, {'murm_a', 'murm_b'})


class TierRestoreTests(unittest.TestCase):
    @staticmethod
    def feature(name, lon, lat, tier, src='IRS_EO_BMF'):
        return {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [lon, lat]},
                'properties': {'n': name, 't': tier, 'src': src}}

    def test_a_tier_is_restored_only_when_every_matching_export_feature_agrees(self):
        db = recovered_db()
        irs = dict(source='IRS_EO_BMF')
        add(db, id='a', name='Unique Org', lat=40.1234, lon=-75.4321, tier='K31', ntee_code='K31', **irs)
        add(db, id='b1', name='Chapter', lat=35.3337, lon=-97.4922, tier='K28', ntee_code='K28', **irs)
        add(db, id='b2', name='CHAPTER', lat=35.3337, lon=-97.4922, tier='K28', ntee_code='', **irs)
        add(db, id='b3', name='Chapter', lat=35.3337, lon=-97.4922, tier='K28', ntee_code='K28', **irs)
        add(db, id='c', name='Disputed', lat=10.0, lon=20.0, tier='L20', ntee_code='L20', **irs)
        add(db, id='d', name='Other Source', lat=11.0, lon=21.0, tier='L21', ntee_code='L21', **irs)
        add(db, id='e', name='Not In Export', lat=1.0, lon=2.0, tier='E32', ntee_code='E32', **irs)
        add(db, id='f', name='No Coordinates', tier='B12', ntee_code='B12', **irs)
        add(db, id='g', name='Already Tiered', lat=5.0, lon=5.0, tier='B', **irs)
        add(db, id='h', name='A Lead', lat=6.0, lon=6.0, tier='candidate', **irs)
        features = [self.feature('Unique Org', -75.4321, 40.1234, 'C'),
                    self.feature('Chapter', -97.4922, 35.3337, 'C'),
                    self.feature('Chapter', -97.4922, 35.3337, 'C'),
                    self.feature('Disputed', 20.0, 10.0, 'B'),
                    self.feature('disputed', 20.0, 10.0, 'C'),
                    self.feature('Other Source', 21.0, 11.0, 'B', src='ProPublica'),
                    self.feature('Already Tiered', 5.0, 5.0, 'C'),
                    self.feature('A Lead', 6.0, 6.0, 'B')]
        summary = restore_tiers_from_export.restore(db, features, 'test export')
        self.assertEqual((summary['restored'], summary['left_without_tier']), (4, 4))
        self.assertEqual(summary['restored_by_match'], {
            'one_export_feature_one_database_row': 1,
            'shared_key_more_database_rows_than_export_features': 3})
        self.assertEqual(one(db, 'a')['tier'], 'C')
        self.assertIn('test export; unique', one(db, 'a')['tier_source'])
        for org_id in ('b1', 'b2', 'b3'):
            self.assertEqual(one(db, org_id)['tier'], 'C', org_id)
            self.assertIn('3 database rows share them, more than the export had', one(db, org_id)['tier_source'])
        reasons = {'c': 'disagree on the tier', 'd': 'no export feature', 'e': 'no export feature',
                   'f': 'no coordinates'}
        for org_id, reason in reasons.items():
            self.assertIsNone(one(db, org_id)['tier'], org_id)
            self.assertIn('activity code', one(db, org_id)['tier_source'])
            self.assertIn(reason, one(db, org_id)['tier_source'], org_id)
        self.assertEqual(one(db, 'b2')['ntee_code'], 'K28', 'the code moves to ntee_code instead of being lost')
        self.assertEqual((one(db, 'g')['tier'], one(db, 'h')['tier']), ('B', 'candidate'))

    def test_rows_left_without_a_tier_are_reconsidered_and_a_repeat_run_is_stable(self):
        db = recovered_db()
        add(db, id='a', name='Chapter', lat=35.3337, lon=-97.4922, ntee_code='K28', source='IRS_EO_BMF',
            tier_source='no tier: column held activity code K28; several export features share this name and coordinates')
        add(db, id='b', name='Nowhere', ntee_code='E32', source='IRS_EO_BMF',
            tier_source='no tier: column held activity code E32; no coordinates to match on')
        features = [self.feature('Chapter', -97.4922, 35.3337, 'C'), self.feature('Chapter', -97.4922, 35.3337, 'C')]
        first = restore_tiers_from_export.restore(db, features, 'test export')
        self.assertEqual((first['restored'], first['left_without_tier']), (1, 1))
        self.assertEqual(one(db, 'a')['tier'], 'C')
        self.assertEqual(one(db, 'b')['tier_source'], 'no tier: column held activity code E32; no coordinates to match on')
        second = restore_tiers_from_export.restore(db, features, 'test export')
        self.assertEqual((second['restored'], second['left_without_tier']), (0, 1))

    def test_same_rule_as_the_published_file_repair(self):
        import repair_map_points
        published = {'type': 'Feature', 'id': 'rec_1',
                     'geometry': {'type': 'Point', 'coordinates': [-97.4922, 35.3337]},
                     'properties': {'id': 'rec_1', 'n': 'FOOD BANK ', 't': 'K31', 'src': 'IRS_EO_BMF'}}
        self.assertEqual(restore_tiers_from_export.match_key('FOOD BANK ', 35.3337, -97.4922, 'IRS_EO_BMF'),
                         (-97.4922, 35.3337) + repair_map_points.match_key(published)[1:])

    def test_dry_run_writes_nothing(self):
        db = recovered_db()
        add(db, id='a', name='Unique Org', lat=40.1234, lon=-75.4321, tier='K31', ntee_code='K31',
            source='IRS_EO_BMF')
        summary = restore_tiers_from_export.restore(
            db, [self.feature('Unique Org', -75.4321, 40.1234, 'C')], 'test export', dry_run=True)
        self.assertEqual(summary['restored'], 1)
        self.assertEqual(one(db, 'a')['tier'], 'K31')


class CentroidPlacementTests(unittest.TestCase):
    def test_rows_move_only_to_a_city_the_database_can_place(self):
        db = recovered_db()
        for i, (lat, lon) in enumerate([(53.79, -1.54), (53.80, -1.55), (53.81, -1.56)]):
            add(db, id=f'leeds_{i}', name=f'Leeds group {i}', country_code='GB', city='Leeds', lat=lat, lon=lon)
        add(db, id='only_one', name='Elland group', country_code='GB', city='Elland', lat=53.68, lon=-1.84)
        add(db, id='placed', name='Radical Routes', country_code='GB', city=' leeds ', lat=55.38, lon=-3.44, tier='B')
        add(db, id='thin', name='Suma', country_code='GB', city='Elland', lat=55.38, lon=-3.44, tier='B')
        add(db, id='building', name='A Society', country_code='GB', city='Burlington House', lat=55.38, lon=-3.44)
        add(db, id='nocity', name='A Charity', country_code='GB', lat=55.38, lon=-3.44, tier='B')
        add(db, id='german', name='Ein Verein', country_code='DE', lat=55.38, lon=-3.44)
        summary = place_centroid_rows.place(db, 'GB')
        self.assertEqual((summary['rows_on_centroid'], summary['placed_at_city_centroid'],
                          summary['left_off_map_country_precision']), (4, 1, 3))
        placed = one(db, 'placed')
        self.assertEqual((placed['lat'], placed['lon'], placed['location_precision'], placed['geo_source']),
                         (53.8, -1.55, 'city', 'city_centroid'))
        for org_id in ('thin', 'building', 'nocity'):
            row = one(db, org_id)
            self.assertEqual((row['lat'], row['lon'], row['location_precision']), (55.38, -3.44, 'country'), org_id)
        self.assertIsNone(one(db, 'german')['location_precision'])
        self.assertEqual(place_centroid_rows.place(db, 'GB')['placed_at_city_centroid'], 0)


class MapExportTests(unittest.TestCase):
    def setUp(self):
        self.db = recovered_db()
        add(self.db, id='rec_ok', name='On The Map', lat=51.5, lon=-0.12, tier='B', country_code='GB',
            framework_area='democratic_sovereignty', model_type='nonprofit', source='x',
            website='https://chat.whatsapp.com/invite', description='private detail')
        add(self.db, id='42', name='Numeric Id', lat=1.0, lon=2.0, tier='C', framework_area='food')
        add(self.db, id='rec_code', name='Activity Code', lat=1.0, lon=2.0, tier='K31', ntee_code='K31')
        add(self.db, id='rec_none', name='No Tier', lat=1.0, lon=2.0)
        add(self.db, id='rec_d', name='Tier D', lat=1.0, lon=2.0, tier='D')
        add(self.db, id='rec_pile', name='Centroid Only', lat=55.38, lon=-3.44, tier='B', country_code='GB',
            location_precision='country')
        add(self.db, id='rec_merged', name='Merged Away', lat=1.0, lon=2.0, tier='B', status='merged',
            merged_into='rec_ok')
        add(self.db, id='rec_q', name='Quarantined', lat=1.0, lon=2.0, tier='B', status='quarantine')
        add(self.db, id='rec_nogeo', name='No Coordinates', tier='B')
        self.columns = map_rows.table_columns(self.db)

    def test_only_tiered_located_active_rows_are_exported(self):
        points, _ = build_map_v2.build_map_points(self.db, self.columns)
        self.assertEqual({p['id'] for p in points}, {'rec_ok', 'org_42'})
        self.assertTrue(all(p['t'] in ('A', 'B', 'C') for p in points))
        ok = next(p for p in points if p['id'] == 'rec_ok')
        self.assertEqual(ok['f'], 'democracy')
        self.assertEqual(next(p for p in points if p['id'] == 'org_42')['cc'], '', 'a missing country is not guessed')
        self.assertNotIn('w', ok)
        self.assertNotIn('d', ok)

    def test_details_are_opt_in_and_invitation_links_are_never_written(self):
        points, _ = build_map_v2.build_map_points(self.db, self.columns, include_details=True)
        ok = next(p for p in points if p['id'] == 'rec_ok')
        self.assertNotIn('w', ok)
        self.assertEqual(ok['d'], 'private detail')

    def test_rows_left_off_are_counted_with_the_reason(self):
        off = build_map_v2.read_off_map_counts(self.db, self.columns)
        self.assertEqual(off['no_recorded_tier'], 2)   # the activity code and the empty tier
        self.assertEqual(off['tier_d'], 1)
        self.assertEqual(off['country_centroid_only'], 1)
        self.assertEqual(off['country_centroid_only_by_country'], {'GB': 1})

    def test_tiered_rows_without_a_location_are_listed_by_id(self):
        unplaced = build_map_v2.read_unplaced(self.db, self.columns)
        self.assertEqual(unplaced['counts'], {'no_usable_locality': 1})
        self.assertEqual(unplaced['ids'], {'no_usable_locality': ['rec_pile']})
        self.assertEqual(unplaced['by_source'], {'no_usable_locality': {'': 1}})

    def test_recorded_precision_is_written_under_the_published_key(self):
        add(self.db, id='rec_city', name='Placed', lat=53.8, lon=-1.55, tier='B', country_code='GB',
            location_precision='city')
        points, _ = build_map_v2.build_map_points(self.db, self.columns)
        placed = next(p for p in points if p['id'] == 'rec_city')
        self.assertEqual(placed['pr'], 'city')
        self.assertNotIn('location_precision', placed)
        self.assertNotIn('pr', next(p for p in points if p['id'] == 'rec_ok'))

    def test_original_schema_tier_column_is_still_read(self):
        columns = {'id', 'status', 'lat', 'lon', 'quality_tier'}
        self.assertIn("CASE quality_tier", map_rows.tier_sql(columns))
        self.assertIn("WHEN 'tier_b' THEN 'B'", map_rows.tier_sql(columns))
        self.assertEqual(map_rows.public_id(7), 'org_7')
        self.assertEqual(map_rows.public_id('rec_ab12'), 'rec_ab12')

    def test_missing_database_is_an_error_not_an_empty_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / 'nope.db'
            with self.assertRaises(FileNotFoundError):
                map_rows.resolve_db_path(str(missing))
            self.assertFalse(missing.exists())


if __name__ == '__main__':
    unittest.main()
