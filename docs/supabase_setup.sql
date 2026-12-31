-- Run this in Supabase: SQL Editor > New query > paste > Run. Running it again does no harm.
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

create table if not exists public.recent_areas (
  id uuid primary key default gen_random_uuid(),
  user_id text not null,
  code text not null,
  created_at timestamptz not null default now(),
  geometry jsonb not null,
  area_ha double precision not null,
  unique (user_id, code)
);

-- Nobody can read the tables from a browser. Only our server has the secret key.
alter table public.analyses enable row level security;
revoke all on public.analyses from anon, authenticated;
grant select, insert, update, delete on public.analyses to service_role;

alter table public.recent_areas enable row level security;
revoke all on public.recent_areas from anon, authenticated;
grant select, insert, update, delete on public.recent_areas to service_role;

-- Places saved by signed-in users of the new website (React).
create table if not exists public.saved_places (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  created_at timestamptz not null default now(),
  name text not null check (char_length(name) between 1 and 80),
  corners jsonb not null check (jsonb_typeof(corners) = 'array' and pg_column_size(corners) < 200000),
  area_ha double precision not null check (area_ha > 0),
  before_start date not null,
  before_end date not null,
  after_start date not null,
  after_end date not null,
  changed_ha double precision not null check (changed_ha >= 0),
  changes jsonb not null check (jsonb_typeof(changes) = 'array' and pg_column_size(changes) < 20000)
);
create index if not exists saved_places_user on public.saved_places (user_id, created_at desc);

-- The database itself makes sure that everybody sees and changes only their own places.
alter table public.saved_places enable row level security;
revoke all on public.saved_places from anon, authenticated;
grant select, insert, delete on public.saved_places to authenticated;
drop policy if exists "Read own places" on public.saved_places;
drop policy if exists "Add own places" on public.saved_places;
drop policy if exists "Delete own places" on public.saved_places;
create policy "Read own places" on public.saved_places for select to authenticated using ((select auth.uid()) = user_id);
create policy "Add own places" on public.saved_places for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "Delete own places" on public.saved_places for delete to authenticated using ((select auth.uid()) = user_id);
