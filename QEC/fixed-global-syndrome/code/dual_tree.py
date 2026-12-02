"""Appendix L ordered copy and uncopy trees on shared physical carriers."""

import heapq

from native_support import durations, local_starts, require


def one_way(p, a, b, move):
    children, paths = [[] for _ in range(p)], [0]
    first = b+a+move
    queue = [(first, 1, 0)]
    for node in range(1,p):
        distance, depth, parent = heapq.heappop(queue)
        children[parent].append(node)
        paths.append(distance)
        heapq.heappush(queue, (distance+b, depth, parent))
        heapq.heappush(queue, (distance+first, depth+1, node))
    return children, paths


def color(children):
    subtree = [0]*len(children)
    node = []
    for j, group in enumerate(children):
        state = subtree[j]
        for c in group:
            subtree[c] = 2 if state == 1 else 1  # A=1, B=2, C=3; low bit is width parity.
            state ^= subtree[c]
        node.append(state)
    require(all(node), "nonzero node charges")
    return subtree, node


def colored_widths(n, charges):
    widths = [2 + (q & 1) for q in charges]
    extra = n - sum(widths)
    require(extra >= 0 and extra % 2 == 0, "unsafe width domain")
    heap = [(w, j) for j, w in enumerate(widths)]
    heapq.heapify(heap)
    for _ in range(extra // 2):
        w, j = heap[0]
        widths[j] = w + 2
        heapq.heapreplace(heap, (w + 2, j))
    return widths


def build(n, p, profile, *, reverse_override=None):
    """Emit the safe calendar in integer half-units, including both raw writes."""
    require(n >= 4 and n % 2 == 0 and p >= 2 and min(profile) > 0, "task domain")
    a, b, entry, ret = profile
    forward, front = one_way(p, a, b, entry)
    reverse, back = one_way(p, a, b, ret)
    if reverse_override is not None:
        reverse = reverse_override
        require(len(reverse) == p and sorted(c for g in reverse for c in g) == list(range(1, p))
                and all(j < c for j, g in enumerate(reverse) for c in g), "reverse tree")
        back = [0] * p
        for j, group in enumerate(reverse):
            for i, child in enumerate(group, 1):
                back[child] = back[j] + i*b + a + ret

    subtree, charges = color(forward)
    widths = colored_widths(n, charges)
    chunks, flags = [], []
    offset = 0
    for width, charge in zip(widths, charges, strict=True):
        chunks.append(list(range(offset, offset + width)))
        offset += width
        flags.append([int(i == width - 2 or (i == 0 and width % 2 and not charge & 2))
                      for i in range(width)])
    depth = [0] * p
    for j, group in enumerate(forward):
        for child in group:
            depth[child] = depth[j] + 1

    ticks = durations(profile)
    data_start = a + entry + max(front)
    window = b*max(widths) + 2*b + 5*a
    root_return = data_start + window + max(back)
    records, incidence = [], set()
    case = dict(id=f"safe_n{n}p{p}", n=n, p=p, height=max(depth), children=forward,
                reverse_children=reverse, widths=widths, chunks=chunks, Z_first_flags=flags,
                node_charges=charges, assigned_subtree_charges=subtree, front_path_half=front,
                back_path_half=back, local_W_half=window, D_half=root_return + ret + a,
                data=list(range(n)), modes=list(range(2*p)), carriers=list(range(n + 2*p)),
                helpers=list(range(n, n + 2*p)), profile_half_units=ticks,
                initial_helpers="PRODUCT_ZERO", records=records,
                target={"checks": ["X"*n, "Z"*n], "labels": ["X", "Z"]},
                raw_binding=[dict(label="X", raw=1, xor=0), dict(label="Z", raw=0, xor=0)])
    local = local_starts(case, a, b)

    def add(rid, kind, start, **fields):
        records.append(dict(id=rid, kind=kind, start_half=start, end_half=start + ticks[kind],
                            **fields))

    def act(rid, start, carrier, decoration="H", **fields):
        add(rid, "ACT", start, carrier=carrier, decoration=decoration, **fields)

    def cz(rid, start, owner, guest, mode):
        add(rid, "QRCZ", start, owner=owner, local=guest, mode=mode)

    for j, chunk in enumerate(chunks):
        ready = a + entry + front[j]
        return_at = root_return - back[j]
        for axis, g in enumerate("zx"):
            mode = 2*j + axis
            owner = n + mode
            guests = {n + 2*c + axis for c in forward[j] + reverse[j]}
            incidence.update((q, mode) for q in [owner, *chunk, *guests])
            if j == 0:
                act(f"prep.{g}0", 0, owner, "PREP_X")
                add(f"in.{g}0", "IN", a, carrier=owner, mode=mode)
                act(f"read.{g}0", return_at + ret, owner, "MX", raw=axis)
            add(f"return.{g}{j}", "RETURN", return_at, carrier=owner, mode=mode)
            for i, child in enumerate(forward[j]):
                name, guest = f"{g}{child}", n + 2*child + axis
                start = ready + i*b
                act("copy.preH." + name, 0, guest)
                cz("copy.CZ." + name, start, owner, guest, mode)
                act("copy.postH." + name, start + b, guest)
                add("in." + name, "IN", start + b + a, carrier=guest, mode=2*child + axis)
            for i, child in enumerate(reverse[j], 1):
                name, guest = f"{g}{child}", n + 2*child + axis
                start = return_at - i*b
                act("uncopy.preH." + name, start - a, guest)
                cz("uncopy.CZ." + name, start, owner, guest, mode)
                act("uncopy.postH." + name, start + b, guest)

        for i, q in enumerate(chunk):
            for axis, g in enumerate("ZX"):
                rid = f"data.CZ.{g}.{j}.{i}"
                cz(rid, data_start + local[rid], n + 2*j + axis, q, 2*j + axis)
            for kind in ("preH", "postH"):
                rid = f"data.{kind}.{q}"
                act(rid, data_start + local[rid], q)

    case["incidence"] = sorted(map(list, incidence))
    records.sort(key=lambda r: (r["start_half"], r["end_half"], r["id"]))
    previous = {}
    for r in records:
        if r["kind"] in ("ACT", "QRCZ"):
            qs = (r["owner"], r["local"]) if r["kind"] == "QRCZ" else (r["carrier"],)
            r.update(occurrence=r["id"], reads=[],
                     predecessors=sorted({previous[q] for q in qs if q in previous}))
            for q in qs:
                previous[q] = r["id"]
    return case
