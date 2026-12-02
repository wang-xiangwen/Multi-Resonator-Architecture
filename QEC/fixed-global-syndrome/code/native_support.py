"""Helpers for building the ordered-tree calendars."""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def durations(profile):
    return dict(zip(("ACT", "QRCZ", "IN", "RETURN"), profile, strict=True))


def local_starts(case, a, b):
    """Relative dates for the original colored data word (Appendix J)."""
    starts = {}
    for j, chunk in enumerate(case["chunks"]):
        w = len(chunk)
        special = bool(w % 2 and not case["node_charges"][j] & 2)
        for q, z_first in zip(chunk, case["Z_first_flags"][j], strict=True):
            if not z_first:
                starts[f"data.preH.{q}"] = 0
        origin = a
        if special:
            starts[f"data.CZ.Z.{j}.0"] = 0
            starts[f"data.preH.{chunk[0]}"] = b
            starts[f"data.CZ.X.{j}.0"] = b + a
            starts[f"data.postH.{chunk[0]}"] = 2*b + a
            origin = 2*b + 2*a
        bulk = range(int(special), w - 2)
        for ell, i in enumerate(bulk):
            x_start = origin + ell*b
            starts[f"data.CZ.X.{j}.{i}"] = x_start
            starts[f"data.postH.{chunk[i]}"] = x_start + b
            starts[f"data.CZ.Z.{j}.{i}"] = x_start + b + a
        tail = origin + (len(bulk) + 1)*b + a if bulk else origin
        u, v = w - 2, w - 1
        starts[f"data.CZ.Z.{j}.{u}"] = starts[f"data.CZ.X.{j}.{v}"] = tail
        starts[f"data.preH.{chunk[u]}"] = starts[f"data.postH.{chunk[v]}"] = tail + b
        starts[f"data.CZ.X.{j}.{u}"] = starts[f"data.CZ.Z.{j}.{v}"] = tail + b + a
        starts[f"data.postH.{chunk[u]}"] = tail + 2*b + a
    return starts
