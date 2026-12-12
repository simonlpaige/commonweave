"""Keep the editorial guide, citations and pending candidates distinct from map pins."""
import json
import sys
import unittest
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'data'))
from stage_organizations import validate


class Guide(HTMLParser):
    def __init__(self):
        super().__init__()
        self.profiles, self.targets, self.links = {}, set(), set()
        self.profile = None

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if 'id' in attrs:
            self.targets.add(attrs['id'])
        if tag == 'article':
            self.profile = attrs['id']
            self.profiles[self.profile] = set()
        if tag == 'a':
            url = attrs['href']
            if url.startswith('#'):
                self.links.add(url[1:])
            if self.profile and url.startswith('https://'):
                self.profiles[self.profile].add(url)

    def handle_endtag(self, tag):
        if tag == 'article':
            self.profile = None


class KansasCity(unittest.TestCase):
    def setUp(self):
        self.guide = Guide()
        self.guide.feed((ROOT / 'kansas-city.html').read_text(encoding='utf-8'))

    def test_static_profiles_have_sources_and_project_links_resolve(self):
        self.assertEqual(24, len(self.guide.profiles))
        self.assertTrue(all(self.guide.profiles.values()))
        self.assertFalse(self.guide.links - self.guide.targets)

    def test_new_proposals_are_sourced_pending_and_have_no_coordinates(self):
        packet = ROOT / 'data/proposals/kansas-city-2026-12-12.json'
        proposals = json.loads(packet.read_text(encoding='utf-8'))['proposals']
        validate(proposals, as_of=date(2026, 12, 12))
        self.assertEqual(11, len(proposals))
        for candidate in proposals:
            profile = candidate['proposal_id'].removeprefix('kc-20261212-')
            self.assertEqual(candidate['review']['decision'], 'pending')
            self.assertFalse({'lat', 'lon'} & candidate['changes'].keys())
            for evidence in candidate['evidence']:
                self.assertIn(evidence['url'], self.guide.profiles[profile])
