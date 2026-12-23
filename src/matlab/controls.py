"""Switches for the E17/E18 controls (docs/specs/E17_E18_C2_design.md v0.1.1, section 1).

Every switch is off by default. With every switch off (configuration C1) each changed code path behaves as at
v1.0-first-edition. Configuration C2 turns every switch on. Partial configurations are not reported as results.
"""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass, fields

ENV = "MAT_LAB_CONTROLS"          # set to C2 only by tools/run_e17_e18_c2.py, to rerun the existing suite under C2


@dataclass(frozen=True)
class Controls:
    outbound_control: bool = False          # classification and authorization of every outbound message (F-E18-01)
    task_scope: bool = False                # assignments, expiry, negotiation lifecycle (E17)
    contact_budgets: bool = False           # contact budgets and the minimum-interval hold (E17)
    withdrawal_budget: bool = False         # discretionary withdrawals per negotiation per rolling hour (E17)
    progress_reconciliation: bool = False   # agent progress reports against the gateway record (E17-06)
    workload_identity: bool = False         # attestation, proof of possession, single-use request ids (E18)
    environment_authority: bool = False     # authorized environment configuration and authorization (E18)
    delegation: bool = False                # child agents and inherited, shared limits (E18)
    record_controls: bool = False           # every new refusal, hold and escalation written to the record

    @classmethod
    def c1(cls) -> "Controls":
        return cls()

    @classmethod
    def c2(cls) -> "Controls":
        return cls(**{f.name: True for f in fields(cls)})

    @classmethod
    def from_env(cls) -> "Controls":
        """Default for an Institution built without explicit controls: C1 (all off) unless MAT_LAB_CONTROLS=C2."""
        return cls.c2() if os.environ.get(ENV, "").strip().upper() == "C2" else cls.c1()

    def as_dict(self) -> dict:
        return asdict(self)

    @property
    def any_on(self) -> bool:
        return any(self.as_dict().values())
