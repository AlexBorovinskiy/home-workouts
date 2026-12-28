import json, unittest, build_registry as b

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = b.build(); cls.raw, cls.v = b.vocab()
    def ids(self):
        return [j for reg in b.REGIONS.values() for _, i, _ in reg['items'] if i for j in (i if isinstance(i, list) else [i])]
    def test_vocab_ids_exist(self):
        known = {m['id'] for m in self.v['muscles']}
        self.assertEqual([i for i in self.ids() if i not in known], [])
    def test_all_upper_vocab_covered(self):
        self.assertEqual(self.r['vocabulary_gaps']['vocab_upper_not_referenced'], [])
    def test_no_duplicate_ids(self):
        ids = self.ids(); self.assertEqual(len(ids), len(set(ids)))
    def test_sources_resolve(self):
        for reg in b.REGIONS.values():
            for s in reg['src']: self.assertIn(s, b.SOURCES)
    def test_no_coordinates(self):
        txt = json.dumps(self.r, default=list)
        for bad in ('"xyz"', '"vertices"', '"mm"', 'coords'): self.assertNotIn(bad, txt)
    def test_forearm_count_matches_vocab(self):
        fa = {m['id'] for m in self.v['muscles'] if m['group'] == 'forearms'}
        got = {j for _, i, _ in b.REGIONS['forearm']['items'] for j in i}
        self.assertEqual(fa, got)

if __name__ == '__main__':
    unittest.main()
