# Supabase (database, RLS, geometry)

Plan section 2 ("Postgres"), sections 5 and 6. Local stack only until W00 sets up the
hosted project.

- `migrations/`: schemas, tables, roles, the lockdown, and generated data migrations
  (config, operators, one per geometry version).
- `scripts/gen_data_migrations.py`: writes the data migrations from `schema/`.
- `tests/`: pgTAP. They prove that anon, authenticated and service_role read, write and
  execute nothing in `app` and `api`, that exporter reads only the `api` views, that no
  schema outside Supabase's own (`public` included) holds anything they can reach, that
  service_role executes only the allowlisted RPCs in `rpc`, and that the geometry matches
  W02. CI runs them (`.github/workflows/ci.yml`, job `database`).

```
. ~/tools/env.sh
supabase start -x studio,mailpit,logflare,vector,imgproxy,edge-runtime,supavisor,postgres-meta
supabase db reset          # applies every migration on a fresh database
supabase test db           # pgTAP suite
python3 supabase/scripts/gen_data_migrations.py check
supabase stop
```

New geometry version (W02 output in `schema/geometry/<v>/`):

```
python3 supabase/scripts/gen_data_migrations.py geometry --version <v> --timestamp <yyyymmddhhmmss>
```

It checks the files against `manifest.json` and writes a new migration that imports the
version and adds it to `accepted_geom_versions`. Never edit an applied migration.

Schemas:

- `app` is server only: RLS on, no policies, no grants to anon, authenticated or
  service_role.
- `api` holds the public views; only the role `exporter` reads them.
- `rpc` holds W06's RPCs and nothing else. Each is SECURITY DEFINER with
  `search_path = ''` and EXECUTE for service_role only; anon and authenticated have no
  USAGE on the schema. The grant pattern is in `migrations/20261222000200_rpc_schema.sql`;
  every RPC goes on the allowlist in `tests/05_exposed_schemas.test.sql`.
- `public` holds nothing of ours. Supabase's default grants to anon, authenticated and
  service_role for new objects there are revoked (`20261222000100`).

Exposed schemas of the Data API: `public`, `graphql_public` and `rpc`. Never `app` or
`api`. On the hosted project set the same list in the API settings. Set exporter's login
and password out of band (never in git), with a connection limit, which the suite
requires: `alter role exporter with login password '...' connection limit 2;`

Local stack safety: the Docker based `supabase start` always publishes its ports on
every interface (the CLI rejects `127.0.0.1` for the Docker runtime), and the database
answers to the well known local password. Leaving `postgres-meta` out removes the
gateway's `/pg` route, which answered SQL as postgres with no key. Never load real rides
into a local stack, and stop it when done.
