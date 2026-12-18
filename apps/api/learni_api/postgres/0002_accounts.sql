create table public.account_deletions (
    uid_hash bytea primary key,
    pending_uid text,
    requested_at timestamptz not null default now()
);

create function public.reject_deleted_profile() returns trigger
language plpgsql set search_path = pg_catalog, public as $$
begin
    perform pg_advisory_xact_lock(hashtextextended(new.user_id, 0));
    if exists (select 1 from public.account_deletions
               where uid_hash = sha256(convert_to(new.user_id, 'UTF8'))) then
        raise exception 'account is deleted' using errcode = 'P0001';
    end if;
    return new;
end;
$$;

create trigger reject_deleted_profile before insert on public.profiles
    for each row execute function public.reject_deleted_profile();

create table public.email_mfa_challenges (
    challenge_id uuid primary key,
    user_id text not null,
    email_hash text not null,
    auth_time bigint not null,
    code_hash text not null,
    attempts smallint not null default 0 check (attempts between 0 and 5),
    created_at timestamptz not null default now(),
    expires_at timestamptz not null default (now() + interval '5 minutes'),
    used_at timestamptz
);

create index email_mfa_challenges_email_idx on public.email_mfa_challenges (email_hash, created_at desc);
create index email_mfa_challenges_owner_idx on public.email_mfa_challenges (user_id);

create table public.email_mfa_sessions (
    proof_hash text primary key,
    user_id text not null,
    auth_time bigint not null,
    email_hash text not null,
    expires_at timestamptz not null default (now() + interval '30 days')
);

create index email_mfa_sessions_owner_idx on public.email_mfa_sessions (user_id);
