# core-nettest

Android active tests (plan section 3, W13): latency probes and throughput tests on the
cellular network, the Budget Manager and the scheduler. The rules match the iPhone app
(`ios/ReceptionCore/Sources/ReceptionNetTest`).

- `NetTestFactory` builds one `NetTestCoordinator` per recording; the coordinator is the
  recorder's `NetTestFeed`.
- Endpoint: `BuildConfig.TEST_ENDPOINT_BASE_URL`, default `https://rm-test.rzailabs.com`
  (not deployed yet). Override with `-Preceptionmonitor.testEndpoint=http://host:port`.

## Tests

```sh
. ~/tools/env.sh
./gradlew :core-nettest:testDebugUnitTest      # unit tests; the Worker test is skipped
core-nettest/scripts/worker-it.sh             # starts `wrangler dev` of worker/ on a free
                                              # port and runs WorkerIntegrationTest
```

`worker-it.sh` needs `npm ci` done once in `worker/` (npm 10 or newer, for example
`npx npm@11 ci`).
