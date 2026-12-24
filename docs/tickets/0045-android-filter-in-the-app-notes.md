# 0045: how the Android app runs the privacy filter: three notes

Status: open. Not urgent. Source: docs/reviews/W11-leg-port-review.md, findings S2a-2 to S2a-4.

1. **A filter error is final and shown as a raw code (S2a-2).** My rides shows "Privacy filter stopped
   (too_long_recording)". The rider gets no plain reason and no next step. Proposed: a sentence per code,
   in Hebrew and English, with the look review of the other dialogs.
2. **The rail map loads on the main thread at a cold start (S2a-3).** `PhonePrivacy.load()` took 104 ms on
   the server's JVM the first time. No phone was measured. Proposed: measure on the owner's phone, then
   move it off the main thread.
3. **My rides can delay ticks (S2a-4).** The summaries run on the same `Dispatchers.Default` as the tick
   loop, so opening My rides during a recording can hold a tick back. The loop skips slots after a stall,
   so nothing breaks, but samples are lost. Proposed: one limited dispatcher for summaries.
