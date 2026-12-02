"""Exact dense simulation of a literal native history and exact instrument
tests (R1 independent replay).

Arithmetic.  Every amplitude is (re + i*im) / sqrt(2)^e with re, im exact
integers (numpy int64, guarded against overflow) and one exponent e per
refinement.  The palette H, S, X, Z, Y+=HZ, Y-=ZH, CZ, the PREP_X / zero
replacement Kraus operators |psi><alpha|, the MX/MZ projectors and the
three Paulis all have entries in Z[i]/sqrt(2)^k, so no rounding occurs.

Semantics.  Channels act at record completion; records are applied in
completion-date order (ties have disjoint footprints, checked by
native.validate, hence commute).  Every hidden replacement index, every
public read outcome and every terminal computational-basis bra of every
helper is kept as a separate refinement; none is discarded or
postselected.  A refinement K maps the data input to the data output.

Full instrument test (arbitrary data/reference inputs).  For each public
label z the executed block is F_z(rho)=sum_k K_k rho K_k^dag.  Its Choi
operator equals that of the target rho -> Pi_z rho Pi_z iff
  (i) every refinement K_k is an exact scalar multiple c_k Pi_z, and
  (ii) sum_k |c_k|^2 = 1
(the range of sum_k |K_k>><<K_k| is span{K_k}; positivity).  Choi
equality is equivalent to equality on every data/reference input
(Choi inversion).  Both (i)-(ii) and, independently, the explicit full
Choi matrices are compared exactly.
"""
from fractions import Fraction as Fr
from itertools import product
import numpy as np

LIMIT = 1 << 60

M_RE = {
    "H": [[1, 1], [1, -1]], "S": [[1, 0], [0, 0]], "X": [[0, 1], [1, 0]],
    "Z": [[1, 0], [0, -1]], "Y+": [[1, -1], [1, 1]], "Y-": [[1, 1], [-1, 1]],
}
M_IM = {"S": [[0, 0], [0, 1]]}
M_E = {"H": 1, "S": 0, "X": 0, "Z": 0, "Y+": 1, "Y-": 1}
PAULI_RE = {"X": [[0, 1], [1, 0]], "Z": [[1, 0], [0, -1]], "Y": [[0, 0], [0, 0]]}
PAULI_IM = {"Y": [[0, -1], [1, 0]]}          # Y = i X Z


def _arr(x):
    return None if x is None else np.array(x, dtype=np.int64)


def apply_mat(re, im, Gr, Gi, ax):
    def td(G, A):
        return np.moveaxis(np.tensordot(G, A, axes=([1], [ax])), 0, ax)
    nr, ni = td(Gr, re), td(Gr, im)
    if Gi is not None:
        nr = nr - td(Gi, im)
        ni = ni + td(Gi, re)
    if max(int(np.abs(nr).max(initial=0)), int(np.abs(ni).max(initial=0))) >= LIMIT:
        raise OverflowError("integer guard exceeded")
    return nr, ni


def apply_cz(re, im, a1, a2):
    re, im = re.copy(), im.copy()
    idx = [slice(None)] * re.ndim
    idx[a1] = 1
    idx[a2] = 1
    t = tuple(idx)
    re[t] *= -1
    im[t] *= -1
    return re, im


def simulate(cal, fault=None):
    """Return list of refinements: dict(label, raws, key, re, im, e).

    fault: None, ("PAULI", record_id, {carrier: 'X'|'Y'|'Z'}) or
    ("RAWFLIP", record_id)."""
    data = [c["id"] for c in cal["carriers"] if c["role"] == "data"]
    helpers = [c["id"] for c in cal["carriers"] if c["role"] == "helper"]
    order = data + helpers
    axis = {c: 1 + i for i, c in enumerate(order)}
    n, h = len(data), len(helpers)
    shape = (2 ** n,) + (2,) * (n + h)
    re0 = np.zeros(shape, dtype=np.int64)
    for a in range(2 ** n):
        bits = tuple((a >> (n - 1 - k)) & 1 for k in range(n))
        re0[(a,) + bits + (0,) * h] = 1
    branches = {(): [re0, np.zeros(shape, dtype=np.int64), 0]}
    recs = sorted(cal["records"], key=lambda r: (Fr(r["end"]), r["id"]))
    for r in recs:
        k = r["kind"]
        new = {}
        for key, (re, im, e) in branches.items():
            if k in ("IN", "RETURN"):
                new[key] = [re, im, e]            # identity factor map
            elif k == "QRCZ":
                nr, ni = apply_cz(re, im, axis[r["held"]], axis[r["local"]])
                new[key] = [nr, ni, e]
            else:
                d, ax = r["decoration"], axis[r["carrier"]]
                if d in M_RE:
                    nr, ni = apply_mat(re, im, _arr(M_RE[d]), _arr(M_IM.get(d)), ax)
                    new[key] = [nr, ni, e + M_E[d]]
                elif d in ("PREP_X", "PREP_Z", "RESET_Z"):
                    for al in (0, 1):
                        if d == "PREP_X":
                            G, de = [[1 - al, al], [1 - al, al]], 1
                        else:
                            G, de = [[1 - al, al], [0, 0]], 0
                        nr, ni = apply_mat(re, im, _arr(G), None, ax)
                        new[key + ((r["id"], al),)] = [nr, ni, e + de]
                elif d in ("MX", "MZ"):
                    for bt in (0, 1):
                        if d == "MX":
                            s = 1 - 2 * bt
                            G, de = [[1, s], [s, 1]], 2
                        else:
                            G, de = [[1 - bt, 0], [0, bt]], 0
                        nr, ni = apply_mat(re, im, _arr(G), None, ax)
                        new[key + ((r["id"], bt),)] = [nr, ni, e + de]
                else:
                    raise ValueError(d)
        branches = new
        if fault is not None and fault[0] == "PAULI" and fault[1] == r["id"]:
            for key in branches:
                re, im, e = branches[key]
                for c, p in fault[2].items():
                    re, im = apply_mat(re, im, _arr(PAULI_RE[p]), _arr(PAULI_IM.get(p)), axis[c])
                branches[key] = [re, im, e]
    # raw values and labels
    read_raw = {r["id"]: r["raw_write"] for r in cal["records"] if r.get("raw_write")}
    flip = fault[1] if (fault is not None and fault[0] == "RAWFLIP") else None
    out = []
    hel_axes = tuple(range(1 + n, 1 + n + h))
    for key, (re, im, e) in branches.items():
        raws = {}
        for rid, val in key:
            if rid in read_raw:
                raws[read_raw[rid]] = val ^ (1 if rid == flip else 0)
        lab = tuple(raws[cal["binding"][x]["raw"]] ^ cal["binding"][x]["xor"]
                    for x in ("x", "z"))
        for t in product((0, 1), repeat=h):
            sel = (slice(None),) * (1 + n) + t
            Kr = re[sel].reshape(2 ** n, 2 ** n).T.copy()
            Ki = im[sel].reshape(2 ** n, 2 ** n).T.copy()
            out.append({"label": lab, "raws": raws, "key": key + tuple(
                ("TERM_" + helpers[i], t[i]) for i in range(h)), "re": Kr, "im": Ki, "e": e})
    return out


def pauli_matrix(n, xmask, zmask):
    """Integer matrix of X^xmask Z^zmask (big-endian, site 1 most significant)."""
    dim = 2 ** n
    M = np.zeros((dim, dim), dtype=np.int64)
    xm = sum(1 << (n - 1 - k) for k in range(n) if xmask[k])
    for b in range(dim):
        sgn = 1
        for k in range(n):
            if zmask[k] and (b >> (n - 1 - k)) & 1:
                sgn = -sgn
        M[b ^ xm, b] = sgn
    return M


def target_pi4(n, x, z):
    """4*Pi_{x,z} = (I+(-1)^x X^n)(I+(-1)^z Z^n), integer."""
    I = np.eye(2 ** n, dtype=np.int64)
    Xn = pauli_matrix(n, [1] * n, [0] * n)
    Zn = pauli_matrix(n, [0] * n, [1] * n)
    sx, sz = (1 - 2 * x), (1 - 2 * z)
    return (I + sx * Xn) @ (I + sz * Zn)


def proportional(Kr, Ki, T):
    """Exact test K = c*T for real integer T != 0; returns (bool, (cr, ci, tpq))."""
    nz = np.argwhere(T != 0)
    p, q = nz[0]
    tpq = int(T[p, q])
    cr, ci = int(Kr[p, q]), int(Ki[p, q])
    ok = np.array_equal(Kr * tpq, cr * T) and np.array_equal(Ki * tpq, ci * T)
    return ok, (cr, ci, tpq)


def is_zero(Kr, Ki):
    return not (Kr.any() or Ki.any())


def ideal_instrument_check(cal, refs, full_choi=True):
    n = sum(1 for c in cal["carriers"] if c["role"] == "data")
    dim = 2 ** n
    res = {"labels": {}, "refinements": len(refs),
           "zero_refinements": sum(1 for r in refs if is_zero(r["re"], r["im"])),
           "hidden_index_one_refinements": 0, "hidden_index_one_all_zero": True}
    allok = True
    for r in refs:
        if any(rid.startswith("PREP") and v == 1 for rid, v in r["key"]):
            res["hidden_index_one_refinements"] += 1
            if not is_zero(r["re"], r["im"]):
                res["hidden_index_one_all_zero"] = False
    es = {r["e"] for r in refs}
    assert len(es) == 1
    e = es.pop()
    tp_re = np.zeros((dim, dim), dtype=np.int64)
    tp_im = np.zeros((dim, dim), dtype=np.int64)
    for lab in product((0, 1), repeat=2):
        T = target_pi4(n, *lab)
        rows = [r for r in refs if r["label"] == lab]
        weight = Fr(0)
        prop_all = True
        for r in rows:
            ok, (cr, ci, tpq) = proportional(r["re"], r["im"], T)
            prop_all &= ok
            weight += Fr((cr * cr + ci * ci) * 16, tpq * tpq * (2 ** e))
            # TP accumulation: K^dag K
            tp_re += r["re"].T @ r["re"] + r["im"].T @ r["im"]
            tp_im += r["re"].T @ r["im"] - r["im"].T @ r["re"]
        entry = {"refinements": len(rows), "nonzero": sum(1 for r in rows if not is_zero(r["re"], r["im"])),
                 "all_refinements_proportional_to_Pi": bool(prop_all),
                 "sum_abs_c_squared": str(weight)}
        if full_choi:
            entry["full_choi_equal"] = full_choi_equal(rows, T, e)
        ok_lab = prop_all and weight == 1 and entry.get("full_choi_equal", True)
        entry["pass"] = bool(ok_lab)
        allok &= ok_lab
        res["labels"]["%d%d" % lab] = entry
    tp_ok = np.array_equal(tp_re, (2 ** e) * np.eye(dim, dtype=np.int64)) and not tp_im.any()
    res["trace_preserving"] = bool(tp_ok)
    res["sqrt2_exponent"] = e
    res["pass"] = bool(allok and tp_ok and res["hidden_index_one_all_zero"])
    return res


def full_choi_equal(rows, T, e, block=512):
    """Explicit comparison 16 * sum_k |K_k>><<K_k| == 2^e |T>><<T| (T=4 Pi).

    float64 BLAS is used only on integer-valued data whose every partial sum
    is bounded below 2^52 (asserted), so each product is exact."""
    V = [r for r in rows if not is_zero(r["re"], r["im"])]
    t = T.reshape(-1).astype(np.float64)
    if not V:
        return bool(not T.any())
    Vr = np.stack([r["re"].reshape(-1) for r in V], axis=1).astype(np.float64)
    Vi = np.stack([r["im"].reshape(-1) for r in V], axis=1).astype(np.float64)
    m = len(V)
    vmax = max(np.abs(Vr).max(), np.abs(Vi).max())
    bound = 16.0 * 2 * m * vmax * vmax
    bound2 = (2.0 ** e) * float(np.abs(t).max()) ** 2
    assert bound < 2.0 ** 52 and bound2 < 2.0 ** 52, "exactness bound violated"
    L = Vr.shape[0]
    for s in range(0, L, block):
        sl = slice(s, min(L, s + block))
        Mre = Vr[sl] @ Vr.T + Vi[sl] @ Vi.T
        Mim = Vi[sl] @ Vr.T - Vr[sl] @ Vi.T
        Nre = np.outer(t[sl], t)
        if not (np.array_equal(16.0 * Mre, (2.0 ** e) * Nre) and not Mim.any()):
            return False
    return True


def syndrome_pi4(n, sx, sz):
    """4 * projector onto residual syndrome (sx for X^n check, sz for Z^n)."""
    return target_pi4(n, sx, sz)
