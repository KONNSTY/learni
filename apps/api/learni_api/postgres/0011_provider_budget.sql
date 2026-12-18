create table public.provider_budget_holds (
    hold_id uuid primary key,
    user_id text references public.profiles(user_id) on delete set null,
    day date not null,
    seconds integer not null check (seconds >= 0),
    cost_cents numeric not null check (cost_cents >= 0)
);
create index provider_budget_holds_day_idx on public.provider_budget_holds (day, user_id);
alter table public.provider_budget_holds enable row level security;
create policy account_owner on public.provider_budget_holds
    using (user_id = nullif(current_setting('learni.uid', true), ''))
    with check (user_id = nullif(current_setting('learni.uid', true), ''));

create table public.provider_daily_costs (day date primary key, cost_cents numeric not null check (cost_cents >= 0));
insert into public.provider_daily_costs (day, cost_cents) select day, sum(cost_cents) from public.usage_daily group by day;

create or replace function public.learni_daily_cost(target_day date)
returns numeric language sql stable security definer set search_path = pg_catalog, public as $$
    select coalesce((select cost_cents from public.provider_daily_costs where day = target_day), 0)
         + coalesce((select sum(cost_cents) from public.provider_budget_holds where day = target_day), 0)
$$;

create function public.learni_prune_budget_holds()
returns void language sql security definer set search_path = pg_catalog, public as $$
    delete from public.provider_budget_holds where day < (now() at time zone 'UTC')::date - 1
$$;
revoke execute on function public.learni_prune_budget_holds() from public;
