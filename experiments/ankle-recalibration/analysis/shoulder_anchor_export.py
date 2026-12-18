"""Export the per-key arm anchors (da, du) that shoulder_coupled.main passed to cop_variant(lp, anchors) for the final balance
(Codex #7826938347 / #7827346999, schema motion01.par-b-anchor/1). The generator is NOT modified: this wrapper re-executes it
unchanged and records LP.ARM_ANCHOR at every lumbopelvic solve_frame call; the final resolve() is called with exactly the
anchors handed to cop_variant, so its last NF calls are those anchors. Proof of identity: the regenerated row must hash to
the expected SHA-256 (ROW_SHA256), otherwise nothing is written. Output is private (OUT_ANCHORS); only its SHA-256 is reported."""
import os, sys, json, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import shoulder_coupled as SC, lumbopelvic as LP
calls = []; _solve = LP.solve_frame
def solve_logged(f, theta, flex, params):
    calls.append((f['t'], [float(v) for v in LP.ARM_ANCHOR])); return _solve(f, theta, flex, params)
LP.solve_frame = solve_logged
if __name__ == '__main__':
    out, summary = SC.main(); b = json.dumps(out, separators=(',', ':'), allow_nan=False).encode(); row_sha = hashlib.sha256(b).hexdigest()
    exp = os.environ['ROW_SHA256']; assert row_sha == exp, 'regenerated row %s != expected %s: not the same run, nothing written' % (row_sha, exp)
    last = calls[-SC.NF:]; assert [t for t, _ in last] == [fr['t'] for fr in SC.RP['frames']]
    doc = dict(schema='motion01.par-b-anchor/1', generator=out['sourceCommit'], rowSha256=row_sha, units='m', axes=['anterior', 'up'],
               rows=[[t, a[0], a[1]] for t, a in last])
    ob = json.dumps(doc, separators=(',', ':'), allow_nan=False).encode(); open(os.environ['OUT_ANCHORS'], 'wb').write(ob)
    print(json.dumps(dict(rows=len(doc['rows']), anchors_sha256=hashlib.sha256(ob).hexdigest(), bytes=len(ob), row_sha256=row_sha, generator=out['sourceCommit'])))
