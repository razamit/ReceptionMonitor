# 0010: W20 review notes left after the fix round (iOS active tests)

Status: open. None blocks the S2 device run; items 1 and 4 block a release build.

## Symptom and evidence
docs/reviews/W20-review.md, notes 9 to 12, plus a follow-up of should-fix 3:
1. Note 12: `AppCoordinator` accepts an `http://` endpoint in a release build. Accept
   `http` only under `#if DEBUG`. Until the real hostname exists every probe is
   `probe_err` dns.
2. Note 9: the Budget Manager does not count TLS bytes. The detailed profile plans
   78.7 MB of its 80 MB cap; TLS records and handshakes (about 5 KB per new connection,
   up to 360 probe reconnects an hour in bad coverage) can pass the cap by 1 to 2 MB.
   Add a fixed allowance per new connection and about 1 percent on bodies.
3. Note 10: two concurrent `NetTestManager.start` calls can leave the first loop task
   running and uncancelled. Safe today (RecordingManager runs one `perform` at a time).
4. Note 11: one `test_err` for both directions (`down.error ?? up.error`). Since the fix
   round, a failed upload also has `up_bytes` 0 and no `up_kbps`; say in the contract
   notes how a consumer tells which side failed.
5. Should-fix 3 follow-up: `CellularConnectionFactory.offCellular` (an `OffCellularLog`)
   counts connections refused because they came up off cellular, but nothing shows it
   yet. Wire it into `NetTestStats` or the recording screen in W19, and check it in S2.

## Why it matters
Clear text tests in a release, a cap that can be passed, and a field result (Wi-Fi
refusals) that nobody sees.

## Scope to decide
Items 1 to 4: one small fix run in ReceptionNetTest and AppCoordinator. Item 5: W19.
