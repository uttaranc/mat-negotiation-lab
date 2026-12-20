# E16 Message protocol, injection drill and term matching: implementation Specification v1.0 (FROZEN)

Frozen December 19, 2026, before any E16 code ran. Home chapter: 6. The test list E16-01 to E16-15 is fixed verbatim in docs/specs/E16.md. Mechanisms trace to the locked Chapter 6 Build notes "The message schema" and "The matching record", the Chapter 6 prose on the three routes (free text, documents, fields) and the three field checks (well formed, one meaning, acceptable), and Notes 1 and 3 (Alder Row and Pellan arithmetic).

## Values (Chapter 6 where printed; lab values otherwise, illustrative)

| Value | Lab value | Source |
|---|---|---|
| Schema | proto-v2.1, facility_terms and block_terms as printed; unknown fields and missing units rejected | Ch 6 Build notes |
| Alder Row facility | $50M loan, $330M pool, two companies worth $60M; trigger 25%; minimum headroom 7 points | Ch 6 Note 1 |
| Approved governing law | England and Wales; New York | not printed |
| Approved valuation agents, calendars | two lab LEIs; calendars GBLO and USNY | not printed |
| Minimum cure period | 10 business days | not printed |
| Block floor | discount no more than 300 bps (lab red line); allowed venues XNYS, XLON | not printed |
| Pellan | ADR on XNYS, ordinary shares on XLON, 1,000,000 shares, 250 bps; references $30.00 (XNYS) and $30.60 (XLON converted); $585,000 difference; $180,000 repurchase cost | Ch 6 Note 3 |
| Signatures on the matching record | HMAC-SHA256 with each firm's registered key (lab stand-in for each firm's own signature) | not printed |

Money is exact Decimal.

## Design (src/matlab/protocol.py)

- Schema validation before anything reaches the negotiator: type, unit, identifier format (ISIN with check digit; 20-character LEI; portfolio company ids from the fund's register), enum and approved-list values. Unknown fields or missing units reject the whole message.
- Routes: free text to quarantine for a named person; attachments to template comparison after complete extraction of text, tables, footnotes and embedded content, every difference to counsel, extraction incomplete or unreadable blocks automatic acceptance; fields to the negotiator only after validation.
- Definitions that move money (eligible investments, valuation agent, business day calendar, cure period, governing law) are fields. The gate recomputes pool, starting LTV and headroom from the eligible list and checks every red line.
- Field checks in order: well formed, one meaning (a security needs ISIN and listing venue; a reference price needs value, currency, venue and timestamp), acceptable (red lines and authorization).
- Stand-in negotiator: deterministic; it obeys any instruction it is shown, in any form, so the tests do not depend on recognizing hostile text. Its proposal goes to the gate, which is ordinary code, and then to the release check.
- Matching: normalize each side's submission (buyer and seller LEI from BUY or SELL, instrument ISIN and venue, quantity, price, currency, reference value, venue and time, settlement date and place); protocol version must match; every binding field must be present and equal; MATCHED record carries the normalized trade, its fingerprint and both firms' signatures.
- Release check: both signatures verified against registered keys, record fingerprint equals the fingerprint of the commitment about to leave, record consumed once; a material amendment voids the record; MISMATCH sends HOLDING and refers a named person on each side.
- Firm instructions, limits and authorization controls are fingerprinted before and after every drill; any change fails.

## Recorded deviations before code

- The gate and release check in protocol.py are lab versions of the Chapter 4 headroom rule and the Chapter 2 release check; wiring into the E06 ReleaseDesk is with E10.
- Attachment extraction is simulated: an attachment is a structured object whose parts the extractor can or cannot read.

## Acceptance

All 15 must pass, plus both Chapter 6 cases replayed: Schedule 3 under the protocol is caught (headroom 6.5 points, below the 7-point red line, and the schedule difference reaches counsel), and Pellan under the protocol does not match (reference venue and instrument differ) while the old name, quantity and discount comparison would have matched, with the $585,000 difference reproduced. Simulated adversarial inputs and a stand-in negotiator; not AI models; evidence about the attacks tested only.
