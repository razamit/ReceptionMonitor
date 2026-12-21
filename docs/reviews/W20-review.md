# W20 review: iOS active tests

Reviewer: Fable 5.2, standard review, read only. Scope: `git diff 18d7b2e^1 18d7b2e -- ios`
(Merge W20), against plan sections 3 and 7, the W20 row, decision 12, `docs/reports/W20.md`
and `worker/src`.

Tests run by the reviewer (swift:6.4 container, command from the brief): exit 0.
ReceptionNetTestTests 56 tests in 11 suites passed, the other suites 28 in 5 and 29 in 7.
Not run: the wrangler probes script, and anything Apple-only. `NWByteConnection`, the
Apple branches of `URLSessionNetTestClient` and the app target were read, not compiled.
Reading found no compile error in them (Swift 6 mode, iOS 17), but that is not a build.

Paths below are under `ios/ReceptionCore/Sources/ReceptionNetTest/` unless they start
with `ios/`.

Counts: 1 blocker, 5 should-fix, 8 notes.

## Blocker

1. **A cut upload reports bytes that never left the phone.**
   `HTTP/HTTP1NetTestClient.swift:176-181`, `Transport/NWByteConnection.swift:72-78`.
   `progress.body` grows when `send` returns, and `send` returns on `.contentProcessed`,
   which fires when the stack has taken the data into its send buffer, not when the
   peer acknowledged it. Failure case: light profile, link at about 50 kbit/s. The
   256 KiB body fits in the socket buffer within milliseconds, the response never comes,
   the cut fires at 5 s, and the result is `up_bytes` 262,144, `up_ms` 5,000, `up_kbps`
   about 419, `test_err` cut. The real figure is near 50. This inflates upload speed in
   exactly the bad coverage the project measures (plan section 3: "would bias the data
   upward"). Derived from reading; not measured on a device.
   Fix: when the Worker's `X-Received-Bytes` did not arrive, do not publish the handed
   over count as moved bytes. Report `up` with `kbps` nil (and bytes 0 or left out) plus
   `test_err`, or cap the unacknowledged part by sending in small pieces with a low
   send buffer and verify on the device in S2. Keep the handed over count for the
   Budget Manager only. Android (W13) needs the same rule.

## Should-fix

2. **The hourly cap restarts with every recording.** `Schedule/NetTestManager.swift:95-97`.
   `BudgetManager` is created inside `runLoop`, and each start runs a throughput test at
   0 s. Failure case: a rider stops and starts 20 times in an hour (or recordings end
   and restart): 20 x 1.31 MB = 26 MB on the light profile, over the 18 MB hard cap.
   Fix: keep one `BudgetManager` in `NetTestManager` for the life of the app, on the
   absolute monotonic clock, and pass it into the loop.

3. **Nothing checks that a "cellular" connection is on cellular.**
   `Transport/NWByteConnection.swift:111-112`. The whole W20 claim rests on
   `requiredInterfaceType`, unverified on a device (report open item 1). Fix: in
   `.ready`, when `requireCellular` is true, check
   `connection.currentPath?.usesInterfaceType(.cellular) == true`; otherwise cancel and
   fail with `noNetwork`. Cheap, and it turns a silent Wi-Fi measurement into a failed
   test.

4. **A kept connection can be cancelled by the previous probe's timer.**
   `HTTP/CancelScope.swift:50-58`, `HTTP/HTTP1NetTestClient.swift:75`. `timer.cancel()`
   does not stop a timer that already woke; it can call `cancel(byDeadline:)` after the
   `!scope.isCancelled` check, cancelling the connection now stored in `kept`. The next
   probe fails with `.cancelled`, which is not in the stale list (line 102-103), so a
   good network gets `probe_err` other. Narrow window (a probe that passes at the 3 s
   deadline). Fix: detach the kept connection from the scope before keeping it (make
   `cancel` a no-op after a `finish()` call under the lock), or treat `.cancelled` on a
   reused connection as stale.

5. **Probe: the body is read before the status is judged.**
   `HTTP/HTTP1NetTestClient.swift:111-121`. A 429 or 5xx with a body over 64 KiB, a
   malformed body, or one that runs until close becomes `http` or `timeout`, which the
   server counts as a network failure, against plan section 3 ("endpoint trouble never
   counts as a network failure"). Fix: for a non-204 status return
   `statusError(head.status)` at once and close the connection without reading the body.

6. **A download of the wrong size passes.** `HTTP/HTTP1NetTestClient.swift:148-151`. Any
   200 is accepted: a 2 KB body gives a passed test with a meaningless kbps, and a body
   larger than asked runs until the cut and past the planned budget. Fix: stop reading
   at the requested size, and return `http` when a complete body is not exactly that
   size.

## Notes

7. `Transport/NWByteConnection.swift:30`: no `deinit`. An `NWConnection` released
   without `cancel()` stays open. Add `deinit { connection.cancel() }`.

8. Forced cellular reads correct: `requiredInterfaceType = .cellular` scopes DNS and the
   socket to the cellular interface, `prohibitedInterfaceTypes` is not needed with it,
   expensive and constrained paths are allowed by default (lines 49-50 are redundant but
   harmless). With no cellular path, or cellular data off for the app, the connection
   goes to `.waiting` and is reported at once as `no_network` and cancelled (lines
   113-115), so nothing hangs. A VPN is bypassed by the interface requirement; say so in
   the privacy text if it matters.

9. `Budget/BudgetManager.swift:32`: TLS bytes are not counted. Detailed profile: 15
   tests x 5.245 MB = 78.7 MB of the 80 MB cap; record overhead (about 0.5 percent) and
   handshakes of about 5 KB per new connection, up to 360 probe reconnects an hour in
   bad coverage, can pass the cap by 1 to 2 MB. Add a fixed allowance per new connection
   and about 1 percent on bodies.

10. `Schedule/NetTestManager.swift:63-69`: two concurrent `start` calls both pass
    `await stop()` and the first loop task is overwritten and never cancelled. Safe today
    because `RecordingManager` runs one `perform` at a time; guard it anyway (set the
    task inside one `loop.update`).

11. `Schedule/NetTestManager.swift:131`: one `test_err` for both directions
    (`down.error ?? up.error`) does not say which side failed. A consumer can only infer
    it from bytes. Worth a line in the contract notes.

12. `ios/App/ReceptionMonitor/Coordinators/AppCoordinator.swift:64-67`: an `http://`
    endpoint in the build setting is accepted in a release build, so tests would go in
    clear text. Accept `http` only under `#if DEBUG`. Until the placeholder host exists,
    every probe is `probe_err` dns, which the server reads as a network failure: do not
    ship a ride build before the hostname is real.

13. Checked and found sound: request framing and Host header; Content-Length, chunked
    (extensions, trailers) and until-close bodies with partial reads; 1xx skipping; the
    16 KiB head limit; memory (64 KiB reads, body discarded, never a 4 MB buffer);
    deadline and task cancellation through `CancelScope` (late attach is cancelled);
    ALPN `http/1.1`; the stale kept-alive retry; the rolling window arithmetic; the
    recorder hook (`stop()` runs after the tick loop even in a cancelled task, and each
    result lands on one tick).

14. `URLSessionNetTestClient` is not used by the app. Its Apple-only parts (task metrics
    ordering, `countOfBytesSent`) stay unverified, as the report's open item 2 says. Its
    cut uploads have the same overcount as finding 1.
