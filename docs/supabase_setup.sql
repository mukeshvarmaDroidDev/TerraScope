-- Run this once in Supabase: SQL Editor > New query > paste > Run.
create table if not exists public.analyses (
  id uuid primary key default gen_random_uuid(),
  user_id text not null,
  code text not null,
  created_at timestamptz not null default now(),
  area_name text not null,
  geometry jsonb not null,
  before_start date not null,
  before_end date not null,
  after_start date not null,
  after_end date not null,
  service text not null,
  area_ha double precision not null,
  changed_ha double precision not null,
  changed_percent double precision not null,
  categories jsonb not null,
  unique (user_id, code)
);

-- Nobody can read the table from a browser. Only our server has the secret key.
alter table public.analyses enable row level security;
revoke all on public.analyses from anon, authenticated;
grant select, insert, update, delete on public.analyses to service_role;
