-- One memory table per agent. Agents never read each other's.
create table public.memory_collector (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  entry jsonb not null
);
create table public.memory_analyst (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  entry jsonb not null
);
create table public.memory_actor (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  entry jsonb not null
);
create index on public.memory_collector ((entry->>'source'), id desc);
create index on public.memory_analyst ((entry->>'source'), id desc);

-- One row per processed alert, with every step inside "record".
create table public.audit_log (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  run_id text not null,
  alert_id text not null,
  final_action text not null,
  final_status text not null,
  corrected boolean not null,
  test_mode boolean not null,
  record jsonb not null
);
create index on public.audit_log (run_id, id);

-- Row level security with no policies: only the server's secret key can use these tables.
-- The server may add and read rows, but not change or delete them.
alter table public.memory_collector enable row level security;
alter table public.memory_analyst enable row level security;
alter table public.memory_actor enable row level security;
alter table public.audit_log enable row level security;
revoke all on public.memory_collector, public.memory_analyst, public.memory_actor, public.audit_log
  from anon, authenticated, service_role;
grant select, insert on public.memory_collector, public.memory_analyst, public.memory_actor, public.audit_log
  to service_role;
