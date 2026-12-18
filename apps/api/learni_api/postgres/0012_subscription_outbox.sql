create table public.billing_subscriptions (
    user_id text not null references public.profiles(user_id) on delete cascade,
    provider text not null check (provider in ('stripe', 'revenuecat')),
    subscription_id text not null,
    tier text not null,
    status text not null,
    trial boolean not null,
    expires_at timestamptz,
    event_time bigint,
    primary key (user_id, provider, subscription_id),
    unique (provider, subscription_id)
);
insert into public.billing_subscriptions (user_id, provider, subscription_id, tier, status, trial, expires_at, event_time)
select user_id, source,
       case when source = 'stripe' then coalesce(stripe_subscription_id, 'legacy:' || user_id) else 'legacy:' || user_id end,
       tier, status, trial, expires_at,
       case when source = 'stripe' then stripe_event_created else revenuecat_event_timestamp_ms end
from public.memberships
where source in ('stripe', 'revenuecat');

alter table public.billing_subscriptions enable row level security;
create policy account_owner on public.billing_subscriptions
    using (user_id = nullif(current_setting('learni.uid', true), ''))
    with check (user_id = nullif(current_setting('learni.uid', true), ''));

create table public.billing_mail_outbox (
    message_id text primary key,
    user_id text not null references public.profiles(user_id) on delete cascade,
    event text not null check (event in ('subscription.confirmed', 'subscription.canceled')),
    payload jsonb not null,
    attempts integer not null default 0,
    available_at timestamptz not null default now(),
    claim_token uuid
);
create index billing_mail_pending_idx on public.billing_mail_outbox(available_at);
