# E11 Supplement IC-04, Addendum 4: one critical section (IC04-J) (Specification v1.0, FROZEN)

Frozen December 19, 2026, before the check ran. Material defect found by tools/compare_head.py on the Mac (F-IC04-10): the IC-04 change released the authority lock between the release decision and the check at transmission, so E06-13(b), an authority change started during a release, gave a result that depended on thread scheduling (failed on the Mac, passed in the cloud). Changes nothing earlier; the frozen E06 specification and its recorded run stand.

| Check | Pass if |
|---|---|
| IC04-J | An authority change started on a real thread while a release is inside the lock waits until the message is stamped, in every one of 50 trials: release RELEASED, order change_started, release_still_inside_lock, change_done, and the change finds the offer outstanding and holds it (no withdrawal inside the irrevocable window). |

Also required: E06 at HEAD gives its recorded result fingerprint (tools/compare_head.py).
