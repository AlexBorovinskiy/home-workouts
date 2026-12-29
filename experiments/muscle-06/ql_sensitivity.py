"""MUSCLE-06 QL: sensitivity of the experimental bands to anchor uncertainty (synthetic only).
Motivation: two independent blind landmark series on the same player differ by a median of ~11 mm in 3D, max
~19 mm (Lead #8163094870). Question: at which anchor uncertainty do QL bands stay valid and how much do the
geometric span descriptors move? Rigid per-patch shifts in each bone's local frame (the whole patch moves together,
as a misplaced landmark would move a mask). Not a statement about the real masks or about attachment.
These are STRESS SCENARIOS, not empirical resolution bounds: an observed pair difference between two series is not
a per-patch error magnitude, and repeatability, systematic view/depth bias and true target error must be separated
before any real tolerance is set (Anatomy #8165910099).
"""
import numpy as np, ql_param as Q

def directions(keys, n_trials, seed):
    """Common random directions (and half-normal factors) per trial and patch, reused for every magnitude so that
    magnitudes are compared on the same sequence (Lead #8166908240)."""
    rng = np.random.default_rng(seed); out = []
    for _ in range(n_trials):
        D = {}
        for k in keys:
            d = rng.normal(size=3); D[k] = (d / max(np.linalg.norm(d), 1e-300), abs(rng.normal()))
        out.append(D)
    return out

def perturbed(patches, sigma_m, dirs, mode='halfnormal'):
    """mode='halfnormal': |shift| = sigma*|N(0,1)| (median 0.674 sigma, p95 1.960 sigma; Anatomy #8165910099);
    mode='fixed': |shift| == sigma exactly. dirs: one entry of directions()."""
    return {k: np.asarray(v) + dirs[k][0] * (sigma_m if mode == 'fixed' else sigma_m * dirs[k][1]) for k, v in patches.items()}

def study(binding, patches, side, sigmas_m, n_trials=20, frames=(0, 113, 120, 135, 150, 157, 270), seed=0, neighbor_tol_m=0.002, mode='halfnormal'):
    """Per magnitude: built/invalid/missing counts, span change only for bands that were BUILT in that trial and
    measured with the same ends (band_ends), explicit counts of empty samples. Stress scenarios, not bounds."""
    reg = Q.load_lead()
    base_bands, _, _ = Q.build_ql(binding, patches, side, reg)
    base = Q.span_profile(binding, patches, side, list(frames), reg, only=set(base_bands))['measured']
    dirs = directions(sorted(patches, key=str), n_trials, seed); res = {}
    for s in sigmas_m:
        valid, dspan, rel, nb, n_inv, n_miss, empty, incomplete = [], [], [], [], 0, 0, 0, 0
        for D in dirs:
            P = perturbed(patches, s, D, mode)
            bands, missing, invalid = Q.build_ql(binding, P, side, reg)
            n_inv += len(invalid); n_miss += len(missing)
            valid.append(len(bands) / max(len(bands) + len(invalid) + len(missing), 1))
            sp = Q.span_profile(binding, P, side, list(frames), reg, only=set(bands) & set(base))['measured']
            if not sp: empty += 1
            for n, v in sp.items():
                dspan.append(abs(v['rel_range_all'] - base[n]['rel_range_all']))
                rel.append(dspan[-1] / max(base[n]['rel_range_all'], 1e-12))
            ncheck = Q.neighbor_check(P, side, reg, tol_m=neighbor_tol_m, built=set(bands))   # built object, conflicts only
            nb.append(len(ncheck['problems'])); incomplete += (not ncheck['complete'])
        q = lambda a, p: float(np.percentile(a, p)) if a else None
        res[s] = dict(mode=mode, trials=n_trials, valid_fraction_mean=float(np.mean(valid)), valid_fraction_min=float(np.min(valid)),
                      invalid_bands_total=n_inv, missing_bands_total=n_miss, trials_with_empty_measurement=empty, measured_pairs=len(rel),
                      span_range_change_median=q(dspan, 50), span_range_change_p90=q(dspan, 90),
                      span_range_change_rel_median=q(rel, 50), span_range_change_rel_p90=q(rel, 90), span_range_change_rel_max=(max(rel) if rel else None),
                      neighbor_problems_mean=float(np.mean(nb)), trials_with_neighbor_problem=float(np.mean(np.array(nb) > 0)),
                      trials_neighbor_incomplete=incomplete)
    res['base_rel_range'] = {n: v['rel_range_all'] for n, v in base.items()}
    return res
