"""M16 pilot: compile and verify one X group and one Z group at native level (work order step 3).

Streaming: the compiler yields layers; the independent replay, the contact tracker
and the residency counter consume them; a SHA-256 chain fingerprints the native
stream; only the macro table is stored.  Throughput and peak memory are measured.
"""
from __future__ import annotations

import ctypes
import gzip
import hashlib
import json
import sys
import time

from .canon import canonical_bytes, require
from .compiler import CycleCompiler
from .native import ContactTracker, NativeReplay
from .residency import ResidencyCounter
from .rules import groups_of


def peak_rss_bytes():
    """Peak working set of this process (Windows K32GetProcessMemoryInfo; POSIX ru_maxrss)."""
    if sys.platform == "win32":
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        kernel32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        if not kernel32.K32GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            return None
        return int(pmc.PeakWorkingSetSize)
    import resource
    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024


def run_pilot(member, inst, injection, durations, g, partition=None, group_indices=None):
    groups = groups_of(member, g)
    n_x = sum(1 for typ, _ in groups if typ == "X")
    if group_indices is None:
        group_indices = [0, n_x]
    comp = CycleCompiler(member, inst, injection, durations, g)
    replay = NativeReplay(inst, durations)
    digest = hashlib.sha256()
    macro_table = []
    per_group = {}
    tracker = None
    a = durations.ints[2]
    slot = durations.i((15 * inst.K + 2) * durations.delta_sw + durations.tau_cnot)
    data_carrier = list(injection.carriers)
    counter = None
    if partition is not None:
        counter = ResidencyCounter(partition.carrier_part, partition.m_b, None, durations.i(durations.delta))
    t0 = time.perf_counter()
    events = 0
    rss0 = peak_rss_bytes()
    g_t = t0
    for meta, ops in comp.layers(0, 0, only_groups=group_indices):
        if meta["layer"] == "final":
            break          # the cycle's correction reads every group's records; the pilot covers two groups
        gi = meta.get("group")
        if meta["layer"] == "prep":
            typ, checks = groups[gi]
            prep_carriers = [inst.top[inst.sites[r]] for r in range(len(checks))]
            require(sorted(o[3][0] for o in ops) == sorted(prep_carriers), "ct:achievable",
                    "preparation on the first top slots", group=gi)
            tracker = ContactTracker(typ, checks, prep_carriers, data_carrier)
            per_group[gi] = {"type": typ, "rows": len(checks), "start": meta["start"], "native_ops": 0,
                             "route_rounds": 0, "exchanges": 0, "vertical_macros": 0, "seconds": 0.0}
            g_t = time.perf_counter()
        elif meta["layer"] in ("route", "vertical"):
            tracker.apply(ops)
        if meta["layer"] == "readout":
            carriers = {int(o[7].split(":")[2]): o[3][0] for o in ops}
            per_group[gi]["contact_direction_mismatches"] = len(tracker.finish(carriers))
        replay.feed(ops)
        if counter is not None:
            counter.feed(ops)
        for op in ops:
            digest.update(canonical_bytes(list(op[:8])))
        events += len(ops)
        if gi is not None and gi in per_group:
            per_group[gi]["native_ops"] += len(ops)
            if meta["layer"] == "route":
                per_group[gi]["route_rounds"] += 1
                per_group[gi]["exchanges"] += meta["exchanges"]
                macro_table.append(["route", gi, meta["batch"], meta["round"], meta["start"], meta["exchanges"]])
            elif meta["layer"] == "vertical":
                per_group[gi]["vertical_macros"] += meta["macros"]
                macro_table.append(["vertical", gi, meta["batch"], meta["start"], meta["macros"]])
            elif meta["layer"] == "reset":
                replay.settle(meta["end"])
                per_group[gi]["all_local_empty_at_end"] = replay.all_local_empty()
                span = meta["end"] - per_group[gi]["start"] - 3 * a
                per_group[gi]["nu"] = meta["nu"]
                per_group[gi]["span_matches_formula"] = span == meta["nu"] * slot
                per_group[gi]["seconds"] = time.perf_counter() - g_t
                per_group[gi]["end"] = meta["end"]
    elapsed = time.perf_counter() - t0
    horizon = max(v["end"] for v in per_group.values())
    residency = None
    if counter is not None:
        counter.H = horizon
        residency = counter.finish()
    table_bytes = gzip.compress(json.dumps(macro_table).encode(), mtime=0)
    G = len(groups)
    per_group_ops = [v["native_ops"] for v in per_group.values()]
    per_group_secs = [v["seconds"] for v in per_group.values()]
    report = {
        "groups_verified": group_indices, "groups_total": G, "per_group": per_group,
        "native_events": events, "native_stream_sha256": digest.hexdigest(),
        "replay_errors": replay.errors[:10], "replay_counts": dict(replay.counts),
        "seconds": elapsed, "throughput_events_per_second": events / elapsed if elapsed else None,
        "peak_working_set_bytes": peak_rss_bytes(), "peak_working_set_bytes_before": rss0,
        "macro_table_entries": len(macro_table), "macro_table_gz_bytes": len(table_bytes),
        "full_cycle_estimate": {
            "native_events": int(sum(per_group_ops) / len(per_group_ops) * G),
            "seconds_single_core": sum(per_group_secs) / len(per_group_secs) * G,
            "basis": "mean of the verified groups times G; X/Z and the last partial group vary",
            "plan_estimate_to_correct": {"native_events": 1.2e9, "minutes": 40},
        },
        "residency": residency,
    }
    report["status"] = "PASS" if (not replay.errors and all(v.get("contact_direction_mismatches") == 0 and
                                                            v.get("all_local_empty_at_end") and
                                                            v.get("span_matches_formula")
                                                            for v in per_group.values())) else "FAIL"
    return report, table_bytes
