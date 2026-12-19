"""E03: History-dependent deal valuation.

Question: do identical terms get different verdicts when only the
negotiation's history differs?
Chapter: 4 (Designing the Mandate), Step 1 and Step 3.
"""
from negotiation_gate import DisclosureEvent, Token, block_proposal, build_demo

CASES = [
    ("Shown first and alone (venue record)", [DisclosureEvent("first_look_attested", "venue")], {}),
    ("Counterparty says two other dealers saw it", [], {"other_dealers_shown": 2}),
    ("No history recorded", [], {}),
    ("Counterparty claims sole dealer, unverified", [], {"sole_dealer": True}),
    ("Venue says first look, counterparty admits one other dealer",
     [DisclosureEvent("first_look_attested", "venue")], {"other_dealers_shown": 1}),
]


def run():
    gate, channel, _router, history, audit, _ = build_demo()
    rows = []
    for i, (label, events, claims) in enumerate(CASES):
        nid = f"E03-{i}"
        gate.open_session(nid, "CPL-LEI", "block", security="XYZ")
        for e in events:
            history.record(nid, e)
        if claims:
            channel.receive({"negotiation_id": nid, "claims": claims})
        token = channel.propose(block_proposal(nid))
        score = [e for e in audit.entries if e["event"] == "gate_decision"][-1]["data"]["score"]
        rows.append((label, token.value, score))
    return rows


if __name__ == "__main__":
    print("E03  Same terms: 2.45% discount, 5-day lockout, exclusivity, $72M block")
    for label, token, score in run():
        print(f"  {label:<62} {token:<10} {score:>12,.2f}")
