# W13 review: Android active tests

Reviewer: Fable 5.2, standard review, read only. Scope:
`git diff 8c33ae2^1 8c33ae2 -- android/core-nettest android/app`, against plan sections 3
and 7, the W13 row, `docs/reports/W13.md`, and the bug classes of
`docs/reviews/W20-review.md`. Gradle was not run (memory), so nothing here is backed by a
test run of mine; findings come from reading the code and from OkHttp and Android
behaviour as I know it. Not reported, as agreed: cut upload bytes (ticket 0011), the
start/close hooks, bytes recorded at test end.

Paths are under `android/core-nettest/src/main/java/com/rzailabs/receptionmonitor/nettest/`.

Verdict: no blocker. 6 should-fix, 7 notes.

## Blocker

None.

## Should-fix

1. **The hourly cap restarts with every recording (W20 should-fix 2).**
   `NetTestCoordinator.kt:85`, `NetTestFactory.kt:39-52`. Each session builds its own
   `BudgetManager`, and the throughput grid starts at 0, so every Start runs a 1.3 MB
   test at once. Failure case: 20 start and stop cycles a minute apart move about 26 MB
   in light, over the 18 MB cap. Fix: one `BudgetManager` per profile held by
   `NetTestFactory` and passed to each coordinator (the clock is already absolute
   monotonic time). Test: the iOS one, 20 cycles give 13 tests.

2. **A name lookup that hangs outlives every time limit.** `http/CallRunner.kt:35-49`,
   `net/CellularNetworkBinding.kt:37`. The timer only calls `call.cancel()`, and
   `runCall` then waits for `call.execute()` to return. `Network.getAllByName` is a
   blocking native call that neither `cancel()` nor the thread interrupt ends. Failure
   case: the kept connection died in a dead zone and the DNS cache entry expired; the
   next probe sits in the resolver for its own timeout (many seconds) instead of 3 s.
   Since one test runs at a time and missed slots are not caught up, failed probes go
   missing in exactly the bad coverage. On Stop the job cannot finish either, so
   `release()` of the cellular request waits for the resolver. Fix: do not wait for the
   blocked thread. Run the call with `enqueue` and `suspendCancellableCoroutine`, resume
   with a timeout at the limit, and let the late callback be dropped; or resolve in a
   separate bounded step. Test: a `BoundNetwork.lookup` that sleeps 10 s; the probe must
   return `timeout` within the limit and a cancel must return within 1 s.

3. **A download of the wrong size passes, and nothing caps it (W20 should-fix 6).**
   `http/HttpThroughputTester.kt:66-80`. Any 2xx body is read to its end. Failure cases:
   the asset layer answers 200 with a small page for a missing file, and the sample shows
   a "complete" download of a few hundred bytes with a kbps; a longer or endless body is
   read for the whole cut, and at 100 Mbit/s 5 s is about 60 MB, past the hard cap in one
   test. Fix: a `Content-Length` other than `params.downBytes` is `http` without reading;
   stop reading at `downBytes` and treat more as `http`; a complete body of another size
   is `http`. Tests for all three.

4. **Lookup failures count as network failures, also when the endpoint does not exist.**
   `http/Failures.kt:39,47`, `http/Transfer.kt:36-37`. `rm-test.rzailabs.com` is not
   deployed (report open item 4). Until it is, every probe is `probe_ok = false` with
   `dns`, and every throughput test writes 0.0 kbps both ways. The server's `stall` rule
   (two failed probes in a row) would then mark the whole ride. Fix: make the deployed
   endpoint a written precondition of W14; and in the app, give `dns` and `no_network`
   failures no kbps (not 0.0) until one probe of this ride has succeeded. A server rule
   that ignores rides with no successful probe would also do, as a ticket.

5. **The startup of the cellular request is recorded as coverage failure.**
   `NetTestCoordinator.kt:108-112`, `schedule/TestScheduler.kt:31-32`. Probe and
   throughput are both due at start. With Wi-Fi as the default network the cellular
   network needs time to come up (not measured, report open item 3). If that passes 3 s,
   the first probe is `no_network` and the first throughput test is 0.0 kbps both ways,
   on every ride. Fix: start the schedule at the first `onAvailable`, or after a bounded
   grace (10 s) when none comes; from then on `no_network` is a real result.

6. **Upload body bytes are dropped from the budget when the answer is not 2xx.**
   `http/HttpThroughputTester.kt:46,125-126`. `Transfer.failed(failure)` carries 0 bytes
   and `wire` is built from `up.first.bytes`, so a 429 or 5xx after the full body counts
   heads only. Failure case: a rate limited hour in detailed sends 15 MB the Budget
   Manager never sees. Fix: return the handed over bytes for the budget separately from
   the reading's bytes. The ticket 0011 change touches the same lines; check it covers
   this case and add a 503 upload test that asserts `wireBytes`.

## Notes

7. `NetTestCoordinator.kt:165`: `device()` runs outside any try. An exception there ends
   the loop coroutine with an uncaught exception; the app scope has a `SupervisorJob`
   but no handler, so on Android the app crashes. Wrap it and treat a failure as unknown.

8. `net/CellularNetworkBinding.kt:46-49,80`: a callback already running on the
   connectivity thread can set `state` after `release()` cleared it. Harmless today (one
   binding per session, never awaited after release). Cheap guard: ignore callbacks when
   `requested` is false. Also `acquire()` failing (line 66) is never retried, so the
   whole ride records `no_network`; log it in the stats.

9. `http/HttpProber.kt:53`, `http/Failures.kt:60`: any 2xx is a good probe; iOS takes
   only 204, which is what `worker/src/ping.ts` sends. Align on 204.

10. `http/HttpThroughputTester.kt:44-45`: the upload runs after a download that ended in
    `endpoint` (429). Skipping it would spare a rate limited endpoint 256 KB to 1 MB.

11. Budget undercounts, same class as W20 note 9: TLS handshakes (one per reconnect, so
    most in bad coverage), DNS, and on HTTP/2 the data still in flight when a cut resets
    the stream. All bounded by the planned bytes per test; worth one line in the README.

12. Test gaps besides those named above: `NetTestFactory` has no test; no test that
    `requestNetwork` throwing leaves the binding usable; no test that a callback after
    `release()` is ignored; no test of a real lookup failure through the coordinator.
    The cellular binding itself is only run in Robolectric (report open item 3), so
    "tests on cellular with Wi-Fi joined" stays unverified until a phone run.

13. Checked and found sound: the request is `TRANSPORT_CELLULAR` plus INTERNET, sockets
    come from `Network.getSocketFactory` and names from `Network.getAllByName`, no
    process binding, so only test traffic is forced onto cellular. Acquire and release
    are paired through `invokeOnCompletion`, also for a job cancelled before it began.
    One OkHttp client and pool per `Network`, old pool emptied on change, no retries or
    redirects. Probe and download judge the status before any body is read, and closing
    the unread body does not block. `runCall`'s `call.cancel()` after a finished call
    does not close the pooled connection. Battery rule matches the plan plus the agreed
    "unless charging". Roaming unknown does not skip. `CHANGE_NETWORK_STATE` is a normal
    permission.
