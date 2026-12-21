# 0017 Hosted project: exposure settings and suite run (W00)

Status: open. Filed 2026-12-22 from docs/reviews/W05-review.md, finding 6 and note 12,
and the W05 fix round.

## Symptom

- The Data API's exposed schemas, the `/pg` route, pg_graphql and backups were not
  checked on a hosted project, since none exists yet.
- The Docker based `supabase start` publishes ports 54321 and 54322 on 0.0.0.0. The
  CLI's `[local] listen_address` works only for its native runtime and rejects
  `127.0.0.1` for Docker. Before the fix round `POST /pg/query` on 54321 answered SQL as
  postgres with no key; with `postgres-meta` left out (README, CI) it answers 500.
- exporter needs login on the hosted project; the suite accepts it only with a
  connection limit of 1 to 4.

## Evidence

Review note 12 and R10; fix round probes in docs/reports/W05.md.

## Why it matters

A wrong exposed schema list or a reachable `/pg` route on the hosted project would undo
the lockdown. On this machine, anyone on the local network can reach the local database
with the well known password while a stack runs.

## Scope to decide

W00: set exposed schemas to `public, graphql_public, rpc`; confirm pg_graphql is off or
sees nothing; confirm `/pg` is not public; set exporter login with
`connection limit 2`; run `supabase test db --remote` and
record the result. Owner: decide whether this machine gets a firewall rule for ports
54321 to 54324 while local stacks run.
