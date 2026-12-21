# Test endpoint (Cloudflare Worker)

The small endpoint the apps use for latency and throughput tests. Plan section 7,
decision 12. It stores nothing and logs nothing.

## Routes

| Route | Answer |
|---|---|
| `GET /ping` | `204`, empty body. `X-Asn-Group`: the network that carried the request (from `request.cf.asn`, mapped in `src/asn-groups.ts` to an Israeli mobile network group, or `other`). `X-Colo`: the Cloudflare site that answered (three letters, or `unknown`; the apps must omit `colo` from the sample when it is `unknown`, since the sample schema accepts three capital letters only). The raw ASN is never returned. |
| `GET /down-1m.bin` | `200`, 1,048,576 random bytes. Static asset |
| `GET /down-4m.bin` | `200`, 4,194,304 random bytes. Static asset |
| `POST /up` | Reads the body and discards it. `204` with `X-Received-Bytes` up to 1,048,576 bytes; `413` above that (by `Content-Length`, or as soon as a streamed body passes the limit); `400` for a malformed `Content-Length` |
| anything else | empty `404`; a wrong method on `/ping` or `/up` is `405` with `Allow` |

Every Worker response has `Cache-Control: no-store`. The download files have
`Cache-Control: no-store, no-transform` (`public/_headers`), so no proxy caches or
recompresses them. Query strings are ignored, so the apps may add a cache buster.

The download files are served by Cloudflare's asset layer and never run the Worker, so
they do not count against the free plan's 100,000 Worker requests a day. Only `/ping`
and `/up` do.

The `.bin` files are not in git. `scripts/gen-assets.mjs` writes them; `wrangler dev`
and `wrangler deploy` run it through the `build` command, and the test scripts run it
first.

## Local work

```sh
npm ci            # npm 10 or newer (the Debian npm 9.2 fails on vitest's peer set)
npm test          # Worker routes inside workerd (Vitest + @cloudflare/vitest-plugin)
npm run test:dev  # starts `wrangler dev` and probes the real asset layer and routes
npm run typecheck
npm run check:nolog   # fails if src/ contains any console call
npm run dev       # http://localhost:8787
```

## Deploy (owner only, after the go-ahead)

Plan W08 S2. Nothing here has been run yet.

1. **Zone.** A Worker custom domain needs the `rzailabs.com` zone on Cloudflare
   (Cloudflare DNS). If the zone's DNS is elsewhere, decide first: move DNS to
   Cloudflare, or a CNAME setup, before going on.
2. **Hostname.** Pick the hostname (decision 14 says a subdomain of rzailabs.com; the
   config suggests `rm-test.rzailabs.com`). Use a single label under `rzailabs.com`
   so the free Universal SSL certificate covers it. The apps compile this hostname in.
   In `wrangler.jsonc`, uncomment the `routes` line and set the hostname.
3. **Sign in and deploy.**
   ```sh
   npm ci
   npx wrangler login
   npx wrangler deploy
   ```
   `workers_dev` and `preview_urls` are off, so the Worker answers only on the custom
   domain.
4. **No logging.** In the dashboard, Workers and Pages, this Worker, Settings,
   Observability: check that Workers Logs and Traces are off. Check that no Logpush job
   covers Workers trace events. Do not attach a Tail Worker.
5. **Rate limiting rule** (Security, WAF, Rate limiting rules), so one curl loop cannot
   burn the day's 100,000 Worker requests and stop every probe:
   - Expression (the whole host except the two static files, so a loop on a missing
     path such as `/x` cannot burn the quota either):
     `(http.host eq "rm-test.rzailabs.com" and not http.request.uri.path in {"/down-1m.bin" "/down-4m.bin"})`
   - Counting by IP, period 10 seconds, action Block, duration 10 seconds (the free
     plan's fixed values; not verified that the free plan allows this exact rule).
   - Threshold: start at 50 requests per 10 seconds. Mobile networks put many phones
     behind one address (carrier NAT), and a full train on one operator may share a
     few addresses. One phone sends about one request every 10 to 15 seconds, so a
     tight limit would block real riders.
   - A blocked request never reaches the Worker and does not count as a Worker request.
6. **Probe from a phone on mobile data** (Wi-Fi off):
   ```sh
   curl -si https://rm-test.rzailabs.com/ping
   curl -s -o /dev/null -w '%{http_code} %{size_download}\n' https://rm-test.rzailabs.com/down-1m.bin
   ```
   Note `X-Colo` and `X-Asn-Group` per operator. Plan section 12 asks which Cloudflare
   site answers Israeli mobile traffic; if `X-Asn-Group` is `other` on a known operator,
   add its ASN to `src/asn-groups.ts`.
7. **Watch the quota** for the first weeks: Workers and Pages, Overview, requests per
   day. Near 100,000 a day, take the 5 USD plan (plan section 7).

## Network groups

`src/asn-groups.ts` holds the ASN list. The group names must match `network_group` in
`schema/operators.json` (W01); a test in `test/routes.test.ts` reads that file and
fails on any other name. ASN holders were read from RIPEstat on 2026-12-21;
whether each network's mobile traffic leaves through those ASNs is not verified.
