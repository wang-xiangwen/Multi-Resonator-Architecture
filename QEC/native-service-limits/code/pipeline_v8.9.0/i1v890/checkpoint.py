"""Resume native replay from complete, individually checked group chunks."""
from contextlib import contextmanager
from math import inf
import os

from .canon import identity, read_json, require, write_json

SCHEMA = "i1-v8.9.0-fullcycle-checkpoint-v1"


@contextmanager
def run_lock(out):
    # The operating system releases this lock even when a run is interrupted.
    path = out.parent / ("." + out.name + ".fullcycle.lock")
    with path.open("a+b") as stream:
        if os.name == "nt":
            import msvcrt
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def _write_atomic(path, value):
    temp = path.with_name(path.stem + ".tmp" + path.suffix)
    write_json(temp, value)
    temp.replace(path)


class Checkpoint:
    def __init__(self, path, plan, *, resume):
        self.path = path
        self.plan_id = identity(SCHEMA, plan)
        header = path / "plan.json"
        if resume:
            require(header.is_file(), SCHEMA, "checkpoint plan is missing", path=header)
            saved = read_json(header)
            require(saved.get("id") == self.plan_id and identity(SCHEMA, saved["plan"]) == self.plan_id,
                    SCHEMA, "checkpoint belongs to a different plan or executable source")
        else:
            path.mkdir()
            _write_atomic(header, {"id": self.plan_id, "plan": plan})

    def _chunk(self, task):
        ids, _ = task
        return self.path / f"groups-{ids[0]:05d}-{ids[-1]:05d}.json.gz"

    def exists(self, task):
        return self._chunk(task).is_file()

    def save(self, task, result):
        agg = result["residency"]
        lo, hi = agg["int_window"]
        if lo == inf:
            lo, hi = None, None
        payload = {
            "plan_id": self.plan_id,
            "task": list(task),
            "result": {**result, "residency": {**agg, "int_window": [lo, hi]}},
        }
        _write_atomic(self._chunk(task), {"sha256": identity(SCHEMA, payload), "payload": payload})

    def load(self, task):
        entry = read_json(self._chunk(task))
        payload = entry["payload"]
        require(entry["sha256"] == identity(SCHEMA, payload) and payload["plan_id"] == self.plan_id
                and payload["task"] == list(task),
                SCHEMA, "checkpoint chunk is corrupt or belongs to a different group",
                path=self._chunk(task))
        result = payload["result"]
        result["groups"] = {int(k): row for k, row in result["groups"].items()}
        require(sorted(result["groups"]) == task[0], SCHEMA, "checkpoint chunk has wrong group records",
                path=self._chunk(task))
        agg = result["residency"]
        for key in ("P_b", "P_i"):
            agg[key] = {int(i): count for i, count in agg[key].items()}
        if agg["int_window"][0] is None:
            agg["int_window"] = [inf, -inf]
        return result
