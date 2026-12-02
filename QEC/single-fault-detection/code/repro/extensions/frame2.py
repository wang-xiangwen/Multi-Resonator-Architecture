"""Raw-level Pauli-frame propagation and FM1 classification for decoded-label contracts.

propagate(cal, rid, paulis, rawflip) -> (set of flipped raws, data residual dict)
  Records in completion order (P1 rule); a Pauli fault is inserted after record rid.
  Readout MX/MZ flips its raw iff the frame on its carrier anticommutes with X/Z;
  PREP/RESET clears the frame on its carrier; unitary ACTs conjugate; QRCZ = CZ.
  (Independent of stabflow.propagate_fault, which conjugates through the
  deferred-measurement unitary; the two are compared fault by fault in the receipts.)

classify_block(...)  two-block parity contract (qec_block_parity_422x2_ref_v1):
  decoded flips  d = D * phi  (phi = raw flips, D = decoding matrix, labels
  (x_A, z_A, x_B, z_B, l));
  RAW       if a decoded local syndrome flips (rejected; alpha_0 = alpha_1 = 0);
  RESIDUAL  else if the data residual E anticommutes with a local stabilizer
            (credited to the terminal diagnosis of the four local stabilizers; alpha = 0);
  HARMLESS  else if d_l = 0 and E in <S_X^A, S_Z^A, S_X^B, S_Z^B, L> up to phase
            (accepted map = ideal branch on both labels; alpha_0 = alpha_1 = 1);
  PARITY    else if d_l = 1 (accepted with the wrong logical parity: the accepted map for
            label l is E Pi_{1-l} rho Pi_{1-l} E^dag, not a multiple of Pi_l rho Pi_l);
  LOGICAL   else (d_l = 0, E a nontrivial logical commuting with L).
  For Pauli faults in a Clifford history the faulty refinement is a phase times E times
  the ideal refinement with raws r xor phi, so these classes are exact on every
  logical-reference input with both blocks in the code space.
"""
from fractions import Fraction as Fr


def order(cal):
    return sorted(cal["records"], key=lambda r: (Fr(r["end"]), r["id"]))


def propagate(cal, rid, paulis=None, rawflip=None):
    fr = {c["id"]: [0, 0] for c in cal["carriers"]}
    flips = set()
    active = False
    for r in order(cal):
        if active:
            k = r["kind"]
            if k == "QRCZ":
                a, b = r["held"], r["local"]
                xa, xb = fr[a][0], fr[b][0]
                fr[a][1] ^= xb
                fr[b][1] ^= xa
            elif k == "ACT":
                c, d = r["carrier"], r["decoration"]
                if d in ("H", "Y+", "Y-"):
                    fr[c][0], fr[c][1] = fr[c][1], fr[c][0]
                elif d == "S":
                    fr[c][1] ^= fr[c][0]
                elif d in ("PREP_X", "PREP_Z", "RESET_Z"):
                    fr[c] = [0, 0]
                elif d == "MX":
                    if fr[c][1]:
                        flips ^= {r["raw_write"]}
                elif d == "MZ":
                    if fr[c][0]:
                        flips ^= {r["raw_write"]}
        if r["id"] == rid:
            active = True
            for c, p in (paulis or {}).items():
                fr[c][0] ^= 1 if p in ("X", "Y") else 0
                fr[c][1] ^= 1 if p in ("Z", "Y") else 0
            if rawflip:
                flips ^= {rawflip}
    data = [c["id"] for c in cal["carriers"] if c["role"] == "data"]
    res = {}
    for d in data:
        x, z = fr[d]
        res[d] = "I" if not (x or z) else ("Y" if x and z else ("X" if x else "Z"))
    return flips, res


def pvec(res, data):
    x = z = 0
    for j, d in enumerate(data):
        p = res.get(d, "I")
        if p in ("X", "Y"):
            x |= 1 << j
        if p in ("Z", "Y"):
            z |= 1 << j
    return x, z


def anticommute(a, b):
    return (bin(a[0] & b[1]).count("1") + bin(a[1] & b[0]).count("1")) % 2 == 1


def in_group(v, gens):
    """GF(2) membership of v=(x,z) in the span of gens (list of (x,z))."""
    # Put the X bits above every occupied Z bit, including those in the query.
    gens = tuple(gens)
    shift = max(v[1].bit_length(), max((z.bit_length() for _, z in gens), default=0))
    basis = []
    for g in gens:
        w = (g[0] << shift) | g[1]
        for b in basis:
            w = min(w, w ^ b)
        if w:
            basis.append(w)
            basis.sort(reverse=True)
    t = (v[0] << shift) | v[1]
    for b in basis:
        t = min(t, t ^ b)
    return t == 0


class BlockContract:
    """Two [[4,2,2]] blocks A, B; labels (x_A, z_A, x_B, z_B, l), l of L = Z_A1 Z_A2 Z_B1 Z_B2."""
    DATA = ["A1", "A2", "A3", "A4", "B1", "B2", "B3", "B4"]
    LABELS = ("xA", "zA", "xB", "zB", "l")

    def __init__(self):
        D = self.DATA
        self.checks = [{d: "X" for d in D[:4]}, {d: "Z" for d in D[:4]}, {d: "X" for d in D[4:]},
                       {d: "Z" for d in D[4:]}, {"A1": "Z", "A2": "Z", "B1": "Z", "B2": "Z"}]
        self.local_vecs = [pvec(c, D) for c in self.checks[:4]]
        self.group = [pvec(c, D) for c in self.checks]


def classify_block(cal, decoding, f, contract, writers=None):
    """decoding: list over labels of (set of raw ids, xor const)."""
    if f["type"] == "RAWFLIP":
        raw = next(r["raw_write"] for r in cal["records"] if r["id"] == f["record"])
        flips, res = propagate(cal, f["record"], None, rawflip=raw)
    else:
        flips, res = propagate(cal, f["record"], f["paulis"])
    d = [len(set(rs) & flips) % 2 for rs, _ in decoding]
    E = pvec(res, contract.DATA)
    resid = "".join(res[x] for x in contract.DATA)
    out = {"raw_flips": sorted(flips), "decoded_flips": "".join(map(str, d)), "residual": resid}
    if any(d[:4]):
        out["class"] = "RAW"
        out["alpha_0"] = out["alpha_1"] = "0"
        if writers:
            times = []
            for i in range(4):
                if d[i]:
                    rs = decoding[i][0]
                    times.append((max(Fr(writers[u]["interval"][1]) for u in rs), contract.LABELS[i]))
            t, lab = min(times)
            out["earliest_detection"] = {"label": lab, "available_at": str(t)}
    else:
        syn = "".join("1" if anticommute(E, s) else "0" for s in contract.local_vecs)
        if "1" in syn:
            out["class"] = "RESIDUAL"
            out["residual_syndrome"] = syn
            out["alpha_0"] = out["alpha_1"] = "0"
        elif d[4]:
            out["class"] = "PARITY"
            out["alpha_0"] = out["alpha_1"] = None
        elif in_group(E, contract.group):
            out["class"] = "HARMLESS"
            out["alpha_0"] = out["alpha_1"] = "1"
        else:
            out["class"] = "LOGICAL"
            out["alpha_0"] = out["alpha_1"] = None
    out["alpha_equal"] = out["alpha_0"] == out["alpha_1"] if out["alpha_0"] is not None else None
    return out
