-- Counts AI calls per day, so a public demo cannot run up an unlimited bill.
create table public.ai_calls_per_day (
  day date primary key,
  calls integer not null
);

-- Row level security with no policies: only the server's secret key can use this table.
alter table public.ai_calls_per_day enable row level security;
revoke all on public.ai_calls_per_day from anon, authenticated;
grant select, insert, update on public.ai_calls_per_day to service_role;

-- Adds one call and returns true, or returns false if today's limit is used up.
create function public.count_ai_call(daily_limit integer)
returns boolean
language plpgsql
set search_path = ''
as $$
begin
  insert into public.ai_calls_per_day as t (day, calls)
  values ((now() at time zone 'utc')::date, 1)
  on conflict (day) do update set calls = t.calls + 1 where t.calls < daily_limit;
  return found;
end;
$$;

revoke execute on function public.count_ai_call(integer) from public, anon, authenticated;
grant execute on function public.count_ai_call(integer) to service_role;
