import collections
import json
import unittest

from expand import resources


class ExpansionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = resources()
        cls.rows = dict((block, (base, material, shape)) for block, base, material, shape in
                        (line.split('\t') for line in cls.files['saltimbocca-materials.tsv'].decode().splitlines()))

    def test_all_generated_families(self):
        counts = collections.Counter(block.split(':')[0] for block in self.rows)
        self.assertEqual(counts, {'saltimbocca_chipped_materials': 1350,
                                  'saltimbocca_chipped_coverage': 2178,
                                  'saltimbocca_chipped_reclaimed_pine': 91,
                                  'saltimbocca_chipped_windows': 20,
                                  'saltimbocca_chipped_cactus': 91,
                                  'saltimbocca_chipped_roofs': 489})
        for block, (_, _, shape) in self.rows.items():
            ns, name = block.split(':')
            self.assertIn(f'assets/{ns}/blockstates/{name}.json', self.files)
            self.assertIn(f'assets/{ns}/models/item/{name}.json', self.files)
            loot = json.loads(self.files[f'data/{ns}/loot_table/blocks/{name}.json'])['pools'][0]
            if shape == 'door':
                self.assertEqual(loot['conditions'][-1]['properties'], {'half': 'lower'})
            if shape == 'slab':
                self.assertEqual(loot['entries'][0]['functions'][0]['count'], 2)

    def test_exact_recipe_groups_and_pilot_ids(self):
        groups = self.files['saltimbocca-workbenches.txt'].decode().splitlines()
        seen = set()
        originals = {'saltimbocca_chipped_materials:offset_blue_bricks',
                     'saltimbocca_chipped_materials:knitted_tweed_wool'}
        for group in groups:
            ns, name = group.split(':')
            ids = set(json.loads(self.files[f'data/{ns}/tags/item/{name}.json'])['values'])
            self.assertFalse(ids & seen)
            seen.update(ids)
            variants = ids & self.rows.keys()
            bases = {self.rows[block][0] for block in variants}
            self.assertEqual(len(bases), 1)
            self.assertEqual(ids - variants - originals, bases)
        self.assertTrue(self.rows.keys() <= seen)
        self.assertTrue(originals <= seen)

    def test_thatch_preserves_shapes_and_stages(self):
        transitions = dict((source, (next_, previous, waxed, fresh)) for source, next_, previous, waxed, fresh in
                           (line.split('\t') for line in self.files['saltimbocca-thatch.tsv'].decode().splitlines()))
        self.assertEqual(len(transitions), 168)
        for source, (next_, previous, waxed, fresh) in transitions.items():
            for target in (next_, previous, waxed, fresh):
                if target != '-':
                    self.assertEqual(self.rows[target][2], self.rows[source][2])
            if next_ != '-':
                self.assertEqual(transitions[next_][1], source)
            if waxed != '-':
                self.assertEqual(transitions[waxed][:3], ('-', '-', '-'))
        root = 'saltimbocca_chipped_roofs:'
        self.assertEqual(transitions[root + 'antique_thatch'][0], root + 'antique_weathered_thatch')
        self.assertEqual(transitions[root + 'antique_weathered_thatch'][0], root + 'antique_drying_thatch')
