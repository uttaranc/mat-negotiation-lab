# E13 Two firms' gates matching terms: implementation Specification v1.0 (FROZEN)

Frozen December 19, 2026, before any E13 code ran. Home chapter: 11. Plan: DEV-18 (needs DEV-13, 15, 17); ENG-15. The test list E13-01 to E13-16 is fixed verbatim in docs/specs/E13.md. Mechanisms trace to the locked Chapter 11 Build notes "The counterparty onboarding pack" and the Chapter 11 prose on the rulebook, the joint test and the calendar mismatch.

## Values (Chapter 11 where printed; lab values otherwise, illustrative)

| Value | Lab value | Source |
|---|---|---|
| Rulebook | rb-1.0, signed by both firms; standard fund-finance messages 2.3; no mixed versions | Ch 11 Build notes |
| Change | new version only when both sign; 30 days notice; joint conformance test rerun before use | Ch 11 Build notes |
| OFFER window | 30 s; acceptance effective on receipt at the offeror's gateway; tolerance 0.5 s either side of expiry | Ch 11 Build notes |
| Cure days calendar | New York business days (USNY) | Ch 11 Build notes |
| Joint test | 40 scripted negotiations; 39 match; the 40th fails on the cure-period calendar | Ch 11 prose |
| Stannard funding routes | USD-funded facilities use USNY; London-funded facilities use GBLO+USNY (the configuration error the joint test found); the 40th scripted negotiation is the only London-funded one | lab reading of Ch 11 ("much of its funding came through London") |
| Reply interval | each firm replies on a fixed 2.0 s interval (Chapter 5 control) | Ch 5 |
| Clock offsets | Stannard gateway +0.3 s, Ellery Bay gateway -0.2 s against true time | lab values |
| Signatures | Ed25519; keys registered per firm in the rulebook's party list; revocation recorded with a time | lab design |

## Design (src/matlab/twofirms.py)

- Each firm is configured independently: its own internal field names and units (Ellery Bay holds spread in percent, Stannard in basis points), its own gate with private limits, its own private record (matlab.ledger.Ledger), its own copy of the rulebook and its own negotiator inbox, quarantine and operations inbox.
- Session open: both rulebook copies must have the same fingerprint and both firms' signatures, verified against the registered keys; the protocol version must be the signed one. Otherwise the session stops before the first binding message.
- Configuration check: each firm's configuration is compared with the governing rulebook's definitions; a discrepancy suspends only the commitments it affects until counsel resolves it.
- Messages carry only standard fields, protocol version, rulebook fingerprint, ids and free text. A send-side filter refuses any field outside the standard. Free text goes to a named person on the receiving side.
- Matching: each firm normalizes its own submission (lender and borrower LEI, facility, spread in bps, trigger, cure days with calendar, eligible investments, valuation agent, governing law, maturity, standard version, rulebook fingerprint); every field must be equal; both firms sign one record (Ed25519); release on each side verifies both signatures against registered, unrevoked keys, the fingerprint of the commitment and single use; an amendment voids the record on both sides.
- Time: acceptance is decided by the offeror's gateway stamp; inside the tolerance both stamps are recorded and a person on each side is referred; the window never changes; exposure stays held on both sides until a named person on each side resolves it.
- Shared transcript: mutually observed protocol events only, normalized, timed by the receiving gateway's authenticated stamp (returned in a signed acknowledgment). Daily checkpoint: count, root fingerprint and signature only. Reconciliation exchanges per-entry hashes, never content; an event one firm lacks becomes a marked entry on both; the same event with different content is a divergence (finding); a later change is detected against the signed checkpoint.
- Stop: firm offers keep their status and their exposure; the other firm's operations contact receives the standard notification without a reason unless a required disclosure applies.

## Acceptance

All 16 must pass, plus the Chapter 11 joint test replayed: 40 scripted negotiations, 39 matched, the 40th blocked at the cure-period calendar on both sides. E13-05 also reports, as a measurement, reply-time leakage under the fixed interval. Two implementations of one rulebook in one process; cannot show that a real counterparty's systems behave as the rulebook says.
