create table public.admob_reward_receipts (
    transaction_id text primary key,
    nonce uuid not null unique,
    user_id text references public.profiles(user_id) on delete set null,
    granted boolean not null default false,
    created_at timestamptz not null default now()
);

alter table public.admob_reward_receipts enable row level security;
create policy account_owner on public.admob_reward_receipts
    using (user_id = nullif(current_setting('learni.uid', true), ''))
    with check (user_id = nullif(current_setting('learni.uid', true), ''));
