"""ROADMAP-02 exercise 1 (heel raise) in the 1-DOF sandbox — SYNTHETIC proof-of-mechanism only.

Question: can a single Hill-type plantarflexor, driven only by excitation u(t) in [0,1], produce a full heel-raise cycle
(rise -> hold -> controlled lowering -> heel down) in which the motion FOLLOWS from the muscle force, with energy bookkeeping
that closes, a concentric rise and an eccentric lowering, and negative controls that fail as they must?

Model (sagittal, SI). Both feet lumped; the body above the ankle stays vertical and translates vertically (balance over the
forefoot is ASSUMED, not modelled). The foot (massless) rotates about the MTP line by phi (heel-rise angle, phi >= 0: the heel
cannot go below the floor - unilateral contact, enforced as a constraint). Ankle height above MTP: y = l_f sin(phi + beta).
Plantarflexor moment arm r about the ankle (constant), rigid tendon: fibre length l_m = l_opt0 - r phi (shortens on rising).
Lagrange:  m y'^2 phi'' + m y' y'' phi'^2 = r F - m g y' - c phi'     (y' = dy/dphi)
Hill force F = Fmax [a f_l f_v + f_pe] and activation dynamics from ankle_sandbox.py (same generic shapes, not data).
Every number in SYN_HR is SYNTHETIC (round, labelled), not donor, literature or physiological; no conclusion about a real calf.

Control: excitation = feed-forward from inverse dynamics of a smooth reference + PD feedback, clipped to [0,1]. The muscle can
only pull; lowering is produced by LESS activation than gravity requires, so the fibre lengthens under load (eccentric).
"""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from ankle_sandbox import f_l, f_v, f_pe

SYN_HR = dict(status='SYNTHETIC ONLY - not donor, literature or physiological values',
              m=60.0, g=9.81, l_f=0.15, beta=0.10, r=0.05, Fmax=4000.0, l_opt0=0.06, v_max=0.6, tau=0.04, c=0.0,
              fl_width=0.45, pe_k=4.0, pe_strain0=0.6,
              phi_top=0.35, t_rise=1.2, t_hold=1.0, t_lower=1.8, Kp=2.0, Kd=0.3,
              floor_hold_frac=0.8, settle_deg=0.05)   # terminal contact policy (QA #7817880938): in the last settle_deg of the lowering and after it,
                                                     # command = floor_hold_frac x the static floor-release activation (no PD push)


def geom(P, phi):
    s = phi + P['beta']; return P['l_f'] * (np.sin(s) - np.sin(P['beta'])), P['l_f'] * np.cos(s), -P['l_f'] * np.sin(s)


def force(P, phi, phid, a):
    x = (P['l_opt0'] - P['r'] * phi) / P['l_opt0']; v = np.clip(-P['r'] * phid / P['v_max'], -1, 1)
    return P['Fmax'] * (a * f_l(x, P['fl_width']) * f_v(v) + f_pe(x, P['pe_k'], P['pe_strain0'])), x, v


def quintic(t, T, A, B):
    s = np.clip(t / T, 0, 1); p = 10 * s**3 - 15 * s**4 + 6 * s**5
    dp = (30 * s**2 - 60 * s**3 + 30 * s**4) / T; ddp = (60 * s - 180 * s**2 + 120 * s**3) / T**2
    return A + (B - A) * p, (B - A) * dp, (B - A) * ddp


def reference(P, t):
    t1, t2 = P['t_rise'], P['t_rise'] + P['t_hold']
    if t < t1: return quintic(t, t1, 0.0, P['phi_top'])
    if t < t2: return P['phi_top'], 0.0, 0.0
    return quintic(t - t2, P['t_lower'], P['phi_top'], 0.0)


def a_required(P, phi, phid, phidd):
    """Activation that makes the muscle produce the inverse-dynamics force of (phi, phi', phi'') (None if impossible)."""
    y, y1, y2 = geom(P, phi); F = (P['m'] * (y1**2 * phidd + y1 * y2 * phid**2) + P['m'] * P['g'] * y1 + P['c'] * phid) / P['r']
    _, x, v = force(P, phi, phid, 0.0); act = P['Fmax'] * f_l(x, P['fl_width']) * f_v(v)
    return (F - P['Fmax'] * f_pe(x, P['pe_k'], P['pe_strain0'])) / act, F


def a_floor(P):
    """activation at which the muscle moment equals the gravity moment with the heel on the floor (release threshold)."""
    return a_required(P, 0.0, 0.0, 0.0)[0]


def controller(P, t, s, feedforward=True, fb=True):
    phi, phid, a = s; pr, vr, ar = reference(P, t); u = 0.0
    if feedforward and P.get('floor_hold_frac') is not None and t > P['t_rise'] + P['t_hold'] and (pr <= np.radians(P['settle_deg']) or phi <= 0.0):
        return float(np.clip(P['floor_hold_frac'] * a_floor(P), 0.0, 1.0))   # heel down: stay below release, no PD push
    if feedforward:
        h = 1e-3; a0, _ = a_required(P, pr, vr, ar); p2, v2, c2 = reference(P, t + h); a1, _ = a_required(P, p2, v2, c2)
        u = a0 + P['tau'] * (a1 - a0) / h                   # invert first-order activation dynamics
    if fb: u += P['Kp'] * (pr - phi) + P['Kd'] * (vr - phid)
    return float(np.clip(u, 0.0, 1.0))


def rhs(P, s, u):
    phi, phid, a = s; y, y1, y2 = geom(P, phi); F, _, _ = force(P, phi, phid, a)
    phidd = (P['r'] * F - P['m'] * P['g'] * y1 - P['c'] * phid - P['m'] * y1 * y2 * phid**2) / (P['m'] * y1**2)
    if phi <= 0.0 and phidd < 0.0 and phid <= 0.0: phidd = 0.0      # heel on the floor: unilateral constraint holds it
    return np.array([phid, phidd, (u - a) / P['tau']])


def simulate(P=SYN_HR, dt=5e-4, T=None, **ctl):
    T = T or P['t_rise'] + P['t_hold'] + P['t_lower'] + 0.5; s = np.array([0.0, 0.0, 0.0]); rows = []
    for i in range(int(round(T / dt)) + 1):
        t = i * dt; u = controller(P, t, s, **ctl); F, x, v = force(P, s[0], s[1], s[2])
        rows.append((t, s[0], s[1], s[2], u, F, x, v, reference(P, t)[0]))
        k1 = rhs(P, s, u); k2 = rhs(P, s + dt / 2 * k1, u); k3 = rhs(P, s + dt / 2 * k2, u); k4 = rhs(P, s + dt * k3, u)
        s = s + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
        if s[0] < 0.0: s[0] = 0.0; s[1] = max(s[1], 0.0)            # perfectly inelastic heel contact
    return np.array(rows)


def analyse(P, R):
    t, phi, phid, a, u, F, x, v, ref = R.T; y = geom(P, phi)[0]
    P_m = P['r'] * F * phid                                            # muscle power on the joint (W)
    E = P['m'] * P['g'] * y + 0.5 * P['m'] * (geom(P, phi)[1] * phid) ** 2
    W = np.concatenate([[0], np.cumsum(0.5 * (P_m[1:] + P_m[:-1]) * np.diff(t))])
    t1, t2, t3 = P['t_rise'], P['t_rise'] + P['t_hold'], P['t_rise'] + P['t_hold'] + P['t_lower']
    hold = (t > t1 + 0.2) & (t < t2); lower = (t > t2 + 0.1) & (t < t3 - 0.1); rise = (t > 0.1) & (t < t1 - 0.1)
    up = phi > 1e-6; rise = rise & up                                  # concentric is judged once the heel has left the floor
    t3_ = P['t_rise'] + P['t_hold'] + P['t_lower']; after = t >= t3_ - 0.5
    first_ret = next((i for i in range(1, len(t)) if after[i] and phi[i] == 0.0 and phi[i - 1] > 0.0), None)
    y1_0 = geom(P, 0.0)[1]; react = P['m'] * P['g'] * y1_0 - P['r'] * F          # generalized floor reaction moment (N m) when the heel is down
    tail = slice(first_ret, None) if first_ret is not None else slice(0, 0)
    contact = dict(first_return_t_s=float(t[first_ret]) if first_ret is not None else None,
                   sustained_after_return=bool(first_ret is not None and (phi[tail] == 0.0).all()),
                   relifts_after_return=int(np.sum(np.diff((phi[tail] > 0).astype(int)) == 1)) if first_ret is not None else None,
                   landing_speed_deg_s=float(np.degrees(abs(phid[first_ret - 1]))) if first_ret is not None else None,
                   min_floor_reaction_Nm=float(react[tail][phi[tail] == 0.0].min()) if first_ret is not None else None)
    return dict(terminal_contact=contact, liftoff_t_s=float(t[np.argmax(up)]) if up.any() else None, max_track_err_deg=float(np.degrees(np.abs(phi - ref).max())), peak_phi_deg=float(np.degrees(phi.max())),
                heel_rise_mm=float(1000 * y.max()), hold_drift_deg=float(np.degrees(np.ptp(phi[hold]))) if hold.any() else None,
                rise_concentric=bool((v[rise] < 0).all()), lower_eccentric=bool((v[lower] > 0).all()),
                muscle_work_rise_J=float(W[np.searchsorted(t, t1)]), muscle_work_lower_J=float(W[np.searchsorted(t, t3)] - W[np.searchsorted(t, t2)]),
                energy_closure_J=float(np.abs((W - W[0]) - (E - E[0]) - np.concatenate([[0], np.cumsum(0.5 * ((P['c'] * phid**2)[1:] + (P['c'] * phid**2)[:-1]) * np.diff(t))]))[up | (t < t1)].max()),
                u_saturated_frac=float(np.mean((u <= 0) | (u >= 1))), peak_force_N=float(F.max()), final_phi_deg=float(np.degrees(phi[-1])),
                min_fibre_x=float(x.min()), a_max=float(a.max()))


def tests():
    P = dict(SYN_HR); o = {}
    # 1 static closed form: at the top, required activation from the closed form equals the simulated hold activation
    a_top, F_top = a_required(P, P['phi_top'], 0.0, 0.0); R = simulate(P); A = analyse(P, R)
    hold = (R[:, 0] > P['t_rise'] + 0.6) & (R[:, 0] < P['t_rise'] + P['t_hold'])
    o['static_hold_activation_matches_closed_form'] = bool(abs(R[hold, 3].mean() - a_top) < 0.01)
    o['static_force_closed_form'] = bool(abs(F_top - P['m'] * P['g'] * geom(P, P['phi_top'])[1] / P['r']) < 1e-9)
    # 2 tracking and cycle
    o['tracks_reference_within_1deg'] = A['max_track_err_deg'] < 1.0
    o['heel_returns_to_floor'] = abs(A['final_phi_deg']) < 0.05          # angle metric (kept separate from contact)
    tc = [analyse(P, simulate(P, dt=d))['terminal_contact'] for d in (1e-3, 5e-4, 2.5e-4)]
    o['terminal_contact_sustained_nonneg_reaction_all_dt'] = all(c['sustained_after_return'] and c['min_floor_reaction_Nm'] >= 0 for c in tc)
    o['terminal_return_time_converges'] = abs(tc[1]['first_return_t_s'] - tc[2]['first_return_t_s']) <= abs(tc[0]['first_return_t_s'] - tc[1]['first_return_t_s']) + 1e-12
    o['neg_old_policy_relifts'] = analyse(dict(P, floor_hold_frac=None), simulate(dict(P, floor_hold_frac=None)))['terminal_contact']['relifts_after_return'] > 0
    o['rise_concentric_lower_eccentric'] = A['rise_concentric'] and A['lower_eccentric']
    o['work_positive_rise_negative_lower'] = A['muscle_work_rise_J'] > 0 > A['muscle_work_lower_J']
    # 3 energy bookkeeping (c = 0): muscle work = mechanical energy change while the heel is up; refinement shrinks the residual
    R2 = simulate(P, dt=2.5e-4); A2 = analyse(P, R2)
    o['energy_closes'] = A['energy_closure_J'] < 1e-3 and A2['energy_closure_J'] < A['energy_closure_J']
    # 4 causality / negative controls
    Z = simulate(P, feedforward=False, fb=False); o['neg_zero_excitation_heel_stays_down'] = bool(np.abs(Z[:, 1]).max() == 0.0)
    W = dict(P, Fmax=1200.0); RW = simulate(W); AW = analyse(W, RW)
    o['neg_weak_muscle_cannot_raise'] = AW['peak_phi_deg'] < 0.5 * np.degrees(P['phi_top']) and AW['u_saturated_frac'] > 0.3
    FB = simulate(P, feedforward=False); AFB = analyse(P, FB); o['neg_feedback_only_tracks_worse'] = AFB['max_track_err_deg'] > 3 * A['max_track_err_deg']
    return o, A, dict(weak=AW, feedback_only=AFB, dt_half=A2, terminal_contact_dt=tc), float(a_top), float(F_top)


if __name__ == '__main__':
    T, A, ctrl, a_top, F_top = tests()
    for k, v in T.items(): print(('PASS ' if v else 'FAIL ') + k)
    print({k: (float('%.4g' % v) if isinstance(v, float) else v) for k, v in A.items()}, 'a_top', round(a_top, 4), 'F_top', round(F_top, 1))
    json.dump(dict(status=SYN_HR['status'], params=SYN_HR, tests=T, nominal=A, controls=ctrl, a_top=a_top, F_top_N=F_top,
                   limitations=['all parameters synthetic', 'body kept vertical, balance over forefoot assumed not modelled', 'massless foot, rigid tendon, constant moment arm',
                                'both legs lumped into one muscle', 'heel contact perfectly inelastic', 'terminal command 0.8 x floor-release activation in the last 0.05 deg of lowering and after (synthetic policy, not a physiological strategy)', 'generic curve shapes, not fitted data']),
              open(os.path.join(HERE, 'results', 'heel_raise_synthetic.json'), 'w'), indent=1)
    sys.exit(0 if all(T.values()) else 1)
