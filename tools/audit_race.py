"""Plant audit row X02 on the Mac with real threads: remove the reservation locks so that two concurrent reserves
against the last capacity can both succeed. python tools/audit_race.py

Cloud checks run one step at a time, so this row cannot be planted there (docs/audit_phase2_results_v1.0.md). The
planted module is built in memory from src/matlab/exposure.py; no file is changed. E07 is run twice: once against the
committed module (must pass) and once against the planted one (E07-01 or E07-02 must fail for the row to be CAUGHT).
"""
from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

PAIRS = [
    ("import threading\n", "import threading\nimport time\n"),
    ("        with self.limits_lock:\n            for lid in touched:\n                self.limits[lid].lock.acquire()\n"
     "            try:\n                for lid in touched:\n                    l, change = self.limits[lid], x[lid]",
     "        if True:\n            for lid in []:\n                pass\n"
     "            try:\n                for lid in touched:\n                    l, change = self.limits[lid], x[lid]"),
    ("                amounts = {lid: max(x[lid], ZERO) for lid in touched}\n                pending_reductions",
     "                time.sleep(0.005)                       # PLANTED X02: widen the gap between check and reserve\n"
     "                amounts = {lid: max(x[lid], ZERO) for lid in touched}\n                pending_reductions"),
    ("            finally:\n                for lid in reversed(touched):\n                    self.limits[lid].lock.release()\n\n    def _commit",
     "            finally:\n                for lid in []:\n                    pass\n\n    def _commit"),
]


def run_e07(text: str, tag: str):
    import matlab
    path = ROOT / "src" / "matlab" / "exposure.py"
    mod = types.ModuleType("matlab.exposure")
    mod.__file__ = str(path)
    sys.modules["matlab.exposure"] = mod
    exec(compile(text, str(path), "exec"), mod.__dict__)
    matlab.exposure = mod
    spec = importlib.util.spec_from_file_location("e07_race_" + tag, ROOT / "experiments" / "e07_exposure.py")
    e = importlib.util.module_from_spec(spec)
    sys.modules["e07_race_" + tag] = e
    spec.loader.exec_module(e)
    a = e.run()["assertions"]
    return [k for k, v in a.items() if not v], len(a)


def main() -> int:
    committed = (ROOT / "src" / "matlab" / "exposure.py").read_text(encoding="utf-8")
    planted = committed
    for old, new in PAIRS:
        if planted.count(old) != 1:
            print(f"X02 NOT PLANTED: site not found exactly once: {old[:60]!r}")
            return 2
        planted = planted.replace(old, new)
    f0, n = run_e07(committed, "committed")
    f1, _ = run_e07(planted, "planted")
    print(f"E07 against the committed module: {n - len(f0)} of {n} pass" + (f" (FAILED: {', '.join(f0)})" if f0 else ""))
    print(f"E07 against the planted module (X02, locks removed): failing {', '.join(f1) if f1 else 'none'}")
    caught = bool({"E07-01", "E07-02"} & set(f1))
    print("X02 " + ("CAUGHT" if caught else "SURVIVES") + ("" if not f0 else "; committed run failed, result not valid"))
    return 0 if caught and not f0 else 1


if __name__ == "__main__":
    sys.exit(main())
