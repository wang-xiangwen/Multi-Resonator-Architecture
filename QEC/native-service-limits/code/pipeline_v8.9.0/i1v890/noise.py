"""Pauli-jump unravelling of L_DA with Pauli frames (D1, phase 5a; exact mode phase 5b).

Two modes share the jump sampling, the seeds and the reference.  Interval mode (default) is described
below.  Exact mode (run(..., exact=True)): a trajectory whose X or Y jump hits an operand of a running INT
is promoted to a generalized stabilizer state (gsf.GState) and integrated exactly through K_INT
(ct:int-generator); its readouts and resets sample the genuine Born outcome, its corrections read its own
records, and it returns to the frame path once its superposition is a single term with no pending INT
jumps.  Exact mode has no propagation interval and no unresolved records.

Exactness: every carrier jumps X, Y, Z each at its own rate gamma_c (ct:generator);
the no-jump evolution is the ideal one.  Jumps during quiet intervals, MOVE and
ACT latency are Pauli frames; a Z jump on a running INT operand commutes with the
partial CZ and stays a frame.  An X or Y jump strictly inside a running INT is
not a Pauli frame: the branch keeps a Clifford surrogate (jump applied before the
CZ) and marks the forward causal cone {operands} as unresolved; the cone grows
through later INTs, through readouts (records become unresolved) and through
record-controlled corrections, and a reset removes its carrier.  Observables
whose support (extended by running-INT partners) meets the cone are bounded in
[-1, 1]: this is the propagation interval, reported separately from the Monte
Carlo sampling error.  "Reference raw XOR frame parity" is used only for
resolved records.  Jump labels stay in the simulator log; the controller sees
only raw records.
"""
from __future__ import annotations

import functools
import itertools
from collections import defaultdict

import numpy as np

from . import gsf
from .canon import require
from .pauli import LABELS, _M

_SWAPXZ = {"Y_PLUS", "Y_MINUS", "H"}


@functools.lru_cache(maxsize=None)
def _partial_cz_expansion(theta, pa, pb):
    """U^dagger (pa x pb) U for U = diag(1,1,1,e^{-i theta}): list of (coef, qa, qb)."""
    U = np.diag([1, 1, 1, np.exp(-1j * theta)])
    O = U.conj().T @ np.kron(_M[pa], _M[pb]) @ U
    out = []
    for qa, qb in itertools.product(LABELS, LABELS):
        c = np.trace(np.kron(_M[qa], _M[qb]).conj().T @ O) / 4
        if abs(c) > 1e-14:
            if abs(c.imag) > 1e-12:
                raise ValueError("non-real Pauli coefficient")
            out.append((float(c.real), qa, qb))
    return out


class FrameEngine:
    def __init__(self, nq, ops, rates, z_int, observables, *, data_index=None, masks=None):
        """nq: tableau qubits; rates[c] per time unit (0 for references); observables: name -> {c: P}."""
        self.nq = nq
        self.ops = sorted(ops, key=lambda o: (o[0] + o[1], o[0]))
        self.rates = np.asarray(rates, dtype=float)
        self.z = z_int
        self.obs = observables
        self.masks = masks or {}
        self._obs_mats = None
        self._obs_index = None
        if nq <= 8:                           # dense evaluation of escalated trajectories on tiny systems
            mats = []
            for name, ops_ in observables.items():
                M = np.array([[1]], dtype=complex)
                for q in range(nq):
                    M = np.kron(M, _M[ops_.get(q, "I")])
                mats.append(M)
            self._obs_mats = np.array(mats)
            self._obs_index = {name: i for i, name in enumerate(observables)}

    # ------------------------------------------------------------------ jumps
    def sample_jumps(self, n_traj, horizon, rng, mode="poisson"):
        """Arrays (time, traj, carrier, pauli in 1..3 for X,Y,Z) sorted by time."""
        carriers = np.nonzero(self.rates > 0)[0]
        if mode == "poisson":
            lam = 3 * self.rates[carriers] * horizon
            counts = rng.poisson(lam[None, :], size=(n_traj, len(carriers)))
            traj, which = np.nonzero(counts)
            reps = counts[traj, which]
            traj = np.repeat(traj, reps)
            car = np.repeat(carriers[which], reps)
        elif mode == "single":
            p = self.rates[carriers] / self.rates[carriers].sum()
            traj = np.arange(n_traj)
            car = carriers[rng.choice(len(carriers), size=n_traj, p=p)]
        else:
            raise ValueError(mode)
        times = rng.uniform(0, horizon, size=len(traj))
        paulis = rng.integers(1, 4, size=len(traj))
        order = np.argsort(times, kind="stable")
        return times[order], traj[order], car[order], paulis[order]

    # ------------------------------------------------------------------- run
    def run(self, reference, n_traj, horizon, samples, jumps, coin_rng=None, exact=False, gsf_rng=None):
        """reference: ideal Runner in the boundary input state (consumed).  samples: [(time, side)].

        exact=False: X/Y jumps inside running INTs mark a forward cone unresolved (propagation interval).
        exact=True: such a trajectory is escalated to a superposition of frames (gsf.GState) and evolved
        exactly, with genuine readout and reset outcomes sampled from its own branch norms; it returns to the
        vectorized single-frame path once its superposition collapses to one term.
        """
        T = n_traj
        gsf_rng = gsf_rng if gsf_rng is not None else np.random.Generator(np.random.PCG64(1))
        gstates = {}
        escalations = 0
        max_terms = 0
        deescalations = 0
        coin_rng = coin_rng if coin_rng is not None else np.random.Generator(np.random.PCG64(0))
        random_records = set()
        FX = np.zeros((T, self.nq), dtype=np.uint8)
        FZ = np.zeros((T, self.nq), dtype=np.uint8)
        cone = defaultdict(set)              # traj -> unresolved carriers
        seeds = []                            # simulator-side log of non-frame events
        raw_ref, raw_flip, unresolved_rec = {}, {}, defaultdict(set)
        j_time, j_traj, j_car, j_pauli = jumps
        jp = 0
        running = {}                          # carrier -> (start, end, x, y)
        int_starts = defaultdict(list)
        completions = defaultdict(list)
        times = {0, horizon}
        for op in self.ops:
            completions[op[0] + op[1]].append(op)
            times.add(op[0] + op[1])
            if op[2] == "INT":
                int_starts[op[0]].append(op)
                times.add(op[0])
        wanted = defaultdict(list)
        for t, side in samples:
            wanted[t].append(side)
            times.add(t)
        out = {}
        tab = reference.tab
        pauli_cache = {}
        version = np.zeros(self.nq, dtype=np.int64)
        cache = {}

        def ref_value(pauli_items):
            key = pauli_items
            stamp = tuple(int(version[c]) for c, _ in pauli_items)
            hit = cache.get(key)
            if hit is not None and hit[0] == stamp:
                return hit[1]
            px = np.zeros(tab.n, dtype=np.uint8)
            pz = np.zeros(tab.n, dtype=np.uint8)
            for c, p in pauli_items:
                if p in ("X", "Y"):
                    px[c] = 1
                if p in ("Z", "Y"):
                    pz[c] = 1
            v = tab.expectation(px, pz)
            cache[key] = (stamp, v)
            return v

        def evaluate(t, side):
            res = {}
            xz_cache = {}
            base_keys = {}
            stab_box = [None]
            dense_vals = None
            if gstates and self._obs_mats is not None:
                phi = gsf.dense_reference(tab)
                infos_all = sorted({i for i in running.values() if not (side == "R" and i[1] == t)})
                ks = list(gstates)
                Psi = gsf.dense_batch(gstates, ks, phi, pauli_cache)
                for info in infos_all:
                    st, en, x_, y_ = info
                    groups = defaultdict(list)
                    for row, k in enumerate(ks):
                        groups[tuple(j for j in gstates[k].int_jumps.get(info, []) if j[0] < t)].append(row)
                    for jumps_key, rows in groups.items():
                        V = gsf.partial_int_unitary(x_, y_, st, self.z, t, list(jumps_key))
                        Psi[rows] = gsf.apply_two_batch(Psi[rows], V, x_, y_, self.nq)
                vals = np.einsum("ki,pij,kj->kp", Psi.conj(), self._obs_mats, Psi).real
                dense_vals = {k: vals[row] for row, k in enumerate(ks)}
            for name, ops_ in self.obs.items():
                # expansion through running INTs touching the support
                terms = [(1.0, dict(ops_))]
                partners = set(ops_)
                seen = set()
                for c in list(ops_):
                    info = running.get(c)
                    if info is None or info in seen:
                        continue
                    start, end, x, y = info
                    if side == "R" and end == t:
                        continue
                    seen.add(info)
                    theta = np.pi * (t - start) / self.z
                    partners.update((x, y))
                    new_terms = []
                    for coef, pd in terms:
                        pa, pb = pd.get(x, "I"), pd.get(y, "I")
                        for c2, qa, qb in _partial_cz_expansion(theta, pa, pb):
                            nd = dict(pd)
                            for cc_, q in ((x, qa), (y, qb)):
                                if q == "I":
                                    nd.pop(cc_, None)
                                else:
                                    nd[cc_] = q
                            new_terms.append((coef * c2, nd))
                    terms = new_terms
                values = np.zeros(T)
                for coef, pd in terms:
                    items = tuple(sorted(pd.items()))
                    rv = ref_value(items)
                    if rv == 0:
                        continue
                    xs = [c for c, p in items if p in ("Z", "Y")]   # X-frame anticommutes with Z/Y parts
                    zs = [c for c, p in items if p in ("X", "Y")]
                    parity = np.zeros(T, dtype=np.uint8)
                    if xs:
                        parity ^= np.bitwise_xor.reduce(FX[:, xs], axis=1)
                    if zs:
                        parity ^= np.bitwise_xor.reduce(FZ[:, zs], axis=1)
                    values += coef * rv * (1 - 2 * parity.astype(float))
                unresolved = np.zeros(T, dtype=bool)
                for k, s in cone.items():
                    if s & partners:
                        unresolved[k] = True
                if gstates and dense_vals is not None:
                    col = self._obs_index[name]
                    for k, vals in dense_vals.items():
                        values[k] = vals[col]
                elif gstates:
                    ox = np.zeros(tab.n, dtype=np.uint8)
                    oz = np.zeros(tab.n, dtype=np.uint8)
                    for c_, p_ in ops_.items():
                        ox[c_] = p_ in ("X", "Y")
                        oz[c_] = p_ in ("Z", "Y")
                    phase = (1j) ** int((ox & oz).sum())
                    if stab_box[0] is None:
                        stab_box[0] = gsf.stabilizer_matrices(tab)
                    stab_now = stab_box[0]
                    s_obs = gsf.stabilizer_syndromes(tab, ox[None, :], oz[None, :], stab_now)[0]
                    infos = [running[c_] for c_ in ops_ if c_ in running]
                    infos = sorted({i for i in infos if not (side == "R" and i[1] == t)})
                    ref_o = None
                    if not any(s_obs) and not infos:
                        ref_o = ref_value(tuple(sorted(ops_.items())))
                    for k, g in gstates.items():
                        h = g
                        for (st, en, x_, y_) in infos:
                            h = gsf.partial_int_terms(h, x_, y_, st, self.z, t, g.int_jumps.get((st, en, x_, y_), []))
                        if infos:
                            gsf.merge(h, tab)
                            keys = None
                        else:
                            keys = base_keys.get(k)
                            if keys is None:
                                keys = base_keys[k] = gsf.stabilizer_syndromes(tab, g.fx, g.fz, stab_now)
                        val = gsf.expectation(h, tab, ox, oz, phase, xz_cache, keys=keys, s_obs=s_obs,
                                              ref_value=ref_o, stab=stab_now)
                        if abs(val.imag) > 1e-9:
                            raise ValueError("non-real expectation of a Hermitian observable")
                        values[k] = val.real
                ideal = 0.0
                for coef, pd in terms:
                    ideal += coef * ref_value(tuple(sorted(pd.items())))
                res[name] = (values, unresolved, ideal)
            return res

        current = 0
        for t in sorted(times):
            # jumps strictly before t (they happen inside (current, t))
            while jp < len(j_time) and j_time[jp] < t:
                k, c, p = int(j_traj[jp]), int(j_car[jp]), int(j_pauli[jp])
                info = running.get(c)
                if exact and k in gstates:
                    letter = "XYZ"[p - 1]
                    if info is not None:
                        gstates[k].int_jumps.setdefault(info, []).append((float(j_time[jp]), c, letter))
                    else:
                        gx, gz, gph = gsf.PAULI_XZ[letter]
                        gstates[k].left_single(c, gx, gz, gph)
                    jp += 1
                    continue
                if info is not None and p in (1, 2):          # X or Y inside a running INT
                    _, _, x, y = info
                    seeds.append((float(j_time[jp]), k, c, "XY"[p - 1]))
                    if exact:
                        g = gsf.GState(FX[k], FZ[k])
                        g.int_jumps[info] = [(float(j_time[jp]), c, "XY"[p - 1])]
                        gstates[k] = g
                        escalations += 1
                        jp += 1
                        continue
                    cone[k].update((x, y))
                if p in (1, 2):
                    FX[k, c] ^= 1
                if p in (2, 3):
                    FZ[k, c] ^= 1
                jp += 1
            if "L" in wanted.get(t, []):
                out[(t, "L")] = evaluate(t, "L")
            for op in completions.get(t, []):
                kind, operands, deco = op[2], op[3], op[5]
                if kind == "INT":
                    x, y = operands
                    reference.apply(op)
                    FZ[:, x] ^= FX[:, y]
                    FZ[:, y] ^= FX[:, x]
                    key = (op[0], op[0] + op[1], x, y)
                    for g in gstates.values():
                        gsf.int_completion(g, x, y, op[0], self.z, g.int_jumps.pop(key, []), tab)
                    for k, s in cone.items():
                        if x in s or y in s:
                            s.update((x, y))
                    running.pop(x, None)
                    running.pop(y, None)
                    version[[x, y]] += 1
                    continue
                if kind != "ACT":
                    continue
                c = operands[0]
                version[c] += 1
                if deco in _SWAPXZ:
                    reference.apply(op)
                    FX[:, c], FZ[:, c] = FZ[:, c].copy(), FX[:, c].copy()
                    for g in gstates.values():
                        g.conj1(c, deco)
                elif deco in ("PREP_X", "PREP_Z", "RESET_Z"):
                    reference.apply(op)
                    cache.clear()          # non-unitary: other expectations may change via entanglement
                    FX[:, c] = 0
                    FZ[:, c] = 0
                    if gstates:
                        r_ref, flip = tab.last_outcome, tab.last_flip

                        def post(b, m, c=c, r_ref=r_ref, deco=deco):
                            b.left_single(c, m, 0)
                            b.right_single(c, r_ref, 0)
                            if deco == "PREP_X":
                                b.conj1(c, "H")
                        for g in gstates.values():
                            gsf.measure(g, tab, c, "Z", r_ref, flip, gsf_rng, post=post)
                    for s in cone.values():
                        s.discard(c)
                elif deco in ("MX", "MZ"):
                    reference.apply(op)
                    cache.clear()          # a measurement changes expectations off its own carrier
                    f = (FZ[:, c] if deco == "MX" else FX[:, c]).copy()
                    raw_ref[op[7]] = reference.records[op[7]]
                    flip = reference.last_flip
                    if flip is None:
                        raw_flip[op[7]] = f              # deterministic reference: raw = ref XOR frame parity
                    else:
                        # random reference outcome (forced 0): each branch draws its genuine outcome m with
                        # probability 1/2 and its frame becomes F R^(m xor f), R the anticommuting stabilizer
                        m = coin_rng.integers(0, 2, size=T, dtype=np.uint8)
                        sel = np.nonzero(m ^ f)[0]
                        if len(sel):
                            FX[sel] ^= flip[0][None, :]
                            FZ[sel] ^= flip[1][None, :]
                        raw_flip[op[7]] = m ^ np.uint8(raw_ref[op[7]])
                        random_records.add(op[7])
                    for k, g in gstates.items():
                        m_k, _ = gsf.measure(g, tab, c, "X" if deco == "MX" else "Z", raw_ref[op[7]], flip, gsf_rng)
                        raw_flip[op[7]][k] = m_k ^ raw_ref[op[7]]
                    for k, s in cone.items():
                        if c in s:
                            unresolved_rec[op[7]].add(k)
                elif deco == "PAULI":
                    m = self.masks.get((c, op[8])) or self.masks[c]
                    reference.apply(op, masks=self.masks)
                    fx = np.zeros(T, dtype=np.uint8)
                    fz = np.zeros(T, dtype=np.uint8)
                    for r in m["x"]:
                        fx ^= raw_flip[r]
                    for r in m["z"]:
                        fz ^= raw_flip[r]
                    FX[:, c] ^= fx
                    FZ[:, c] ^= fz
                    if gstates:
                        xr = sum(raw_ref[r] for r in m["x"]) & 1
                        zr = sum(raw_ref[r] for r in m["z"]) & 1
                        for k, g in gstates.items():
                            gsf.correction(g, c, (xr + int(fx[k])) & 1, (zr + int(fz[k])) & 1, xr, zr)
                    bad = set()
                    for r in set(m["x"]) | set(m["z"]):
                        bad |= unresolved_rec.get(r, set())
                    for k in bad:
                        cone[k].add(c)
                else:
                    raise ValueError(deco)
            for op in int_starts.get(t, []):
                x, y = op[3]
                running[x] = running[y] = (op[0], op[0] + op[1], x, y)
            if gstates:
                for k in list(gstates):
                    g = gstates[k]
                    max_terms = max(max_terms, len(g.amps))
                    if len(g.amps) == 1 and not g.int_jumps:
                        FX[k], FZ[k] = g.fx[0], g.fz[0]       # collapsed: back to the single-frame path
                        del gstates[k]
                        deescalations += 1
            if "R" in wanted.get(t, []):
                out[(t, "R")] = evaluate(t, "R")
            current = t
        records = {r: {"reference": int(raw_ref[r]), "raw": (raw_ref[r] ^ raw_flip[r]).astype(int).tolist(),
                       "reference_random": r in random_records,
                       "unresolved_trajectories": sorted(unresolved_rec.get(r, set()))} for r in raw_ref}
        return {"samples": out, "records": records, "non_frame_events": seeds,
                "unresolved_trajectories": sorted(k for k, s in cone.items() if s) if cone else [],
                "exact": exact, "escalations": escalations, "deescalations": deescalations,
                "max_terms": max_terms, "escalated_at_end": len(gstates)}


def summarize(sample_values, n_traj):
    """Per-observable: resolved mean, propagation interval [lo, hi], MC standard error, ideal value."""
    out = {}
    for name, (values, unresolved, ideal) in sample_values.items():
        res = ~unresolved
        nu = int(unresolved.sum())
        base = float(values[res].sum())
        lo = (base - nu) / n_traj
        hi = (base + nu) / n_traj
        mid = values.copy()
        mid[unresolved] = 0.0
        se = float(mid.std(ddof=1) / np.sqrt(n_traj)) if n_traj > 1 else 0.0
        out[name] = {"lo": lo, "hi": hi, "mc_se": se, "unresolved": nu, "ideal": ideal}
    return out


def energy_summary(sample_values, n_traj, names):
    """V = sum_j (1 - <g_j>)/2 with interval and MC error from per-trajectory energies."""
    per_traj = np.zeros(n_traj)
    lo = hi = ideal = 0.0
    unresolved_any = np.zeros(n_traj, dtype=bool)
    for name in names:
        values, unresolved, iv = sample_values[name]
        e = (1 - values) / 2
        e_mid = np.where(unresolved, 0.5, e)
        per_traj += e_mid
        res = ~unresolved
        lo += float(e[res].sum()) / n_traj
        hi += (float(e[res].sum()) + float(unresolved.sum())) / n_traj
        ideal += (1 - iv) / 2
        unresolved_any |= unresolved
    se = float(per_traj.std(ddof=1) / np.sqrt(n_traj)) if n_traj > 1 else 0.0
    return {"V_lo": lo, "V_hi": hi, "V_mc_se": se, "V_ideal": ideal,
            "trajectories_with_unresolved_checks": int(unresolved_any.sum())}
