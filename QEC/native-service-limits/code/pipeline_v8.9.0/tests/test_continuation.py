from fractions import Fraction
from math import inf

import pytest

from i1v890.canon import SpecError, read_json, write_json
from i1v890.checkpoint import Checkpoint
from i1v890.idle_energy import _zero_on_encoded_aux_input, quiet_bounds


def test_checkpoint_round_trip_and_plan_mismatch(tmp_path):
    path = tmp_path / "chunks"
    plan = {"member": "test", "tasks": [([0], 0)]}
    task = ([0], 0)
    chunk = {
        "groups": {0: {"native_ops": 2}},
        "residency": {"P_i": {1: 2}, "P_b": {}, "int_window": [inf, -inf]},
    }

    store = Checkpoint(path, plan, resume=False)
    assert not store.exists(task)
    store.save(task, chunk)
    assert Checkpoint(path, plan, resume=True).load(task) == chunk
    with pytest.raises(SpecError, match="different plan"):
        Checkpoint(path, {"member": "different"}, resume=True)

    file = path / "groups-00000-00000.json.gz"
    data = read_json(file)
    data["payload"]["result"]["groups"]["0"]["native_ops"] = 3
    write_json(file, data)
    with pytest.raises(SpecError, match="corrupt"):
        store.load(task)


def test_quiet_energy_bounds_and_exact_input():
    weights = {1: 1, 2: 2}
    assert quiet_bounds(weights, Fraction(1, 4), 0) == (0, 0)
    # x=1 and x=2 give [1/2,1] and [2/3,1] before the count/2 factors.
    assert quiet_bounds(weights, Fraction(1, 4), 1) == (Fraction(11, 12), Fraction(3, 2))


def test_first_int_witness_uses_auxiliary_preparation_or_initial_state():
    # The complete INT conjugates X_data to X_data Z_aux. Pulling it through
    # the earlier auxiliary rotation gives a transverse Pauli on initial |0>.
    gates = [
        (0, 1, "ACT", (1,), -1, "Y_MINUS"),
        (1, 1, "INT", (0, 1), 0, ""),
    ]
    witness = _zero_on_encoded_aux_input({0: "X"}, gates, {0}, 2)
    assert witness["carrier"] == 1
    assert witness["pauli"] == "X"
    assert witness["support_area_ticks"] == {"data": 2, "aux": 2}
    assert _zero_on_encoded_aux_input({0: "Z"}, gates, {0}, 2) is None


def test_partial_int_support_can_exceed_the_full_pullback_support():
    # The final XZ pulls through full CZ to X alone. The auxiliary
    # remains in the support during the running CZ, before that limit.
    gates = [
        (0, 1, "ACT", (0,), -1, "PREP_Z"),
        (2, 1, "INT", (0, 1), 0, ""),
    ]
    witness = _zero_on_encoded_aux_input({0: "X", 1: "Z"}, gates, {0}, 3)
    assert witness["reason"] == "zero Pauli expectation after preparation"
    assert witness["support_area_ticks"] == {"data": 2, "aux": 1}


def test_fullcycle_cli_retries_with_fewer_workers_from_the_checkpoint(tmp_path, monkeypatch):
    from i1v890 import fullcycle
    from i1v890.__main__ import main

    calls = []

    def run(out, spec, workers, chunk_size, log, *, verify, only_groups, resume):
        calls.append((workers, resume))
        if not resume:
            (out / "chunks").mkdir()
            (out / "chunks" / "plan.json").write_text("{}", encoding="utf-8")
            raise MemoryError
        return {"status": "PASS"}

    monkeypatch.setattr(fullcycle, "run_full", run)
    out = tmp_path / "m24"
    assert main(["fullcycle", "--member", "M24", "--chunk", "2", "--out", str(out)]) == 0
    assert calls == [(2, False), (1, True)]
    assert "resuming from validated checkpoints" in (out / "log.txt").read_text(encoding="utf-8")
