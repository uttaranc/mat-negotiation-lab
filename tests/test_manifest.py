"""The run-manifest generator records what the plan requires (DEV-10, EC-03)."""
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.manifest import Run  # noqa: E402

REQUIRED = {"identity", "code", "policy", "environment", "inputs", "timing", "outputs",
            "assertions", "measurements", "status", "citable", "not_citable_because"}


def _start(tmp_path, **kw):
    (tmp_path / "input.txt").write_text("x", encoding="utf-8")
    return Run.start("T01", question="q", chapter="0", run_class=kw.pop("run_class", "test_suite"),
                     operator="tester", parameters={"a": 1}, seeds=[11], inputs=["input.txt"],
                     repo=tmp_path, evidence_root=tmp_path / "evidence", **kw)


def test_manifest_written_before_work_and_completed_after(tmp_path):
    run = _start(tmp_path)
    first = json.loads(run.path.read_text(encoding="utf-8"))
    assert REQUIRED <= set(first) and first["status"] == "running" and first["citable"] is False
    out = run.dir / "out.txt"
    out.write_text("result", encoding="utf-8")
    m = run.finish(outputs={"out": out}, assertions={"ok": True})
    assert m["status"] == "complete" and m["timing"]["ended_utc"]
    assert m["outputs"]["out"]["file"] == "out.txt" and len(m["outputs"]["out"]["sha256"]) == 64
    assert len(m["inputs"]["files"]["input.txt"]) == 64 and m["inputs"]["seeds"] == [11]


def test_run_outside_a_clean_tagged_commit_is_not_citable(tmp_path):
    m = _start(tmp_path).finish(assertions={"ok": True})
    assert m["citable"] is False
    assert "no git commit recorded" in m["not_citable_because"]


def test_failed_assertion_and_missing_policy_are_recorded(tmp_path):
    m = _start(tmp_path, run_class="experiment").finish(assertions={"ok": False})
    reasons = " ".join(m["not_citable_because"])
    assert "an integrity assertion failed" in reasons and "signed policy" in reasons


def test_register_row_tracks_the_run(tmp_path):
    run = _start(tmp_path)
    run.finish(assertions={"ok": True})
    con = sqlite3.connect(tmp_path / "evidence" / "register.sqlite")
    rows = con.execute("SELECT run_id, status, citable FROM runs").fetchall()
    con.close()
    assert rows == [(run.manifest["identity"]["run_id"], "complete", 0)]


def test_a_failed_control_is_recorded_but_never_makes_the_run_uncitable(tmp_path):
    """REP-03: evidence that a control fails is still evidence."""
    m = _start(tmp_path).finish(assertions={"integrity_ok": True},
                                controls={"leak_within_limit": False, "budget_holds": True})
    assert m["control_acceptance"] == "FAILED"
    assert m["unresolved_control_failures"] == ["leak_within_limit"]
    assert not any("control" in r for r in m["not_citable_because"])


def test_all_controls_passing_is_recorded_as_passed(tmp_path):
    m = _start(tmp_path).finish(assertions={"integrity_ok": True}, controls={"a": True})
    assert m["control_acceptance"] == "PASSED" and m["unresolved_control_failures"] == []
