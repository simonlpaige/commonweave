import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'data'))

import repair_map_points as rmp


def feature(fid, lon, lat, name, tier, src='IRS_EO_BMF', cc='US', city=''):
    return {
        'type': 'Feature', 'id': fid,
        'geometry': {'type': 'Point', 'coordinates': [lon, lat]},
        'properties': {'id': fid, 'n': name, 'f': 'food', 'm': 'nonprofit',
                       't': tier, 'cc': cc, 'st': '', 'ci': city, 'src': src,
                       'rc': 'normal'},
    }


class RestoreTierTests(unittest.TestCase):
    def test_restores_the_recorded_tier_on_an_exact_match(self):
        new = [feature('rec_1', 1.0, 2.0, 'FOOD BANK', 'K31')]
        ref = [feature('org_1', 1.0, 2.0, 'Food Bank', 'C')]
        kept, restored, dropped = rmp.restore_tiers(new, ref)
        self.assertEqual(kept[0]['properties']['t'], 'C')
        self.assertEqual(restored, {'C': 1})
        self.assertEqual(dropped, [])

    def test_valid_tiers_are_left_alone(self):
        new = [feature('rec_1', 1.0, 2.0, 'Food Bank', 'B')]
        ref = [feature('org_1', 1.0, 2.0, 'Food Bank', 'C')]
        kept, restored, _ = rmp.restore_tiers(new, ref)
        self.assertEqual(kept[0]['properties']['t'], 'B')
        self.assertFalse(restored)

    def test_same_name_from_another_source_does_not_lend_its_tier(self):
        new = [feature('rec_1', 1.0, 2.0, 'Food Bank', 'K31', src='IRS_EO_BMF')]
        ref = [feature('org_1', 1.0, 2.0, 'Food Bank', 'B', src='ProPublica')]
        kept, _, dropped = rmp.restore_tiers(new, ref)
        self.assertEqual(kept, [])
        self.assertEqual(dropped[0][1], 'tier_not_in_reference')

    def test_disagreeing_reference_tiers_are_not_guessed(self):
        new = [feature('rec_1', 1.0, 2.0, 'Food Bank', 'K31')]
        ref = [feature('org_1', 1.0, 2.0, 'Food Bank', 'B'),
               feature('org_2', 1.0, 2.0, 'food bank', 'C')]
        kept, _, dropped = rmp.restore_tiers(new, ref)
        self.assertEqual(kept, [])
        self.assertEqual(dropped[0][1], 'tier_ambiguous_in_reference')

    def test_an_activity_code_is_never_read_as_a_tier(self):
        # 'C01' starts with a tier letter; with no reference it must not pass.
        new = [feature('rec_1', 1.0, 2.0, 'Env Network', 'C01')]
        kept, _, dropped = rmp.restore_tiers(new, [])
        self.assertEqual(kept, [])
        self.assertEqual(len(dropped), 1)


class UnstackCentroidTests(unittest.TestCase):
    GB = rmp.COUNTRY_CENTROIDS['GB']
    CENTROIDS = [
        {'city': 'London', 'region': 'LND', 'country': 'GB',
         'lat': 51.548, 'lon': -0.1607, 'count': 3},
        # A "city centroid" that is really the country fallback.
        {'city': 'Leeds', 'region': '', 'country': 'GB',
         'lat': GB[1], 'lon': GB[0], 'count': 6},
    ]

    def on_centroid(self, fid, city=''):
        return feature(fid, self.GB[0], self.GB[1], 'Org ' + fid, 'B',
                       src='x', cc='GB', city=city)

    def test_moves_to_a_documented_city_and_records_precision(self):
        kept, moved, dropped = rmp.unstack_centroids(
            [self.on_centroid('a', 'london')], self.CENTROIDS)
        self.assertEqual(kept[0]['geometry']['coordinates'], [-0.1607, 51.548])
        self.assertEqual(kept[0]['properties']['pr'], 'city')
        self.assertEqual(moved, {'GB': 1})
        self.assertEqual(dropped, [])

    def test_no_city_means_off_the_map(self):
        kept, _, dropped = rmp.unstack_centroids(
            [self.on_centroid('a')], self.CENTROIDS)
        self.assertEqual(kept, [])
        self.assertEqual(dropped[0][1], 'no_usable_locality')

    def test_a_city_centroid_on_the_country_centroid_is_not_a_placement(self):
        kept, _, dropped = rmp.unstack_centroids(
            [self.on_centroid('a', 'Leeds')], self.CENTROIDS)
        self.assertEqual(kept, [])
        self.assertEqual(len(dropped), 1)

    def test_points_elsewhere_are_untouched(self):
        f = feature('a', -1.5, 53.8, 'Org', 'B', cc='GB', city='Leeds')
        kept, moved, dropped = rmp.unstack_centroids([f], self.CENTROIDS)
        self.assertEqual(kept, [f])
        self.assertNotIn('pr', f['properties'])
        self.assertFalse(moved)
        self.assertEqual(dropped, [])


class PublishedMapFileTests(unittest.TestCase):
    """The shipped file must stay repaired."""

    @classmethod
    def setUpClass(cls):
        cls.features = json.loads(
            (ROOT / 'data/map/orgs.geojson').read_text(encoding='utf-8'))['features']
        cls.centroids = json.loads(
            (ROOT / 'data/map/city_centroids.json').read_text(encoding='utf-8'))['centroids']
        cls.stats = json.loads(
            (ROOT / 'data/map/stats.json').read_text(encoding='utf-8'))

    def test_no_tier_or_centroid_defects(self):
        errors, _ = rmp.find_defects(self.features, self.centroids)
        self.assertEqual(errors, [])

    def test_stats_agree_with_the_points_file(self):
        self.assertEqual(self.stats['orgs_on_map'], len(self.features))
        self.assertEqual(sum(self.stats['by_section'].values()), len(self.features))
        tiers = self.stats['by_tier']
        self.assertEqual(
            tiers['A_curated'] + tiers['B_verified'] + tiers['C_inferred'],
            len(self.features))


if __name__ == '__main__':
    unittest.main()
