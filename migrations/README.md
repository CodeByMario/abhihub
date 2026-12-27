# Database migrations

Every schema change gets its own SQL file here, committed with the code that needs it.

- Name: `YYYYMMDD_NN_short_description.sql`, for example `20261227_01_add_outbox_index.sql`
- Never edit a file that has already run on production. Add a new one.
- Write it so it is safe to run twice (`IF NOT EXISTS`, `IF EXISTS`).
- Put the undo statements in a comment at the top.
- Run it on a staging copy first, then production, in file-name order.
- Record each run:

```sql
create table if not exists abhihub.schema_migrations (
  name text primary key,
  applied_at timestamptz not null default now()
);
insert into abhihub.schema_migrations (name) values ('<file name>') on conflict do nothing;
```
