alter table public.memberships
  add column stripe_event_created bigint check (stripe_event_created >= 0),
  add column revenuecat_event_timestamp_ms bigint check (revenuecat_event_timestamp_ms >= 0);
