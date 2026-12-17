"""SHOULDER-01 sensitivity (TRAINER #7811743169: ~45 % of the cycle has h > 70 deg, beyond the source range of the SC slopes):
the same generator (shoulder_coupled.py, unchanged) with the rhythm SATURATED at h = 70 deg instead of linearly extended.
e = max(0, min(h, 70) - 30). This is a sensitivity bracket of an assumption, not a physiological claim either way.
Rows keep the generator's schema; sourceCommit = last commit of THIS wrapper; assumptions say 'saturated at 70'."""
import os, sys, json, hashlib, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import shoulder_coupled as SC
_orig = SC.Side.angles
def angles_sat(self, h): return _orig(self, min(h, 70.0))
SC.Side.angles = angles_sat
if __name__ == '__main__':
    out, summary = SC.main()
    src = subprocess.run(['git', '-C', HERE, 'log', '-1', '--format=%H', '--', os.path.basename(__file__)], capture_output=True, text=True).stdout.strip()
    assert len(src) == 40 and not subprocess.run(['git', '-C', HERE, 'status', '--porcelain', '--', os.path.basename(__file__)], capture_output=True, text=True).stdout.strip()
    out['sourceCommit'] = src; out['assumptions'] = [a.replace('linear extension beyond 70 deg', 'SATURATED at h = 70 deg (sensitivity)') for a in out['assumptions']]
    priv = os.environ.get('OUT_PRIVATE', '/tmp/scpriv/shoulder01_coupled_gain1.0_sat70.json'); b = json.dumps(out, separators=(',', ':'), allow_nan=False).encode(); open(priv, 'wb').write(b)
    summary.update(variant='rhythm saturated at 70 deg', private_json_sha256=hashlib.sha256(b).hexdigest(), private_json_bytes=len(b), wrapper_commit=src)
    json.dump(summary, open(os.path.join(SC.ROOT, 'results', 'shoulder01_coupled_summary_gain1.0_sat70.json'), 'w'), indent=1, default=float)
    print({k: summary[k] for k in ('balance', 'hand_shift_mm', 'lumbar_change_deg', 'private_json_sha256')})
