# Supabase (database, RLS, geometry)

Plan section 2 ("Postgres"), sections 5 and 6. Local stack only until W00 sets up the
hosted project.

- `migrations/`: schemas, tables, roles, the lockdown, and generated data migrations
  (config, operators, one per geometry version).
- `scripts/gen_data_migrations.py`: writes the data migrations from `schema/`.
- `tests/`: pgTAP. They prove that anon, authenticated and service_role read, write and
  execute nothing in `app` and `api`, that exporter reads only the `api` views, and that
  the geometry matches W02.

```
. ~/tools/env.sh
supabase start -x studio,mailpit,logflare,vector,imgproxy,edge-runtime,supavisor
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

Schemas: `app` is server only (RLS on, no policies, no grants to anon or authenticated;
service_role gets EXECUTE on W06's RPCs only). `api` holds the public views; only the role
`exporter` reads them. Neither schema is in the Data API's exposed schemas. On the hosted
project, keep them out of the exposed schemas setting, and set exporter's login and
password out of band (never in git).
