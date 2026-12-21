# 0018: W13 review follow-ups (Android active tests)

Status: open. Notes and leftovers of docs/reviews/W13-review.md after the fix run on
branch fix-android-lifecycle (should-fix 1 to 6 and note 7 are fixed there; see
docs/reports/W09.md, "Fix round").

## Items
1. Should-fix 4, rest: the deployed test endpoint (`rm-test.rzailabs.com`) must be a
   written precondition of W14. Until one probe of a ride passes, the app now drops the
   0.0 kbps of `dns` and `no_network` throughput failures, but every probe still records
   `probe_ok = false, dns`, and the server's `stall` rule would mark such a ride. Decide a
   server rule that ignores rides with no passed probe (W06 or W07).
2. iOS parity for two Android rules added in this fix run: the schedule waits up to 10 s
   for the network before the first test (should-fix 5), and `dns` or `no_network`
   throughput failures carry no kbps until a probe passed (should-fix 4). iOS
   `NetTestManager` has neither.
3. Note 8: `CellularNetworkBinding` callbacks after `release()` can set state; ignore them
   when not requested. `acquire()` failing is never retried; count it in the stats.
4. Note 9: a probe passes on any 2xx; iOS and the Worker use 204 only. Align on 204.
5. Note 10: skip the upload after a download that ended `endpoint` (429), to spare a rate
   limited endpoint.
6. Note 11: budget undercounts (TLS handshakes, DNS, HTTP/2 data in flight at a cut);
   one line in core-nettest/README.md.
7. Note 12: test gaps: `NetTestFactory` (now holds the shared Budget Manager) has no test;
   `requestNetwork` throwing; a callback after `release()`; a real lookup failure through
   the coordinator. Cellular binding with Wi-Fi joined stays for a phone run.
8. A call thread blocked in a hung lookup is dropped, not stopped (`runCall`); it ends
   when the resolver gives up. Watch the thread count on the first device ride.
