-- Request connections bind a verified Firebase UID for the duration of a transaction.
create table public.studio_notes (
    user_id text not null references public.profiles(user_id) on delete cascade,
    language text not null references public.languages(code),
    note_id uuid not null,
    body text not null check (char_length(body) between 1 and 400),
    created_at timestamptz not null default now(),
    primary key (user_id, language, note_id)
);

do $$
declare
    tab text;
begin
    foreach tab in array array[
        'profiles', 'memberships', 'learner_state', 'item_states', 'studio_progress', 'studio_activity',
        'studio_notes', 'tutor_profiles', 'usage_daily', 'issued_exercises', 'analytics_events',
        'email_mfa_challenges', 'email_mfa_sessions', 'league_entries', 'friendships'
    ] loop
        execute format('alter table public.%I enable row level security', tab);
        execute format(
            'create policy account_owner on public.%I using (user_id = nullif(current_setting(%L, true), %L))
             with check (user_id = nullif(current_setting(%L, true), %L))',
            tab, 'learni.uid', '', 'learni.uid', ''
        );
    end loop;
end $$;

-- The cost cap uses only a daily total. Stripe gets only the UID linked to the signed event.
create function public.learni_daily_cost(target_day date)
returns numeric language sql stable security definer set search_path = pg_catalog, public as $$
    select coalesce(sum(cost_cents), 0) from public.usage_daily where day = target_day
$$;

create function public.learni_stripe_accounts(customer text)
returns table (user_id text) language sql stable security definer set search_path = pg_catalog, public as $$
    select memberships.user_id from public.memberships where stripe_customer_id = customer limit 2
$$;

create function public.learni_prune_mfa()
returns void language sql security definer set search_path = pg_catalog, public as $$
    delete from public.email_mfa_challenges where created_at <= now() - interval '24 hours';
    delete from public.email_mfa_sessions where expires_at <= now();
$$;

revoke execute on function public.learni_daily_cost(date), public.learni_stripe_accounts(text), public.learni_prune_mfa() from public;
