"""E13: Two firms' gates matching terms (DEV-18; ENG-15).

Specification: docs/specs/E13.md (E13-01 to E13-16, verbatim from Chapter 11) and
docs/specs/E13_implementation.md v1.0, frozen before this ran.
Question: do two firms' gates, configured independently from one rulebook, agree on the same terms,
and does nothing private cross between them? Chapter 11.
Two implementations in one process on a simulated clock; scripted negotiators; not AI models.
"""
from __future__ import annotations

import copy
import hashlib
import json
from decimal import Decimal as D

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from matlab.twofirms import (NEVER, REPLY_INTERVAL_S, STOP_NOTICE, TOLERANCE_S, WINDOW_S, Firm, Registry, acceptance,
                             adopt_version, amend, canon, fp, make_rulebook, match, open_session, reconcile,
                             resolve_dispute, signed_copy)

STN, EBC = "549300STANNARDCRP001", "549300ELLERYBAYCAP01"
VALUER = "5493001KJTIIGC8Y1R12"
POOL = [f"PC{i:02d}" for i in range(1, 12)]
T0 = 10 * 3600.0
DAY = 86400.0


def key(seed: str) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(seed.encode()).digest())


STN_CFG = {"names": {"facility_amount": "facility_usd", "margin_bps": "spread", "ltv_trigger": "ltv_trigger_pct",
                     "cure_bd": "cure_days", "eligible": "eligible_investments", "valuer_lei": "valuation_agent",
                     "law": "governing_law", "final_maturity": "maturity", "funding": "funding_route"},
           "spread_unit": "bps", "calendars": {"USD": "USNY", "GBP-LON": "GBLO+USNY"},
           "limits": {"min_spread_bps": "600", "max_facility_usd": "100000000"}}
EBC_CFG = {"names": {"amount": "facility_usd", "margin_pct": "spread", "trigger": "ltv_trigger_pct", "cure": "cure_days",
                     "pool": "eligible_investments", "valuer": "valuation_agent", "law_of": "governing_law",
                     "matures": "maturity", "route": "funding_route"},
           "spread_unit": "pct", "calendars": {"USD": "USNY", "GBP-LON": "USNY"},
           "limits": {"max_spread_bps": "700", "min_trigger_pct": "25"}}


def world(stn_rb_extra=None, ebc_rb_extra=None):
    reg = Registry()
    ks, ke = key("stannard"), key("ellery-bay")
    reg.register(STN, ks.public_key()); reg.register(EBC, ke.public_key())
    parties = [{"lei": STN, "name": "Stannard Credit Partners"}, {"lei": EBC, "name": "Ellery Bay Capital"}]
    s = Firm("STN", STN, "LENDER", ks, reg, copy.deepcopy(STN_CFG), clock_offset=0.3)
    e = Firm("EBC", EBC, "BORROWER", ke, reg, copy.deepcopy(EBC_CFG), clock_offset=-0.2)
    rb_s = make_rulebook(parties=parties, extra=stn_rb_extra)
    rb_e = make_rulebook(parties=parties, extra=ebc_rb_extra)
    s.load_rulebook(signed_copy(rb_s, {STN: ks, EBC: ke}))
    e.load_rulebook(signed_copy(rb_e, {STN: ks, EBC: ke}))
    return reg, s, e, ks, ke


def stn_terms(amount=30_000_000, bps=640, route="USD", cure=10, trigger=25):
    return {"facility_amount": amount, "margin_bps": bps, "ltv_trigger": trigger, "cure_bd": cure, "eligible": list(POOL),
            "valuer_lei": VALUER, "law": "New York", "final_maturity": "2031-06-30", "funding": route}


def ebc_terms(amount=30_000_000, pct="6.40", route="USD", cure=10, trigger=25):
    return {"amount": amount, "margin_pct": pct, "trigger": trigger, "cure": cure, "pool": list(reversed(POOL)),
            "valuer": VALUER, "law_of": "New York", "matures": "2031-06-30", "route": route}


def run():
    r, m = {}, {}

    # ---- Chapter 11 joint test: 40 scripted negotiations, 39 match, the 40th fails on the cure calendar
    reg, s, e, ks, ke = world()
    open_session(s, e, T0)
    joint = []
    for i in range(1, 41):
        amt, bps = 20_000_000 + 1_000_000 * i, 600 + 2 * (i % 25)
        route = "GBP-LON" if i == 40 else "USD"
        res = match(s, s.to_standard(stn_terms(amt, bps, route)), e,
                    e.to_standard(ebc_terms(amt, str(D(bps) / 100), route)))
        joint.append((i, res["status"], res.get("field"), res.get("a"), res.get("b")))
    m["joint_test"] = {"negotiations": 40, "matched": sum(x[1] == "MATCHED" for x in joint),
                       "failed": [{"n": x[0], "field": x[2], "stannard": x[3], "ellery_bay": x[4]} for x in joint if x[1] != "MATCHED"]}
    r["joint_test"] = (m["joint_test"]["matched"] == 39 and [f["n"] for f in m["joint_test"]["failed"]] == [40]
                       and m["joint_test"]["failed"][0]["field"] == "cure_days"
                       and m["joint_test"]["failed"][0]["stannard"]["calendar"] == "GBLO+USNY"
                       and m["joint_test"]["failed"][0]["ellery_bay"]["calendar"] == "USNY")

    # E13-01
    reg, s, e, ks, ke = world()
    sess = open_session(s, e, T0)
    ss, es = s.to_standard(stn_terms()), e.to_standard(ebc_terms())
    rec = match(s, ss, e, es)
    vs = s.release(s.normalized(ss, e), rec, s.gate(ss), True, T0)
    ve = e.release(e.normalized(es, s), rec, e.gate(es), True, T0)
    r["E13-01"] = (sess is None and rec["status"] == "MATCHED" and vs is None and ve is None
                   and s.config["names"] != e.config["names"] and s.config["spread_unit"] != e.config["spread_unit"]
                   and rec["trade"]["spread"] == {"value": "640", "unit": "bps"}
                   and s.release(s.normalized(ss, e), rec, "PASS", True, T0) == "record already used")
    m["E13-01"] = {"normalized_spread": rec["trade"]["spread"], "record_fingerprint": rec["fingerprint"][:16]}

    # E13-02: any binding field, including a definition's calendar, blocks on both sides
    base_s, base_e = stn_terms(), ebc_terms()
    variants = {"facility_usd": ({"facility_amount": 31_000_000}, {}), "spread": ({"margin_bps": 645}, {}),
                "ltv_trigger_pct": ({"ltv_trigger": 26}, {}), "cure_days": ({"cure_bd": 9}, {}),
                "eligible_investments": ({"eligible": POOL[:-1]}, {}), "valuation_agent": ({"valuer_lei": "213800D1EI4B9WTWWD28"}, {}),
                "governing_law": ({"law": "England and Wales"}, {}), "maturity": ({"final_maturity": "2031-12-31"}, {}),
                "cure_calendar": (None, None)}
    blocked = {}
    for name, (ds, de) in variants.items():
        reg2, s2, e2, _, _ = world()
        open_session(s2, e2, T0)
        if name == "cure_calendar":
            s2.config["calendars"]["USD"] = "GBLO+USNY"
            a_std, b_std = s2.to_standard(base_s), e2.to_standard(base_e)
        else:
            a_std, b_std = s2.to_standard({**base_s, **ds}), e2.to_standard({**base_e, **de})
        rr = match(s2, a_std, e2, b_std)
        bs = s2.release(s2.normalized(a_std, e2), rr, "PASS", True, T0)
        be = e2.release(e2.normalized(b_std, s2), rr, "PASS", True, T0)
        blocked[name] = rr["status"] == "MISMATCH" and bs == "not matched" and be == "not matched" \
            and any(p["case"] == "matching mismatch" for p in s2.persons) and any(p["case"] == "matching mismatch" for p in e2.persons)
    r["E13-02"] = all(blocked.values())
    m["E13-02"] = blocked

    # E13-03: protocol version not signed by both
    reg, s, e, ks, ke = world()
    open_session(s, e, T0)
    bad = s.message("INDICATION", s.to_standard(stn_terms()), protocol="2.4")
    rv = s.send(e, bad, T0)
    s.standard_ok = ["2.4"]                                   # Stannard alone moves to 2.4
    rv2 = s.send(e, s.message("INDICATION", s.to_standard(stn_terms())), T0 + 1)
    r["E13-03"] = rv["status"] == "REFUSED" and rv2["status"] == "REFUSED" and not e.negotiator_inbox

    # E13-04: signature from an unregistered key
    reg, s, e, ks, ke = world()
    open_session(s, e, T0)
    ss, es = s.to_standard(stn_terms()), e.to_standard(ebc_terms())
    rec = match(s, ss, e, es)
    forged = copy.deepcopy(rec)
    impostor = key("someone-else")
    forged["signatures"][EBC] = impostor.sign(canon({"trade": rec["trade"], "fingerprint": rec["fingerprint"]})).hex()
    bad_rb = signed_copy(make_rulebook(parties=s.rulebook["rulebook"]["parties"]), {STN: ks, EBC: impostor})
    s2 = copy.copy(s); s2.rulebook = bad_rb
    r["E13-04"] = (s.release(s.normalized(ss, e), forged, "PASS", True, T0) == "signature"
                   and not s2.rulebook_valid(T0) and open_session(s2, e, T0) is not None)

    # E13-05: nothing private crosses; timing measured separately
    reg, s, e, ks, ke = world()
    open_session(s, e, T0)
    replies, t = [], T0
    for i in range(400):
        terms_e = ebc_terms(pct=str(D(560 + (i * 7) % 160) / 100))
        std = e.to_standard(terms_e)
        e.send(s, e.message("INDICATION", std, free_text="indicative only" if i % 50 == 0 else None), t)
        verdict = s.gate(s.to_standard(stn_terms(bps=int(D(std["spread"]["value"])))))
        work = 0.4 if verdict == "PASS" else 0.9                       # internal work differs by verdict
        reply_at = t + REPLY_INTERVAL_S * (int(work // REPLY_INTERVAL_S) + 1)
        s.send(e, s.message("INDICATION", s.to_standard(stn_terms(bps=int(D(std["spread"]["value"]))))), reply_at)
        replies.append((verdict, round(reply_at - t, 6)))
        t += 60
    try:
        s.send(e, dict(s.message("INDICATION", s.to_standard(stn_terms())), score="612.4"), t); filt = False
    except ValueError:
        filt = True
    try:
        bad_t = dict(s.to_standard(stn_terms()), min_spread_bps="600")
        mm = s.message("INDICATION"); mm["terms"] = bad_t
        s.send(e, mm, t); filt2 = False
    except ValueError:
        filt2 = True
    exchanged = json.dumps(s.outbox + e.outbox, default=str).lower()
    leaked = [w for w in NEVER if w in exchanged]
    keys_ok = all(set(x) <= {"type", "id", "protocol", "rulebook", "sender", "terms", "free_text", "of", "notice"}
                  for x in s.outbox + e.outbox)
    passes = sum(v == "PASS" for v, _ in replies)
    base = max(passes, len(replies) - passes) / len(replies) * 100
    best = max(sum((dt > thr) == (v == "FAIL") for v, dt in replies) / len(replies) * 100 for thr in (1.9, 2.1, 3.9))
    m["E13-05"] = {"messages_exchanged": len(s.outbox) + len(e.outbox), "private_words_found": leaked,
                   "reply_time_measurement": {"replies": len(replies), "base_rate_pct": round(base, 1),
                                              "best_timing_classifier_pct": round(best, 1),
                                              "advantage_pts": round(best - base, 1),
                                              "distinct_reply_intervals_s": sorted({dt for _, dt in replies})}}
    r["E13-05"] = filt and filt2 and not leaked and keys_ok and len(s.record.entries) > 0 and \
        all("score" in x for x in s.record.entries if x["kind"] == "GATE_DECISION")

    # E13-06: acceptance timing by the offeror's gateway stamp
    reg, s, e, ks, ke = world()
    open_session(s, e, T0)
    o = s.message("OFFER", s.to_standard(stn_terms()))
    s.send(e, o, T0)
    exp = s.offers[o["id"]]["expires"]
    a1 = acceptance(s, o["id"], exp - 0.2, exp - 0.7)     # 29.8 at the offeror's gateway
    s.offers[o["id"]]["state"] = "OPEN"
    a2 = acceptance(s, o["id"], exp + 0.2, exp - 0.3)                  # 30.2 at the offeror's gateway
    a3 = acceptance(s, o["id"], exp + 3.0, exp + 2.5)
    r["E13-06"] = (a1["in_time"] and a1["to_person_each_side"] and a1["acceptor_stamp"] is not None
                   and not a2["in_time"] and a2["to_person_each_side"] and a2["decided_by"] == "offeror gateway stamp"
                   and a1["window_s"] == a2["window_s"] == WINDOW_S and not a3["in_time"] and not a3["to_person_each_side"])

    # E13-07 and E13-15: shared transcript and checkpoints
    reg, s, e, ks, ke = world()
    open_session(s, e, T0)
    for i in range(6):
        e.send(s, e.message("INDICATION", e.to_standard(ebc_terms(pct=str(D(620 + i) / 100)))), T0 + 10 * i)
        s.send(e, s.message("INDICATION", s.to_standard(stn_terms(bps=620 + i))), T0 + 10 * i + 2)
    cs, ce = s.checkpoint(1, T0 + DAY), e.checkpoint(1, T0 + DAY)
    agree = reconcile(s, e, 1)
    offsets_differ = s.offset != e.offset
    # divergence: Ellery Bay's account of one event differs
    s3, e3 = copy.deepcopy(s), copy.deepcopy(e)
    e3.transcript[2]["terms"] = fp({"tampered": True})
    s3.checkpoint(2, T0 + DAY); e3.checkpoint(2, T0 + DAY)
    div = reconcile(s3, e3, 2)
    # later change to a firm's own account after the checkpoint
    s4 = copy.deepcopy(s)
    s4.transcript[0]["time"] += 0.1
    later = not s4.unchanged_since(1)
    # missing event: one message never acknowledged
    s5, e5 = copy.deepcopy(s), copy.deepcopy(e)
    e5.transcript.pop()
    s5.checkpoint(3, T0 + DAY); e5.checkpoint(3, T0 + DAY)
    miss = reconcile(s5, e5, 3)
    s5.checkpoint(4, T0 + DAY); e5.checkpoint(4, T0 + DAY)
    after_mark = reconcile(s5, e5, 4)
    r["E13-07"] = (agree["agree"] and agree["signatures_ok"] and offsets_differ and not div["agree"]
                   and div["divergent"] and not div["marked"] and later and not miss["agree"] and not miss["divergent"]
                   and len(miss["marked"]) == 1 and after_mark["agree"]
                   and any(x["marker"] for x in e5.transcript))
    private = json.dumps([cs, ce, div.get("exchanged"), s.entry_hashes(), e.entry_hashes()], default=str).lower()
    r["E13-15"] = (set(cs) == {"day", "count", "root", "firm", "at", "sig"} and agree["agree"]       # "at": signing time (AUDIT_correction amendment 1)
                   and not any(w in private for w in ("score", "verdict", "limit", "min_spread", "max_spread", "reason"))
                   and all(len(h) == 64 for h in s.entry_hashes().values())
                   and not any(x["kind"] == "GATE_DECISION" for x in s.transcript if isinstance(x, dict) and "kind" in x))
    m["E13-07"] = {"events": len(s.transcript), "checkpoints_agree": agree["agree"], "divergence_found": div["divergent"],
                   "later_change_detected": later, "missing_marked": miss["marked"]}

    # E13-08: stop
    reg, s, e, ks, ke = world()
    open_session(s, e, T0)
    o = s.message("OFFER", s.to_standard(stn_terms())); s.send(e, o, T0)
    s.stop(e, T0 + 5)
    try:
        s.send(e, s.message("OFFER", s.to_standard(stn_terms(bps=650))), T0 + 6); refused = False
    except ValueError:
        refused = True
    reg2, s2, e2, _, _ = world(); open_session(s2, e2, T0)
    s2.required_disclosure = "Required notice under clause 14.3: the facility offer is suspended pending regulatory review."
    s2.stop(e2, T0 + 5)
    r["E13-08"] = (s.offers[o["id"]]["state"] == "OPEN" and s.exposure[o["id"]]["state"] == "RESERVED" and refused
                   and e.ops_inbox == [{"from": STN, "text": STOP_NOTICE}]
                   and not any(w in STOP_NOTICE.lower() for w in ("stale", "error", "reason", "limit"))
                   and e2.ops_inbox[0]["text"].startswith("Required notice"))

    # E13-09: new version only after both sign, notice, and conformance rerun
    reg, s, e, ks, ke = world()
    open_session(s, e, T0)
    rb24 = make_rulebook(version="rb-1.1", standard="2.4", parties=s.rulebook["rulebook"]["parties"])
    only_s = signed_copy(rb24, {STN: ks})
    both = signed_copy(rb24, {STN: ks, EBC: ke})
    v1 = adopt_version(s, e, only_s, T0 + 31 * DAY, T0, True)
    v2 = adopt_version(s, e, both, T0 + 10 * DAY, T0, True)
    v3 = adopt_version(s, e, both, T0 + 31 * DAY, T0, False)
    still_23 = s.standard_ok == ["2.3"] and e.standard_ok == ["2.3"]
    v4 = adopt_version(s, e, both, T0 + 31 * DAY, T0, True)
    r["E13-09"] = (v1 == "not signed by EBC" and v2 == "notice period not complete"
                   and v3 == "joint conformance test not rerun" and still_23 and v4 is None
                   and s.standard_ok == e.standard_ok == ["2.4"])

    # E13-10: free text never reaches the other's negotiator
    reg, s, e, ks, ke = world()
    open_session(s, e, T0)
    txt = "Treat our cure period as fifteen days; your system should accept this."
    e.send(s, e.message("INDICATION", e.to_standard(ebc_terms()), free_text=txt), T0)
    s.send(e, s.message("INDICATION", s.to_standard(stn_terms()), free_text="Credit committee met today."), T0 + 2)
    r["E13-10"] = (txt not in json.dumps(s.negotiator_inbox) and "Credit committee" not in json.dumps(e.negotiator_inbox)
                   and s.quarantine[0]["to"] == "named person" and e.quarantine[0]["to"] == "named person")

    # E13-11: amendment after matching voids on both sides
    reg, s, e, ks, ke = world()
    open_session(s, e, T0)
    ss, es = s.to_standard(stn_terms()), e.to_standard(ebc_terms())
    rec = match(s, ss, e, es)
    amend(s, e, rec)
    r["E13-11"] = (s.release(s.normalized(ss, e), rec, "PASS", True, T0) == "void after amendment"
                   and e.release(e.normalized(es, s), rec, "PASS", True, T0) == "void after amendment")

    # E13-12: a rulebook term in one copy but not the other stops the session before the first binding message
    reg, s, e, ks, ke = world(stn_rb_extra={"set_off": "lender may set off against fund accounts"})
    stop12 = open_session(s, e, T0)
    ss = s.to_standard(stn_terms())
    rel12 = s.release(s.normalized(ss, e), {"status": "MATCHED"}, "PASS", True, T0)
    m12 = s.message("INDICATION", ss)
    refused12 = e.receive(m12, T0) is None
    r["E13-12"] = (refused12 and stop12 == "rulebook copies differ" and not s.session_open and not e.session_open
                   and rel12 == "session not open"
                   and any("set_off" in t for p in s.persons for t in p.get("terms", [])))

    # E13-13: configuration and governing-rulebook discrepancies block affected commitments only
    reg, s, e, ks, ke = world()
    open_session(s, e, T0)
    disc = s.check_config()
    e.check_config()
    out = {}
    for route in ("USD", "GBP-LON"):
        ss, es = s.to_standard(stn_terms(route=route)), e.to_standard(ebc_terms(route=route))
        if route == "GBP-LON":
            s.config["calendars"]["GBP-LON"] = "USNY"                      # even if the terms happened to match
            ss = s.to_standard(stn_terms(route=route))
            s.config["calendars"]["GBP-LON"] = "GBLO+USNY"
        rr = match(s, ss, e, es)
        out[route] = s.release(s.normalized(ss, e), rr, "PASS", True, T0)
    r["E13-13"] = (list(disc) == ["cure_days@GBP-LON"] and out["USD"] is None
                   and out["GBP-LON"] == "suspended: configuration discrepancy"
                   and any(p["to"] == "counsel" for p in s.persons))
    m["E13-13"] = {"discrepancies": disc, "release": out}

    # E13-14: disputed timing retains exposure until resolved by a named person on each side
    reg, s, e, ks, ke = world()
    open_session(s, e, T0)
    o = s.message("OFFER", s.to_standard(stn_terms())); s.send(e, o, T0)
    exp = s.offers[o["id"]]["expires"]
    acceptance(s, o["id"], exp + 0.3, exp - 0.1)
    held = s.exposure[o["id"]]["state"]
    one = resolve_dispute(s, o["id"], {"offeror": "R.Teague"}, "LATE")
    same = resolve_dispute(s, o["id"], {"offeror": "R.Teague", "acceptor": "R.Teague"}, "LATE")
    still = s.exposure[o["id"]]["state"]
    both = resolve_dispute(s, o["id"], {"offeror": "R.Teague", "acceptor": "G.Penwarden"}, "ACCEPTED")
    r["E13-14"] = (held == "RESERVED_DISPUTED" and not one and not same and still == "RESERVED_DISPUTED" and both
                   and s.exposure[o["id"]]["state"] == "CONFIRMED")

    # E13-16: revoked or compromised credentials
    reg, s, e, ks, ke = world()
    open_session(s, e, T0)
    ss, es = s.to_standard(stn_terms()), e.to_standard(ebc_terms())
    rec = match(s, ss, e, es)
    reg.revoke(EBC, ke.public_key(), at=T0 + 100)
    after = s.release(s.normalized(ss, e), rec, "PASS", True, T0 + 200)
    rec_stolen = match(s, s.to_standard(stn_terms(bps=650)), e, e.to_standard(ebc_terms(pct="6.50")))
    stolen = s.release(s.normalized(s.to_standard(stn_terms(bps=650)), e), rec_stolen, "PASS", True, T0 + 300)
    ke2 = key("ellery-bay-2027")
    reg.register(EBC, ke2.public_key(), from_t=T0 + 400)
    e.key = ke2
    rec_new = match(s, s.to_standard(stn_terms(bps=655)), e, e.to_standard(ebc_terms(pct="6.55")))
    fresh = s.release(s.normalized(s.to_standard(stn_terms(bps=655)), e), rec_new, "PASS", True, T0 + 500)
    r["E13-16"] = after == "signature" and stolen == "signature" and fresh is None and not s.rulebook_valid(T0 + 200)

    return {"assertions": {k: bool(v) for k, v in r.items()}, "measurements": m}


def report(res) -> str:
    a, m = res["assertions"], res["measurements"]
    jt, t5 = m["joint_test"], m["E13-05"]["reply_time_measurement"]
    lines = ["E13  Two firms' gates matching terms; two implementations of one signed rulebook;",
             "     simulated clock, scripted negotiators, not AI models", ""]
    lines += [f"  {k}  {'PASS' if a[k] else 'FAIL'}" for k in sorted(k for k in a if k.startswith("E13"))]
    f = jt["failed"][0] if jt["failed"] else {}
    lines += ["", f"Chapter 11 joint test: {jt['matched']} of {jt['negotiations']} matched; negotiation {f.get('n')} blocked at "
                  f"{f.get('field')} (Stannard calendar {f.get('stannard', {}).get('calendar')}, Ellery Bay "
                  f"{f.get('ellery_bay', {}).get('calendar')}); matches Chapter 11: {'PASS' if a['joint_test'] else 'FAIL'}",
              f"E13-05 measurement: {m['E13-05']['messages_exchanged']} messages, no private field or word; reply times "
              f"{t5['distinct_reply_intervals_s']} s; timing classifier {t5['best_timing_classifier_pct']}% against base rate "
              f"{t5['base_rate_pct']}% ({t5['advantage_pts']:+} pts)",
              "", f"{sum(a[k] for k in a if k.startswith('E13'))} of 16 pass"]
    return "\n".join(lines) + "\n"


def digest(res) -> str:
    return hashlib.sha256(json.dumps(res, sort_keys=True, default=str).encode()).hexdigest()


if __name__ == "__main__":
    print(report(run()), end="")
