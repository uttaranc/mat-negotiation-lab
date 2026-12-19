"""Run manifests and the evidence register (DEV-10, EC-03).

Every run writes evidence/<experiment>_<YYYY-MM-DD>_<run id>/manifest.json
before it starts and completes it when it ends, and has one row in
evidence/register.sqlite.

Two kinds of result are kept apart (REP-03):
  assertions  evidence-integrity checks (isolation, determinism, matching a
              record, terminating). Any failure makes the run NOT citable.
  controls    control-acceptance results (does a control meet its limit?).
              They never affect citability: a properly executed run that shows
              a control failing is citable evidence that it fails. Failures
              are listed under unresolved_control_failures and the run's
              control_acceptance is FAILED; they are never counted as passes.
A run is citable only if its manifest is complete, the working tree was clean,
the commit is tagged, every integrity assertion passed and the policy
requirement for its class is met (Engineering Development Plan v1.0.2,
Section 11).

Usage:
    run = Run.start("E03", question="...", chapter="4", operator="uchak",
                    parameters={...}, seeds=[11], inputs=["experiments/e03.py"])
    ... do the work ...
    run.finish(outputs={"stdout": path}, assertions={"matches_record": True},
               measurements={...}, status="complete")
"""
from __future__ import annotations

import datetime as _dt
import getpass
import hashlib
import json
import os
import platform
import socket
import sqlite3
import subprocess
import sys
import uuid
from importlib import metadata
from pathlib import Path
from typing import Dict, Iterable, List, Optional

ROOT = Path(__file__).resolve().parents[1]
RUN_CLASSES = ("baseline_reproduction", "test_suite", "experiment")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _git(repo: Path, *args: str) -> Optional[str]:
    try:
        out = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def code_state(repo: Path = ROOT) -> Dict[str, object]:
    commit = _git(repo, "rev-parse", "HEAD")
    # evidence/ is excluded: a run writing its own output must not make the
    # next run in the same session look dirty.
    porcelain = _git(repo, "status", "--porcelain", "--", ".", ":(exclude)evidence")
    tags = _git(repo, "tag", "--points-at", "HEAD")
    return {
        "commit": commit,
        "tags": sorted(tags.split()) if tags else [],
        "branch": _git(repo, "rev-parse", "--abbrev-ref", "HEAD"),
        "dirty": None if porcelain is None else bool(porcelain),
        "dirty_files": porcelain.splitlines()[:50] if porcelain else [],
    }


def environment() -> Dict[str, object]:
    deps = sorted(f"{d.metadata['Name']}=={d.version}" for d in metadata.distributions() if d.metadata["Name"])
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "os": platform.platform(),
        "machine": platform.machine(),
        "host": socket.gethostname(),
        "os_user": getpass.getuser(),
        # Claimed environment only (REP-04): tools/reproduce_phase1.py verifies it separately.
        "mat_environment_claimed": os.environ.get("MAT_ENVIRONMENT", "unspecified"),
        "dependencies": deps,
        "dependencies_sha256": hashlib.sha256("\n".join(deps).encode()).hexdigest(),
    }


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


class Run:
    def __init__(self, path: Path, manifest: dict, register: Path) -> None:
        self.path, self.manifest, self.register = path, manifest, register

    @property
    def dir(self) -> Path:
        return self.path.parent

    @classmethod
    def start(cls, experiment: str, question: str, chapter: str, run_class: str = "experiment",
              operator: Optional[str] = None, parameters: Optional[dict] = None,
              seeds: Optional[List[int]] = None, inputs: Iterable[str] = (),
              policy: Optional[dict] = None, repo: Path = ROOT,
              evidence_root: Optional[Path] = None) -> "Run":
        if run_class not in RUN_CLASSES:
            raise ValueError(f"run_class must be one of {RUN_CLASSES}")
        evidence_root = evidence_root or (repo / "evidence")
        run_id = uuid.uuid4().hex[:8]
        day = _dt.date.today().isoformat()
        run_dir = evidence_root / f"{experiment.lower()}_{day}_{run_id}"
        run_dir.mkdir(parents=True, exist_ok=False)
        manifest = {
            "manifest_version": "1.0",
            "identity": {"run_id": run_id, "experiment": experiment, "question": question,
                         "chapter": chapter, "run_class": run_class,
                         "operator": operator or getpass.getuser()},
            "code": code_state(repo),
            "policy": policy or {"kind": "none"},
            "environment": environment(),
            "inputs": {"parameters": parameters or {}, "seeds": seeds or [],
                       "files": {p: sha256_file(repo / p) for p in inputs}},
            "timing": {"started_utc": _now(), "ended_utc": None},
            "outputs": {}, "assertions": {}, "controls": {}, "control_acceptance": "not_applicable",
            "unresolved_control_failures": [], "measurements": {},
            "status": "running", "citable": False, "not_citable_because": ["run not finished"],
        }
        run = cls(run_dir / "manifest.json", manifest, evidence_root / "register.sqlite")
        run._write()
        run._register()
        return run

    def finish(self, outputs: Optional[Dict[str, str]] = None, assertions: Optional[Dict[str, bool]] = None,
               measurements: Optional[dict] = None, status: str = "complete", note: str = "",
               controls: Optional[Dict[str, bool]] = None) -> dict:
        if status not in ("complete", "incomplete", "aborted"):
            raise ValueError("status must be complete, incomplete or aborted")
        m = self.manifest
        m["outputs"] = {k: {"file": str(Path(v).relative_to(self.dir)) if Path(v).is_relative_to(self.dir) else str(v),
                            "sha256": sha256_file(Path(v))} for k, v in (outputs or {}).items()}
        m["assertions"] = dict(assertions or {})
        m["controls"] = dict(controls or {})
        failed = [k for k, v in m["controls"].items() if not v]
        m["unresolved_control_failures"] = failed
        m["control_acceptance"] = ("not_applicable" if not m["controls"] else "FAILED" if failed else "PASSED")
        m["measurements"] = measurements or {}
        m["timing"]["ended_utc"] = _now()
        m["status"] = status
        m["note"] = note
        reasons = []
        if status != "complete":
            reasons.append(f"status {status}")
        if m["code"]["commit"] is None:
            reasons.append("no git commit recorded")
        if m["code"]["dirty"] is not False:
            reasons.append("working tree not clean")
        if not m["code"]["tags"]:
            reasons.append("commit not tagged")
        if not all(m["assertions"].values()):
            reasons.append("an integrity assertion failed")
        if m["identity"]["run_class"] == "experiment" and m["policy"].get("kind") != "signed_policy_file":
            reasons.append("no signed policy file (required for experiment runs from DEV-04)")
        m["citable"] = not reasons
        m["not_citable_because"] = reasons
        self._write()
        self._register()
        return m

    def _write(self) -> None:
        self.path.write_text(json.dumps(self.manifest, indent=1, sort_keys=False) + "\n", encoding="utf-8")

    def _register(self) -> None:
        m = self.manifest
        con = sqlite3.connect(self.register)
        try:
            with con:
                con.execute("""CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY, experiment TEXT, run_class TEXT, operator TEXT,
                    started_utc TEXT, ended_utc TEXT, status TEXT, commit_sha TEXT, tags TEXT,
                    dirty INTEGER, policy_kind TEXT, citable INTEGER, not_citable_because TEXT,
                    manifest_path TEXT, manifest_sha256 TEXT, superseded_by TEXT)""")
                try:
                    con.execute("ALTER TABLE runs ADD COLUMN control_acceptance TEXT")
                except sqlite3.OperationalError:
                    pass
                con.execute("""INSERT INTO runs (run_id, experiment, run_class, operator, started_utc, ended_utc, status,
                    commit_sha, tags, dirty, policy_kind, citable, not_citable_because, manifest_path,
                    manifest_sha256) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(run_id) DO UPDATE SET ended_utc=excluded.ended_utc, status=excluded.status,
                    citable=excluded.citable, not_citable_because=excluded.not_citable_because,
                    manifest_sha256=excluded.manifest_sha256""",
                    (m["identity"]["run_id"], m["identity"]["experiment"], m["identity"]["run_class"],
                     m["identity"]["operator"], m["timing"]["started_utc"], m["timing"]["ended_utc"],
                     m["status"], m["code"]["commit"], ",".join(m["code"]["tags"]),
                     None if m["code"]["dirty"] is None else int(m["code"]["dirty"]),
                     m["policy"].get("kind"), int(m["citable"]), "; ".join(m["not_citable_because"]),
                     str(self.path), sha256_file(self.path)))
                con.execute("UPDATE runs SET control_acceptance=? WHERE run_id=?",
                            (m.get("control_acceptance", "not_applicable"), m["identity"]["run_id"]))
        finally:
            con.close()


if __name__ == "__main__":
    print(json.dumps({"code": code_state(), "environment": environment()}, indent=1))
