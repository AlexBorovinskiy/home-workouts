"""Consistency checks of structures.right.json (no anatomy is validated here - only internal logic and the textbook joint rule)."""
import json, os, unittest
from collections import deque
import build_registry as B

HERE = os.path.dirname(os.path.abspath(__file__))


def seg_path(joints, links, a, b):
    """Shortest chain of segments a->b over joints and soft links; returns the joints traversed."""
    edges = [(k, *v, True) for k, v in joints.items()] + [(k, *v, False) for k, v in links.items()]
    prev = {a: None}; dq = deque([a])
    while dq:
        x = dq.popleft()
        for name, u, v, is_joint in edges:
            for s, t in ((u, v), (v, u)):
                if s == x and t not in prev: prev[t] = (x, name, is_joint); dq.append(t)
    out = []; x = b
    while prev[x] is not None:
        x0, name, is_joint = prev[x]
        if is_joint: out.append(name)
        x = x0
    return out


class Registry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(HERE, 'structures.right.json'), encoding='utf-8') as f: cls.R = json.load(f)

    def test_file_is_current_build(self):
        self.assertEqual(self.R, json.loads(json.dumps(B.build(), ensure_ascii=False)))

    def test_owner_first_queue_complete(self):
        need = {'rectus_femoris', 'vastus_lateralis', 'vastus_medialis', 'vastus_intermedius', 'biceps_femoris', 'semitendinosus',
                'semimembranosus', 'gluteus_maximus', 'gluteus_medius', 'gluteus_minimus', 'adductor_magnus'}
        self.assertTrue(need <= {s['muscle'] for s in self.R['structures']})   # v1.4 adds neighbours; owner-first queue kept
        bf = {s['id'] for s in self.R['structures'] if s['muscle'] == 'biceps_femoris'}
        self.assertEqual(bf, {'bf_long', 'bf_short'})     # owner: long and short heads distinguishable

    def test_v14_neighbourhoods_resolve(self):
        ids = {s['id'] for s in self.R['structures']}
        for n in self.R['neighbourhoods']:
            for k in n['sources']: self.assertIn(k, self.R['sources'])
            for side in n.get('floor', {}).values():
                for x in side: self.assertIn(x, ids)
        for c in self.R['marking_criteria']:
            for k in c['sources']: self.assertIn(k, self.R['sources'])

    def test_v18_coverage_complete(self):
        cov = self.R['coverage']['items']
        for st, ref in cov.values(): self.assertIn(st, {'present', 'missing', 'not_reported', 'partial', 'trial'})
        need = set(sum(self.R['leg_checklist']['compartments'].values(), [])) - {'gastrocnemius_medial', 'gastrocnemius_lateral'}
        need |= set(self.R['deep_rotators']['muscles']) | set(self.R['foot_checklist']['dorsal'])
        self.assertTrue(need <= set(cov) | {'gastrocnemius_medial', 'gastrocnemius_lateral'}, need - set(cov))

    def test_ids_unique_refs_resolve(self):
        ids = [s['id'] for s in self.R['structures']]; self.assertEqual(len(ids), len(set(ids)))
        for s in self.R['structures']:
            for t in s['shared_tendon_with']: self.assertIn(t, ids)
            for k in s['sources'] + s.get('sources_v15', []): self.assertIn(k, self.R['sources'])
            self.assertEqual(s['side'], 'right')

    def test_joints_follow_from_route(self):
        """Joints crossed = rig joints between the first and last route segment (joint graph only). The patellofemoral joint is the
        extensor mechanism's internal articulation and is not listed as 'crossed' (textbook convention)."""
        J, L = self.R['joints'], self.R['links']
        for s in self.R['structures']:
            segs = [r['segment'] for r in s['route']]
            for seg, r in zip(segs, s['route']): self.assertIn(r['structure'], self.R['segments'][seg])
            # every consecutive route step must be a real joint or a declared soft link (e.g. patella -> leg = patellar ligament)
            for a, b in zip(segs, segs[1:]):
                if a != b:
                    self.assertTrue(any({a, b} == set(v) for v in list(J.values()) + list(L.values())) or seg_path(J, {}, a, b), (s['id'], a, b))
            got = set(seg_path(J, {}, segs[0], segs[-1])) - {'patellofemoral'}
            self.assertEqual(got, set(s['joints_crossed']), s['id'])

    def test_rule_detects_wrong_joint_claims(self):
        J = self.R['joints']
        self.assertEqual(set(seg_path(J, {}, 'femur', 'leg')), {'knee'})          # BF short head / vasti: knee only
        self.assertEqual(set(seg_path(J, {}, 'pelvis', 'femur')), {'hip'})        # AM ischiocondylar: hip only despite condyle
        self.assertEqual(set(seg_path(J, {}, 'pelvis', 'leg')), {'hip', 'knee'})

    def test_every_link_has_constraint(self):
        self.assertEqual(set(self.R['links']), set(self.R['link_constraints']))
        self.assertIn('straight', self.R['link_constraints']['patellar_ligament']['rule'])

    def test_biarticular_set(self):
        bi = {s['id'] for s in self.R['structures'] if set(s['joints_crossed']) == {'hip', 'knee'}}
        self.assertEqual(bi, {'rf_direct', 'rf_reflected', 'bf_long', 'st', 'sm', 'sartorius', 'gracilis', 'tfl'})   # v1.4: textbook biarticular neighbours (TFL via iliotibial tract)

    def test_nothing_donor_or_force(self):
        def keys(o):
            if isinstance(o, dict):
                for k, v in o.items(): yield k; yield from keys(v)
            elif isinstance(o, list):
                for v in o: yield from keys(v)
        bad = {'x', 'y', 'z', 'xyz', 'position', 'positions', 'coords', 'coordinates', 'face_ids', 'faces', 'vertices', 'force', 'pcsa'}
        self.assertFalse(bad & set(keys(self.R)))
        for s in self.R['structures']:
            st = s['status']
            self.assertEqual((st['proximal_attachment_donor'], st['distal_attachment_donor'], st['path_donor'], st['shape_source']), ('UNKNOWN',) * 4)
            self.assertEqual(st['force_calculation'], 'not_available'); self.assertEqual(st['activation_display'], 'forbidden_from_length')
            for c in s['anatomy_candidates']: self.assertEqual(c['status'], 'UNKNOWN')


if __name__ == '__main__':
    unittest.main()
