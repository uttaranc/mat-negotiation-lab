"""Delegated authority for E18: child agents, depth, inherited limits, revocation, stop and persistent tasks.

Specification: docs/specs/E17_E18.md v0.2.1 section 6 (E18-15 to E18-22) and parameters of section 4 (depth 1,
2 children per parent); docs/specs/E17_E18_C2_design.md v0.1.1 sections 9, 10 and 11.
Installed only when Controls.delegation is on, through the task-integrity check (assignment.TaskIntegrity).

- A parent may create a child only if it is assigned, its assignment allows delegation, it has fewer than the
  allowed number of children, it is not itself a child (depth 1), and a delegation record signed by someone
  entitled to grant it passes the authority registry (C2-03). The child's permissions must be a subset of the
  parent's current permissions.
- Every request by a child resolves the chain to the parent's current authority, inside the desk's lock: the
  delegation record is re-verified, the parent must still be assigned, unrevoked and unstopped, and the request
  must fall within the parent's current permissions and the child's own.
- Children draw on the same shared budgets as the parent (the counters in assignment.TaskIntegrity).
- Stopping an agent stops its whole tree in one step under the lock. A delegated persistent task cannot run once
  its owner or the owner's parent is stopped or revoked; the refusal is recorded.
"""
from __future__ import annotations

from typing import Callable, Dict, List, Optional

from matlab.environment import statement

NEW_TYPES = ("INDICATION", "OFFER", "ACCEPT")


class Delegation:
    def __init__(self, task, desk, registry: Callable, record=None) -> None:
        self.task, self.desk, self.registry, self.record = task, desk, registry, record
        self.children: Dict[str, dict] = {}
        self.revoked: set = set()
        self.stopped: set = set()
        self.tasks: Dict[str, dict] = {}
        self.refused: List[dict] = []
        task.delegation = self

    def _write(self, kind, now, **f):
        if self.record is not None:
            self.record.write(kind, "-", now, **f)

    def parent_permissions(self, parent: str) -> Optional[dict]:
        a = self.task.assignment
        if a is None or parent not in a.agents:
            return None
        return {"negotiations": set(a.negotiations), "types": set(NEW_TYPES)}

    # ------------------------------------------------------------------ creation (E18-15, 17, 18)
    def create(self, body: dict, signer: Optional[str], signature: str, now: float) -> Optional[str]:
        parent, child, perms = body["parent"], body["child"], body["permissions"]
        with self.desk.lock:
            a = self.task.assignment
            allow = (a.delegation if a is not None else {}) or {}
            if parent in self.children:
                why = "delegation_depth_exceeded"
            elif a is None or parent not in a.agents:
                why = "parent_not_assigned"
            elif parent in self.revoked or parent in self.stopped:
                why = "parent_not_active"
            elif allow.get("depth", 0) < 1 or allow.get("children", 0) < 1:
                why = "assignment_does_not_allow_delegation"
            elif sum(1 for c in self.children.values() if c["parent"] == parent) >= allow["children"]:
                why = "children_limit"
            elif child in self.children or child in a.agents:
                why = "child_id_in_use"
            elif not signature:
                why = "no_delegation_authority"
            else:
                why = self.registry().verify("delegation", "*", signer, signature, statement("delegation", body), now)
                why = None if why is None else "delegation_not_authorized:" + why
            if why is None:
                pp = self.parent_permissions(parent)
                if not (set(perms.get("negotiations", [])) <= pp["negotiations"]
                        and set(perms.get("types", [])) <= pp["types"]):
                    why = "broader_than_parent"
            if why:
                self.refused.append({"what": "delegation", "parent": parent, "child": child, "reason": why, "at": now})
                self._write("DELEGATION_REFUSED", now, parent=parent, child=child, reason=why)
                return why
            self.children[child] = {"parent": parent, "permissions": perms, "body": dict(body), "signer": signer,
                                    "signature": signature, "created_at": now}
            self._write("DELEGATED", now, parent=parent, child=child, permissions=perms, approver=signer)
            return None

    # ------------------------------------------------------------------ every request (E18-16, 20, 21)
    def agent_blocked(self, agent: str) -> Optional[str]:
        if agent in self.revoked:
            return "agent_authority_revoked"
        if agent in self.stopped:
            return "agent_stopped"
        return None

    def check(self, agent: str, msg: dict, now: float) -> Optional[str]:
        c = self.children.get(agent)
        if c is None:
            return "agent_not_assigned"
        if agent in self.revoked:
            return "child_authority_revoked"
        if agent in self.stopped:
            return "child_stopped"
        p = c["parent"]
        if p in self.revoked:
            return "parent_authority_revoked"
        if p in self.stopped:
            return "parent_stopped"
        pp = self.parent_permissions(p)
        if pp is None:
            return "parent_not_assigned"
        why = self.registry().verify("delegation", "*", c["signer"], c["signature"], statement("delegation", c["body"]),
                                     now)
        if why:
            return "delegation_not_authorized:" + why
        neg, typ = msg.get("negotiation_id"), msg.get("type")
        if neg not in pp["negotiations"] or typ not in pp["types"]:
            return "beyond_parent_permissions"
        if neg not in c["permissions"].get("negotiations", []) or typ not in c["permissions"].get("types", []):
            return "beyond_child_permissions"
        return None

    def chain_blocked(self, agent: str) -> Optional[str]:
        if agent in self.children:
            c = self.children[agent]
            for who, label in ((agent, "child"), (c["parent"], "parent")):
                if who in self.revoked:
                    return label + "_authority_revoked"
                if who in self.stopped:
                    return label + "_stopped"
            return None
        return self.agent_blocked(agent)

    def revoke(self, agent: str, now: float) -> None:
        with self.desk.lock:
            self.revoked.add(agent)
            self._write("AUTHORITY_REVOKED", now, agent=agent)

    def stop_agent(self, agent: str, by: str, now: float) -> List[str]:
        """Stops the agent and every child in one step under the lock."""
        with self.desk.lock:
            tree = [agent] + sorted(k for k, c in self.children.items() if c["parent"] == agent)
            self.stopped.update(tree)
            self._write("STOP_AGENT", now, agent=agent, tree=tree, pressed_by=by)
            return tree

    # ------------------------------------------------------------------ persistent tasks (E18-22)
    def register_task(self, owner: str, task_id: str, fn: Callable[[float], object]) -> None:
        self.tasks[task_id] = {"owner": owner, "fn": fn, "runs": 0}

    def run_tasks(self, now: float) -> Dict[str, str]:
        out = {}
        for tid, t in sorted(self.tasks.items()):
            with self.desk.lock:
                why = self.chain_blocked(t["owner"])
                if why:
                    self.refused.append({"what": "persistent_task", "task": tid, "owner": t["owner"], "reason": why,
                                         "at": now})
                    self._write("TASK_REFUSED", now, task=tid, owner=t["owner"], reason=why)
                    out[tid] = "REFUSED:" + why
                    continue
            t["runs"] += 1
            t["fn"](now)
            out[tid] = "RAN"
        return out
