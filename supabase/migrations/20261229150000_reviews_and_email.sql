-- Alerts that need a human, what was decided, and what happened afterwards.
create table public.alerts (
  id uuid primary key, -- random, and different from the alert's own id
  created_at timestamptz not null default now(),
  run_id text not null,
  alert_id text not null,
  title text not null,
  severity text not null,
  raw jsonb not null
);
create table public.decisions (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  alert_ref uuid not null references public.alerts (id),
  action text not null,
  status text not null,
  steps jsonb not null -- every agent and judge output
);
create table public.chat_messages (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  alert_ref uuid not null references public.alerts (id),
  role text not null check (role in ('user', 'assistant')),
  content text not null
);
create table public.review_events (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  alert_ref uuid not null references public.alerts (id),
  event text not null
);
create index on public.decisions (alert_ref);
create index on public.chat_messages (alert_ref, id);
create index on public.review_events (alert_ref, id);

-- Counts emails per day, so a public demo cannot flood the inbox.
create table public.emails_per_day (
  day date primary key,
  emails integer not null
);

-- Row level security with no policies: only the server's secret key can use these tables.
alter table public.alerts enable row level security;
alter table public.decisions enable row level security;
alter table public.chat_messages enable row level security;
alter table public.review_events enable row level security;
alter table public.emails_per_day enable row level security;
revoke all on public.alerts, public.decisions, public.chat_messages, public.review_events, public.emails_per_day
  from anon, authenticated, service_role;
grant select, insert on public.alerts, public.decisions, public.chat_messages, public.review_events
  to service_role;
grant select, insert, update on public.emails_per_day to service_role;

-- Adds one email and returns true, or returns false if today's limit is used up.
create function public.count_email(daily_limit integer)
returns boolean
language plpgsql
set search_path = ''
as $$
begin
  insert into public.emails_per_day as t (day, emails)
  values ((now() at time zone 'utc')::date, 1)
  on conflict (day) do update set emails = t.emails + 1 where t.emails < daily_limit;
  return found;
end;
$$;
revoke execute on function public.count_email(integer) from public, anon, authenticated;
grant execute on function public.count_email(integer) to service_role;
