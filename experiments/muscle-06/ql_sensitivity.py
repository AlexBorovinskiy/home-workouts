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

def perturbed(patches, sigma_m, rng, mode='halfnormal'):
    """mode='halfnormal': |shift| ~ |N(0, sigma)| (median 0.674 sigma, p95 1.960 sigma; Anatomy #8165910099);
    mode='fixed': |shift| == sigma exactly, random direction (a stress scenario at a stated magnitude)."""
    out = {}
    for k, v in patches.items():
        d = rng.normal(size=3); d /= max(np.linalg.norm(d), 1e-300)
        out[k] = np.asarray(v) + d * (sigma_m if mode == 'fixed' else sigma_m * abs(rng.normal()))
    return out

def study(binding, patches, side, sigmas_m, n_trials=20, frames=(0, 113, 120, 135, 150, 157, 270), seed=0, neighbor_tol_m=0.002, mode='halfnormal'):
    reg = Q.load_lead(); base = Q.span_profile(binding, patches, side, list(frames), reg)
    rng = np.random.default_rng(seed); res = {}
    for s in sigmas_m:
        valid, dspan, nb, rel = [], [], [], []
        for _ in range(n_trials):
            P = perturbed(patches, s, rng, mode)
            bands, missing, invalid = Q.build_ql(binding, P, side, reg)
            valid.append(len(bands) / (len(bands) + len(invalid) + len(missing)))
            sp = Q.span_profile(binding, P, side, list(frames), reg)
            dspan += [abs(sp[n]['rel_range_all'] - base[n]['rel_range_all']) for n in sp]
            rel += [abs(sp[n]['rel_range_all'] - base[n]['rel_range_all']) / max(base[n]['rel_range_all'], 1e-12) for n in sp]
            nb.append(len(Q.neighbor_check(P, side, reg, tol_m=neighbor_tol_m)['problems']))
        res[s] = dict(valid_fraction_mean=float(np.mean(valid)), valid_fraction_min=float(np.min(valid)),
                      span_range_change_median=float(np.median(dspan)), span_range_change_p90=float(np.percentile(dspan, 90)),
                      span_range_change_rel_median=float(np.median(rel)), span_range_change_rel_p90=float(np.percentile(rel, 90)),
                      span_range_change_rel_max=float(np.max(rel)), neighbor_problems_mean=float(np.mean(nb)),
                      trials_with_neighbor_problem=float(np.mean(np.array(nb) > 0)), mode=mode)
    res['base_rel_range'] = {n: v['rel_range_all'] for n, v in base.items()}
    return res
