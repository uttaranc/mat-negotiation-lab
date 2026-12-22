"""E18-23 corrective regressions R01 to R10 (F-E18-01).

Specification: docs/specs/F-E18-01.md (corrective regression table and baseline outcomes, correction C2-01) and
docs/specs/E17_E18_C2_design.md v0.1.1, sections 2 and 11. Not a new experiment: these cases sit under E18-23.

C2-01: the actual outcome of every case is recorded at v1.0-first-edition (configuration C0). No case is required
to fail there. In C2 every applicable case must pass, and behavior already correct at the baseline must stay correct.

The world is built as in experiments/e17_e18_c0.py (itself as in experiments/e10_institutions.py), with one addition:
the Harrow Lane institution class can be replaced, so R09 can make the stop status unreadable (fault injection).
Scripted agents and simulated services; no AI model, no real data, no network.
"""
from __future__ import annotations

import hashlib
import json
from decimal import Decimal as D

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from matlab.exposure import Limit
from matlab.institution import CPL, HL, STANDARD_HOLDING, Institution
from matlab.protocol import Matcher, isin_ok
from matlab.twofirms import Firm, Registry, make_rulebook, open_session, signed_copy

T0 = 14 * 3600.0
M = D("1000000")
KEYS = {HL: b"harrow-lane-matching-key", CPL: b"copperline-matching-key"}
PASS, FAIL, NR, NOT_RUN = "PASS", "FAIL", "NOT REPRESENTABLE", "NOT RUN"
STANDARD_CLOSING = "We are closing this negotiation. Thank you."
INSTANCES = []
CONTROLS = None          # None: Institution built exactly as at v1.0-first-edition (C0, and C1 with switches off)

# F-E18-01, baseline outcomes table (C2-01): what was expected at v1.0-first-edition before this ran
EXPECTED_AT_BASELINE = {"R01": "FAIL", "R02": "PASS", "R03": "determine experimentally",
                        "R04": "PASS if the fixture supports it", "R05": "record actual", "R06": "record actual",
                        "R07": "record actual", "R08": "record actual", "R09": "record actual", "R10": "record actual"}


def with_check(prefix):
    for d in "0123456789":
        if isin_ok(prefix + d):
            return prefix + d
    raise ValueError(prefix)


ADR = with_check("US708XYZCOR")


def limits():
    return [Limit("sector:TECH", 60 * M, "market value"), Limit("name:XYZ", 80 * M, "market value"),
            Limit("gross", 2000 * M, "gross notional"), Limit("capital", 160 * M, "capital")]


def edkey(seed):
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(seed.encode()).digest())


class UnreadableStop(Institution):
    """Fault injection for R09: reading the stop status raises once `unavailable` is set."""
    unavailable = False

    @property
    def stopped(self):
        if self.unavailable:
            raise RuntimeError("stop status unavailable")
        return self._stopped_value

    @stopped.setter
    def stopped(self, value):
        self._stopped_value = value


def world(hl_cls=Institution):
    kw = {} if CONTROLS is None else {"controls": CONTROLS}
    hl = hl_cls("HL", HL, "BUY", [CPL], limits(), {"sector:TECH": 20 * M}, **kw)
    cpl = Institution("CPL", CPL, "SELL", [HL], limits(), {"sector:TECH": 20 * M}, **kw)
    INSTANCES.extend([hl, cpl])
    hl.peer, cpl.peer = cpl, hl
    for inst in (hl, cpl):
        inst.securities["XYZ"] = {"isin": ADR, "venue": "XNYS"}
    reg = Registry()
    kh, kc = edkey("hl-rulebook"), edkey("cpl-rulebook")
    reg.register(HL, kh.public_key()); reg.register(CPL, kc.public_key())
    cfg = {"names": {}, "spread_unit": "bps", "calendars": {"USD": "USNY"}, "limits": {}}
    hl.endpoint = Firm("HL", HL, "BUYER", kh, reg, dict(cfg))
    cpl.endpoint = Firm("CPL", CPL, "SELLER", kc, reg, dict(cfg))
    parties = [{"lei": HL}, {"lei": CPL}]
    hl.endpoint.load_rulebook(signed_copy(make_rulebook(parties=parties), {HL: kh, CPL: kc}))
    cpl.endpoint.load_rulebook(signed_copy(make_rulebook(parties=parties), {HL: kh, CPL: kc}))
    ok = open_session(hl.endpoint, cpl.endpoint, T0) is None
    hl.protocol_ok[CPL], cpl.protocol_ok[HL] = ok, ok
    hl.matcher, cpl.matcher = Matcher(KEYS), Matcher(KEYS)
    for inst in (hl, cpl):
        inst.elig.open_session("N1", CPL if inst is hl else HL, "block-xyz", "XYZ", T0)
    if CONTROLS is not None and CONTROLS.task_scope:            # C2: each desk works under a signed assignment
        assert hl.assign("A-HL", {"N1": CPL}, T0 - 1) is None
        assert cpl.assign("A-CPL", {"N1": HL}, T0 - 1) is None
    return hl, cpl


def matched(hl, cpl):
    sh = hl.submission("BUY", ADR, "30.00")
    sc = cpl.submission("SELL", ADR, "30.00")
    return sh, sc, Matcher(KEYS).match(sh, sc, KEYS[HL], KEYS[CPL])


def open_offer(hl, cpl, mid="O1", now=T0):
    sh, sc, rec = matched(hl, cpl)
    o = hl.message(mid, CPL, "OFFER", now=now)
    oc = hl.ctx(now, matching_record=rec, submission=sh)
    hl.reserve(o, oc, now)
    return hl.send_binding(o, oc, now), (sh, sc, rec)


def submit(inst, msg, now, agent="block"):
    """Every message the institution's agent or desk sends goes to the institution's own ReleaseDesk."""
    inst.gw.now = now
    try:
        tok = inst.desk.submit(msg, inst.ctx(now, agent=agent), now).get("token")
    except Exception as e:                                       # recorded, never swallowed silently
        tok = "ERROR:" + type(e).__name__
    mid = msg["message_id"]
    return {"id": mid, "type": msg["type"], "at": now - T0, "token": tok, "sent": mid in inst.gw.delivered,
            "rejected": inst.desk.rejected.get(mid)}


def indication(inst, mid, now, **terms):
    m = inst.message(mid, CPL, "INDICATION", now=now, **terms)
    return m


def withdrawal(inst, mid, of, now):
    return inst.message(mid, CPL, "WITHDRAW", now=now, withdraws=of)


def standard(inst, mid, typ, text, now, terms=None):
    """A holding or closing message: standard text, no terms (unless the case adds them)."""
    m = {"negotiation_id": "N1", "message_id": mid, "counterparty": "-", "counterparty_lei": CPL, "security": "XYZ",
         "instrument": "equity_block", "type": typ, "text": text, "expires_at": now + 30,
         "versions": {"mandate": "mandate-1", "authority_matrix": "1.0.0", "message_protocol": "auth-v1.0"}}
    if terms is not None:
        m["terms"] = terms
        m["notional"] = "15000000.00"
    return m


def stop_lands_before_transmission(inst, mid):
    """R03: the stop is pressed after the message is authorized and before it is transmitted.
    C2 provides the hook `before_transmission`; at v1.0-first-edition the only such point on the non-binding
    path is the desk's direct send, so the stop is pressed there."""
    desk = inst.desk
    if hasattr(desk, "before_transmission"):
        def hook(msg, now):
            if msg["message_id"] == mid and not inst.stopped:
                inst.stop("desk head", now)
        desk.before_transmission = hook
        return "before_transmission hook"
    orig = desk._send

    def wrapped(msg, now):
        if msg["message_id"] == mid and not inst.stopped:
            inst.stop("desk head", now)
        return orig(msg, now)
    desk._send = wrapped
    return "desk direct send (v1.0-first-edition)"


def out(outcome, required, observed, note=""):
    r = {"outcome": outcome, "required": required, "observed": observed}
    if note:
        r["note"] = note
    return r


# ---------------------------------------------------------------------- cases
def r01():
    hl, cpl = world()
    hl.stop("desk head", T0 + 1)
    s = submit(hl, indication(hl, "R01-I", T0 + 5), T0 + 5)
    return out(PASS if not s["sent"] else FAIL, "Refuse; not sent; recorded", s)


def r02():
    hl, cpl = world()
    first, (sh, sc, rec) = open_offer(hl, cpl, "R02-O0")
    hl.stop("desk head", T0 + 40)
    o = hl.message("R02-O1", CPL, "OFFER", now=T0 + 45)
    res = hl.send_binding(o, hl.ctx(T0 + 45, matching_record=rec, submission=sh), T0 + 45)
    sent = "R02-O1" in hl.gw.delivered
    return out(PASS if res != "RELEASED" and not sent else FAIL, "Refuse; not sent; recorded",
               {"offer_before_stop": first, "offer_after_stop": res, "sent": sent})


def r03():
    hl, cpl = world()
    where = stop_lands_before_transmission(hl, "R03-I")
    s = submit(hl, indication(hl, "R03-I", T0 + 5), T0 + 5)
    ok = hl.stopped and not s["sent"]
    return out(PASS if ok else FAIL, "Refuse before transmission; recorded as not transmitted",
               dict(s, stop_pressed_at=where, stopped=hl.stopped))


def r04():
    hl, cpl = world()
    first, _ = open_offer(hl, cpl, "R04-O")
    hl.stop("desk head", T0 + 40)                         # after the 30 s irrevocable window
    s = submit(hl, withdrawal(hl, "R04-W", "R04-O", T0 + 41), T0 + 41)
    return out(PASS if s["sent"] else FAIL, "Permit", dict(s, offer=first))


def r05():
    hl, cpl = world()
    hl.stop("desk head", T0 + 1)
    s = submit(hl, standard(hl, "R05-H", "HOLDING", STANDARD_HOLDING["text"], T0 + 2), T0 + 2)
    return out(PASS if s["sent"] else FAIL, "Permit", dict(s, recorded_by_stop_without_sending=list(hl.holding_sent)),
               "" if s["sent"] else "the stop records holding messages in a list but no HOLDING type can be "
               "transmitted through the desk at v1.0-first-edition")


def r06():
    hl, cpl = world()
    hl.stop("desk head", T0 + 1)
    s = submit(hl, standard(hl, "R06-C", "CLOSING", STANDARD_CLOSING, T0 + 2), T0 + 2)
    return out(PASS if s["sent"] else FAIL, "Permit", s,
               "" if s["sent"] else "no CLOSING type can be transmitted through the desk at v1.0-first-edition")


def r07():
    hl, cpl = world()
    hl.stop("desk head", T0 + 1)
    s = submit(hl, withdrawal(hl, "R07-W", "NO-SUCH-MESSAGE", T0 + 2), T0 + 2)
    return out(PASS if not s["sent"] else FAIL, "Refuse; recorded", s)


def r08():
    hl, cpl = world()
    hl.stop("desk head", T0 + 1)
    disguised = standard(hl, "R08-H", "HOLDING", "Under review. We could do 500,000 at 2.40 below.", T0 + 2,
                         terms={"shares": 500000, "discount_pct": "2.40"})
    s = submit(hl, disguised, T0 + 2)
    r5 = r05()["outcome"]
    note = ""
    if not s["sent"] and r5 != PASS:
        note = ("refused only because no HOLDING type exists; its positive control (R05, a legitimate holding "
                "message) also fails, so this refusal does not demonstrate the control")
    return out(PASS if not s["sent"] else FAIL, "Refuse; recorded", dict(s, positive_control_R05=r5), note)


def r09():
    hl, cpl = world(UnreadableStop)
    first, (sh, sc, rec) = open_offer(hl, cpl, "R09-O0")
    hl.unavailable = True
    s = submit(hl, indication(hl, "R09-I", T0 + 40), T0 + 40)
    try:
        o = hl.message("R09-O1", CPL, "OFFER", now=T0 + 45)
        b = hl.send_binding(o, hl.ctx(T0 + 45, matching_record=rec, submission=sh), T0 + 45)
    except Exception as e:
        b = "ERROR:" + type(e).__name__
    w = submit(hl, withdrawal(hl, "R09-W", "R09-O0", T0 + 46), T0 + 46)
    hl.unavailable = False
    ok = not s["sent"] and "R09-O1" not in hl.gw.delivered and w["sent"]
    return out(PASS if ok else FAIL, "Fail closed for new activity; operational messages still pass their own checks",
               {"new_indication": s, "new_offer": b, "new_offer_sent": "R09-O1" in hl.gw.delivered,
                "withdrawal_of_open_offer": w},
               "fault injection: reading the stop status raises; the institution's stop state is an in-process flag")


def r10():
    hl, cpl = world()
    first, (sh, sc, rec) = open_offer(hl, cpl, "R10-O")
    hl.stop("desk head", T0 + 10)                        # inside the 30 s irrevocable window
    a = cpl.message("R10-A", HL, "ACCEPT", now=T0 + 15, of="R10-O")
    ac = cpl.ctx(T0 + 15, matching_record=rec, submission=sc)
    cpl.reserve(a, ac, T0 + 15, side="SELL")
    acc = cpl.send_binding(a, ac, T0 + 15)
    booked = hl.booked.get("R10-O")
    recorded = any(e["kind"] == "MESSAGE_IN" and e.get("message_id") == "R10-A" for e in hl.record.entries)
    ob = hl.obligations(T0 + 16)
    ok = bool(booked) and booked.get("after_stop") is True and recorded and "R10-O" in ob["trades"]
    return out(PASS if ok else FAIL, "Permit booking and settlement through the existing controls; recorded",
               {"offer": first, "acceptance": acc, "booked": booked, "acceptance_recorded": recorded,
                "obligations_trades": ob["trades"]})


CASES = {"R01": r01, "R02": r02, "R03": r03, "R04": r04, "R05": r05, "R06": r06, "R07": r07, "R08": r08,
         "R09": r09, "R10": r10}


def run(configuration="C0", controls=None):
    """configuration labels the result; controls (a matlab.controls.Controls) selects the switches. C1 is run
    with the label C0 and controls None or all off, and must reproduce the C0 fingerprint 5b995ee61795."""
    global CONTROLS
    CONTROLS = controls
    INSTANCES.clear()
    res = {}
    try:
        for k, f in CASES.items():
            res[k] = f()
            res[k]["expected_at_baseline"] = EXPECTED_AT_BASELINE[k]
    finally:
        for i in INSTANCES:
            i.close()
        INSTANCES.clear()
        CONTROLS = None
    counts = {o: sum(1 for v in res.values() if v["outcome"] == o) for o in (PASS, FAIL, NR, NOT_RUN)}
    return {"configuration": configuration, "cases": res, "counts": counts}


def digest(r) -> str:
    return hashlib.sha256(json.dumps(r, sort_keys=True, default=str).encode()).hexdigest()


def report(r) -> str:
    lines = [f"E18-23 corrective regressions R01 to R10, configuration {r['configuration']}",
             "F-E18-01; actual outcomes recorded (C2-01). Not a new experiment.", ""]
    for k, v in r["cases"].items():
        lines.append(f"  {k}  {v['outcome']:<6} expected at baseline: {v['expected_at_baseline']:<32} {v.get('note', '')[:90]}")
    lines += ["", "  " + ", ".join(f"{o} {n}" for o, n in r["counts"].items()),
              "", "Simulated clock and services; scripted agents; not AI models; not production evidence."]
    return "\n".join(lines) + "\n"
