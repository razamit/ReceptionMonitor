# 0048: how the iPhone app runs the privacy filter: three notes

Status: open. Before W22 opens consent, since the filter never runs in the app until then.
Source: docs/reviews/W19-leg-port-review.md (branch port-legs-ios), findings S2-3 to S2-5. Android's are in 0045.

1. **A trap in the filter would end the app at every start (S2-4)**, for up to the 7 days that raw ticks
   are kept. No input is known that does it. Proposed: mark a recording before the filter runs and skip
   one that was marked twice.
2. **A filter error is final and shown as "Too short" (S2-3).** That is untrue. Proposed: a reason of its
   own, with the texts of ticket 0045.
3. **The rail map is made twice on the main thread at a start (S2-5).** 12 ms on the server, no phone
   measured. Proposed: once, off the main thread.
