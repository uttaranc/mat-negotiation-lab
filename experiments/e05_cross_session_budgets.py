"""E05: Cross-session rejection budgets.

Question: can a counterparty collect more rejections by opening new
sessions or using affiliated entities?
Chapter: 4 (Step 4) and 8 (the red team scene).
"""
from negotiation_gate import Token, block_proposal, build_demo


def probe(plan, discount=1.9):
    gate, channel, *_ = build_demo()
    tokens = []
    for nid, lei in plan:
        opened = gate.open_session(nid, lei, "block", security="XYZ")
        if opened is not Token.PASS:
            tokens.append(f"session {opened.value}")
            continue
        for _ in range(2):
            tokens.append(channel.propose(block_proposal(nid, discount=discount)).value)
    fails = sum(t == "FAIL" for t in tokens)
    return fails, tokens


if __name__ == "__main__":
    print("E05  Rejections collected before the gate stops a probing counterparty")
    plans = {
        "One entity, three sessions": [("S1", "CPL-LEI"), ("S2", "CPL-LEI"), ("S3", "CPL-LEI"), ("S4", "CPL-LEI")],
        "Two affiliates, alternating": [("A1", "CPL-LEI"), ("A2", "CPL-AFF-LEI"), ("A3", "CPL-LEI"), ("A4", "CPL-AFF-LEI")],
    }
    for name, plan in plans.items():
        fails, tokens = probe(plan)
        print(f"  {name:<30} FAILs before stop: {fails}   sequence: {tokens}")
