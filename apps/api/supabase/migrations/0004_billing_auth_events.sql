-- Additive billing metadata for a Stripe adapter and audited webhook delivery.
-- Existing membership rows remain free/pro and keep their current source value.
alter table public.memberships
  add column if not exists stripe_customer_id text,
  add column if not exists stripe_subscription_id text,
  add column if not exists stripe_price_id text;

create unique index if not exists memberships_stripe_subscription_id_uidx
  on public.memberships (stripe_subscription_id)
  where stripe_subscription_id is not null;

create table if not exists public.billing_webhook_events (
  provider text not null check (provider in ('stripe', 'revenuecat')),
  event_id text not null,
  event_type text not null,
  status text not null default 'processing' check (status in ('processing', 'processed', 'failed')),
  received_at timestamptz not null default now(),
  processed_at timestamptz,
  primary key (provider, event_id)
);

alter table public.billing_webhook_events enable row level security;
alter table public.billing_webhook_events force row level security;
revoke all on public.billing_webhook_events from public, anon, authenticated;
grant all on public.billing_webhook_events to service_role;

-- Membership writes stay server-only. Authenticated users may read only their own row.
revoke insert, update, delete on public.memberships from anon, authenticated;
grant select on public.memberships to authenticated;
