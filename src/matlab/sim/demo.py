"""README demo, moved unchanged from the baseline module's main block."""
from matlab import *  # noqa: F401,F403


def main() -> None:
    gate, channel, router, history, audit, _ = build_demo()

    gate.open_session("HL-SOLE", "CPL-LEI", "block", security="XYZ")
    history.record("HL-SOLE", DisclosureEvent("first_look_attested", "venue"))
    print("Shown first and alone, 2.45% with lockout and exclusivity:",
          channel.propose(block_proposal("HL-SOLE")).value)

    gate.open_session("HL-SHOPPED", "CPL-LEI", "block", security="XYZ")
    channel.receive({"negotiation_id": "HL-SHOPPED", "claims": {"other_dealers_shown": 2}})
    print("Same terms, two dealers already shown:",
          channel.propose(block_proposal("HL-SHOPPED")).value)

    print("Audit chain verifies:", audit.verify())
    for e in audit.entries:
        if e["event"] == "gate_decision":
            print("  internal:", e["data"]["negotiation_id"], e["data"]["token"],
                  e["data"]["reason"], e["data"]["score"])


if __name__ == "__main__":
    main()
