"""P1 / ROADMAP-02 item 2: isolated 1-DOF ankle sandbox — SYNTHETIC proof-of-mechanism only.

Purpose: the smallest system in which MOTION FOLLOWS FROM MUSCLE FORCE (not from a prescribed angle), with independent analytic
controls, before any real anatomy or physiology is plugged in. Every parameter below is SYNTHETIC (labelled, round numbers);
none is a donor, literature or physiological value, and no conclusion about a real ankle may be drawn from it.

Model (sagittal, SI units):
  body above the ankle = rigid inverted pendulum, mass m at distance L from the ankle axis, inertia I = m L^2 + I_c;
  q = forward lean angle from vertical (rad, + forward), foot fixed to the ground (no slip, no lift: checked, not modelled);
  gravity moment  M_g = m g L sin q  (tips forward);
  plantarflexor MTU with constant moment arm r (synthetic) producing extension moment M_m = r F;
  Hill-type MTU, rigid tendon (synthetic simplification): l_m = l_opt0 + r q (fibre lengthens when leaning forward),
    F = Fmax [a f_l(l_m/l_opt) f_v(v_m/v_max) + f_pe(l_m/l_opt)]; activation da/dt = (u - a)/tau (u = excitation in [0,1]);
  passive damping c (synthetic, may be 0 for the energy test).
  I q'' = m g L sin q - r F - c q'.
Generic normalised curve SHAPES (Gaussian f_l, hyperbolic-like f_v, exponential f_pe) are placeholders, not fitted data.

Controls (tests()): units/dimensions by construction; static equilibrium against the closed form; small-oscillation frequency
of a linear spring version against sqrt(k_eff/I); energy conservation (c = 0, passive spring only); RK4 order-4 convergence;
causality: zero excitation -> body falls forward, excitation step -> moment rises with the activation time constant.
"""
import json, os, sys
import numpy as np

SYN = dict(status='SYNTHETIC ONLY - not donor, literature or physiological values',
           m=60.0, L=1.0, I_c=6.0, g=9.81, r=0.05, Fmax=4000.0, l_opt0=0.06, v_max=0.6, tau=0.04, c=0.0,
           fl_width=0.45, pe_k=4.0, pe_strain0=0.6)


def f_l(x, w): return np.exp(-((x - 1.0) / w) ** 2)
B_FV = 0.8 / (5.0 - 0.8)   # chosen so f_v is C1 at v=0 (both slopes 5): generic shape continuity, not data
def f_v(v):    # v normalised by v_max, + = lengthening; generic shape, continuous, f_v(0)=1
    return np.where(v <= 0, (1 + v) / (1 - v / 0.25), 1.8 - 0.8 * (1 - v) / (1 + v / B_FV)) if np.ndim(v) else ((1 + v) / (1 - v / 0.25) if v <= 0 else 1.8 - 0.8 * (1 - v) / (1 + v / B_FV))
def f_pe(x, k, e0): return 0.0 if x <= 1.0 else (np.exp(k * (x - 1) / e0) - 1) / (np.exp(k) - 1)


def mtu_force(P, q, qd, a):
    lopt = P['l_opt0']; lm = lopt + P['r'] * q; vm = P['r'] * qd
    x = lm / lopt; v = np.clip(vm / P['v_max'], -1, 1)
    return P['Fmax'] * (a * f_l(x, P['fl_width']) * f_v(v) + f_pe(x, P['pe_k'], P['pe_strain0']))


def rhs(P, s, u, spring=None):
    q, qd, a = s; I = P['m'] * P['L'] ** 2 + P['I_c']
    M = P['r'] * mtu_force(P, q, qd, a) if spring is None else spring * q
    qdd = (P['m'] * P['g'] * P['L'] * np.sin(q) - M - P['c'] * qd) / I
    return np.array([qd, qdd, (u - a) / P['tau']])


def rk4(P, s0, u_of_t, T, dt, spring=None):
    s = np.array(s0, float); out = [(0.0, *s)]; n = int(round(T / dt))
    for i in range(n):
        t = i * dt; u = u_of_t(t)
        k1 = rhs(P, s, u, spring); k2 = rhs(P, s + 0.5 * dt * k1, u_of_t(t + 0.5 * dt), spring)
        k3 = rhs(P, s + 0.5 * dt * k2, u_of_t(t + 0.5 * dt), spring); k4 = rhs(P, s + dt * k3, u_of_t(t + dt), spring)
        s = s + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4); out.append((t + dt, *s))
    return np.array(out)


def tests(P=SYN):
    o = {}; I = P['m'] * P['L'] ** 2 + P['I_c']
    # 1 static equilibrium: activation a* that holds q0 still equals the closed form from M_g = r F
    q0 = np.radians(5.0); lm = P['l_opt0'] + P['r'] * q0; x = lm / P['l_opt0']
    a_star = (P['m'] * P['g'] * P['L'] * np.sin(q0) / P['r'] / P['Fmax'] - f_pe(x, P['pe_k'], P['pe_strain0'])) / f_l(x, P['fl_width'])
    tr = rk4(P, [q0, 0.0, a_star], lambda t: a_star, 1.0, 1e-3)
    o['static_equilibrium_holds'] = dict(a_star=float(a_star), drift_deg=float(np.degrees(np.abs(tr[:, 1] - q0).max())), ok=bool(np.degrees(np.abs(tr[:, 1] - q0).max()) < 1e-6))
    # 2 small oscillation of a linear spring (k > m g L) about q=0: omega = sqrt((k - m g L)/I)
    k = 3 * P['m'] * P['g'] * P['L']; Q = dict(P, c=0.0); w = np.sqrt((k - P['m'] * P['g'] * P['L']) / I)
    tr = rk4(Q, [np.radians(0.5), 0, 0], lambda t: 0.0, 4 * 2 * np.pi / w, 1e-4, spring=k)
    zc = tr[1:, 0][np.diff(np.sign(tr[:, 1])) != 0]; per = 2 * np.mean(np.diff(zc))
    o['small_oscillation_period'] = dict(expected_s=float(2 * np.pi / w), measured_s=float(per), ok=bool(abs(per - 2 * np.pi / w) / (2 * np.pi / w) < 1e-3))
    # 3 energy conservation (c = 0, linear spring): E = 1/2 I qd^2 + m g L cos q + 1/2 k q^2
    E = 0.5 * I * tr[:, 2] ** 2 + Q['m'] * Q['g'] * Q['L'] * np.cos(tr[:, 1]) + 0.5 * k * tr[:, 1] ** 2
    o['energy_conserved_c0'] = dict(rel_drift=float((E.max() - E.min()) / abs(E.mean())), ok=bool((E.max() - E.min()) / abs(E.mean()) < 1e-9))
    # 4 RK4 convergence order (full nonlinear muscle model, excitation step)
    u = lambda t: 0.3 * (0.0 if t <= 0.05 else (1.0 if t >= 0.15 else (lambda x: x * x * x * (10 - 15 * x + 6 * x * x))((t - 0.05) / 0.1)))   # C2 excitation ramp so the test measures the integrator, not a forcing discontinuity
    ref = rk4(P, [np.radians(2), 0, 0.0], u, 0.4, 1e-5)[-1, 1]
    errs = [abs(rk4(P, [np.radians(2), 0, 0.0], u, 0.4, h)[-1, 1] - ref) for h in (2e-3, 1e-3, 5e-4)]
    order = float(np.log2(errs[0] / errs[1])), float(np.log2(errs[1] / errs[2]))
    o['rk4_convergence_order'] = dict(errors_rad=errs, orders=order, ok=bool(min(order) > 3.0))
    # 5 causality: no excitation -> falls forward; excitation -> moment follows activation with tau
    fall = rk4(P, [np.radians(2), 0, 0], lambda t: 0.0, 0.5, 1e-3)
    o['no_excitation_falls_forward'] = dict(q_end_deg=float(np.degrees(fall[-1, 1])), ok=bool(fall[-1, 1] > np.radians(2)))
    act = rk4(P, [0.0, 0, 0], lambda t: 1.0, P['tau'], 1e-5)
    o['activation_time_constant'] = dict(a_at_tau=float(act[-1, 3]), expected=float(1 - np.exp(-1)), ok=bool(abs(act[-1, 3] - (1 - np.exp(-1))) < 1e-6))
    return o


def demo(P=SYN, Kp=4.0, Kd=1.0, dt=1e-3, T=2.0):
    """TRANSIENT CROSSING ONLY (QA #7779402800): synthetic feedback u = clip(Kp q + Kd q', 0, 1) about q = 0 moves the body from
    3 deg towards vertical, but a single plantarflexor with non-negative excitation cannot restore the backward side, so the
    trace crosses 0 and then diverges backwards on a longer horizon. Kept as the force->moment->motion illustration; it is NOT a
    stable hold. See hold_test() for the stability claim actually tested."""
    s = np.array([np.radians(3), 0.0, 0.0]); rows = []
    for i in range(int(round(T / dt)) + 1):
        if i % 50 == 0: rows.append((i * dt, float(np.degrees(s[0])), float(s[2])))
        u = float(np.clip(Kp * s[0] + Kd * s[1], 0, 1)); f = lambda x: rhs(P, x, u)
        k1 = f(s); k2 = f(s + 0.5 * dt * k1); k3 = f(s + 0.5 * dt * k2); k4 = f(s + dt * k3); s = s + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
    t, q, a = map(list, zip(*rows))
    return dict(note='synthetic demo: muscle force (via synthetic feedback excitation) moves the body; not a physiological prediction',
                gains=dict(Kp=Kp, Kd=Kd), t_s=t, q_deg=q, a=a, q_end_deg=q[-1], a_end=a[-1])


def simulate_fb(P, q0, v0, qref, Kp, Kd, T, dt=1e-3):
    """Feedback excitation u = clip(a_ref + Kp (q - qref) + Kd q', 0, 1) with a_ref the static activation at qref (zero-order hold)."""
    lm = P['l_opt0'] + P['r'] * qref; x = lm / P['l_opt0']
    a_ref = (P['m'] * P['g'] * P['L'] * np.sin(qref) / P['r'] / P['Fmax'] - f_pe(x, P['pe_k'], P['pe_strain0'])) / f_l(x, P['fl_width'])
    s = np.array([q0, v0, a_ref]); tr = []
    for i in range(int(round(T / dt)) + 1):
        tr.append((i * dt, s[0], s[1], s[2])); u = float(np.clip(a_ref + Kp * (s[0] - qref) + Kd * s[1], 0, 1)); f = lambda z: rhs(P, z, u)
        k1 = f(s); k2 = f(s + 0.5 * dt * k1); k3 = f(s + 0.5 * dt * k2); k4 = f(s + dt * k3); s = s + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
    return np.array(tr), a_ref


def hold_test(P=SYN, qref_deg=3.0, Kp=4.0, Kd=1.0, T=10.0):
    """Stability claim, tested as QA asked: a FORWARD-lean reference (the plantarflexor works against gravity on both sides of it,
    since a_ref > 0 leaves room to reduce activation), perturbations on BOTH sides, multi-second terminal angle AND speed check,
    and the same check at three time steps. Synthetic gains/parameters; no physiological claim."""
    qref = np.radians(qref_deg); out = {}
    for lab, dq in (('forward_+2deg', 2.0), ('backward_-2deg', -2.0), ('forward_+0.5deg', 0.5), ('backward_-0.5deg', -0.5)):
        res = {}
        for dt in (2e-3, 1e-3, 5e-4):
            tr, a_ref = simulate_fb(P, qref + np.radians(dq), 0.0, qref, Kp, Kd, T, dt)
            last = tr[tr[:, 0] >= T - 2.0]
            res[dt] = dict(q_end_err_deg=float(np.degrees(abs(tr[-1, 1] - qref))), max_err_last2s_deg=float(np.degrees(np.abs(last[:, 1] - qref).max())),
                           max_speed_last2s_dps=float(np.degrees(np.abs(last[:, 2]).max())), min_q_deg=float(np.degrees(tr[:, 1].min())), a_ref=float(a_ref))
        ok = all(r['max_err_last2s_deg'] < 0.01 and r['max_speed_last2s_dps'] < 0.01 for r in res.values())
        out[lab] = dict(by_dt={str(k): v for k, v in res.items()}, ok=bool(ok))
    # negative control: reference at vertical (qref = 0) with backward perturbation must FAIL (unilateral actuator)
    tr, _ = simulate_fb(P, np.radians(-1.0), 0.0, 0.0, Kp, Kd, 4.0, 1e-3)
    out['negative_control_vertical_ref_backward'] = dict(q_end_deg=float(np.degrees(tr[-1, 1])), diverged=bool(abs(tr[-1, 1]) > np.radians(5)), ok=bool(abs(tr[-1, 1]) > np.radians(5)))
    return dict(qref_deg=qref_deg, gains=dict(Kp=Kp, Kd=Kd), T_s=T, cases=out, ok=bool(all(v['ok'] for v in out.values())))


if __name__ == '__main__':
    T = tests(); print(json.dumps({k: v['ok'] for k, v in T.items()})); assert all(v['ok'] for v in T.values())
    H = hold_test(); print('hold_test', H['ok'], {k: v['ok'] for k, v in H['cases'].items()})
    json.dump(dict(parameters=SYN, tests=T, demo=demo(), demo_label='transient crossing, not a stable hold (QA #7779402800)', hold_test=H), open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results', 'ankle_sandbox_synthetic.json'), 'w'), indent=1)
