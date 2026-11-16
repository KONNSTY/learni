-- Password logins get no client session until a short-lived email challenge is consumed.
create table if not exists public.email_mfa_challenges (
    challenge_id uuid primary key,
    user_id uuid not null references auth.users(id) on delete cascade,
    email_hash text not null,
    code_hash text not null,
    attempts smallint not null default 0 check (attempts between 0 and 5),
    created_at timestamptz not null default now(),
    expires_at timestamptz not null,
    used_at timestamptz
);

create index if not exists email_mfa_challenges_email_created_idx
    on public.email_mfa_challenges (email_hash, created_at desc);

-- Backend API routes reject email-provider JWTs unless their Supabase session was
-- explicitly authorized after OTP verification. This also invalidates old direct-login sessions.
create table if not exists public.email_mfa_sessions (
    session_id uuid primary key,
    user_id uuid not null references auth.users(id) on delete cascade,
    authorized_at timestamptz not null default now(),
    expires_at timestamptz not null default (now() + interval '30 days')
);

alter table public.email_mfa_challenges enable row level security;
alter table public.email_mfa_challenges force row level security;
alter table public.email_mfa_sessions enable row level security;
alter table public.email_mfa_sessions force row level security;
revoke all on public.email_mfa_challenges from public, anon, authenticated;
revoke all on public.email_mfa_sessions from public, anon, authenticated;
grant all on public.email_mfa_challenges to service_role;
grant all on public.email_mfa_sessions to service_role;

create or replace function public.issue_email_mfa_challenge(
    p_challenge_id uuid,
    p_user_id uuid,
    p_email_hash text,
    p_code_hash text
) returns boolean
language plpgsql
security definer
set search_path = pg_catalog, public
as $$
declare
    v_now timestamptz := now();
begin
    -- A per-email lock makes cooldown and daily send limits effective across API replicas.
    perform pg_advisory_xact_lock(hashtextextended(p_email_hash, 0));
    if exists (
        select 1 from public.email_mfa_challenges
        where email_hash = p_email_hash and created_at > v_now - interval '60 seconds'
    ) or (
        select count(*) from public.email_mfa_challenges
        where email_hash = p_email_hash and created_at > v_now - interval '24 hours'
    ) >= 5 then
        return false;
    end if;

    update public.email_mfa_challenges
       set used_at = coalesce(used_at, v_now)
     where email_hash = p_email_hash and used_at is null;

    insert into public.email_mfa_challenges (challenge_id, user_id, email_hash, code_hash, expires_at)
    values (p_challenge_id, p_user_id, p_email_hash, p_code_hash, v_now + interval '5 minutes');
    return true;
end;
$$;

create or replace function public.verify_email_mfa_challenge(
    p_challenge_id uuid,
    p_email_hash text,
    p_code_hash text
) returns uuid
language plpgsql
security definer
set search_path = pg_catalog, public
as $$
declare
    v_row public.email_mfa_challenges%rowtype;
begin
    select * into v_row from public.email_mfa_challenges
     where challenge_id = p_challenge_id for update;
    if not found or v_row.used_at is not null or v_row.expires_at <= now()
       or v_row.email_hash <> p_email_hash or v_row.attempts >= 5 then
        return null;
    end if;

    update public.email_mfa_challenges
       set attempts = attempts + 1,
           used_at = case when code_hash = p_code_hash then now()
                          when attempts + 1 >= 5 then now()
                          else used_at end
     where challenge_id = p_challenge_id;

    if v_row.code_hash = p_code_hash then
        return v_row.user_id;
    end if;
    return null;
end;
$$;

create or replace function public.discard_email_mfa_challenge(p_challenge_id uuid)
returns boolean
language sql
security definer
set search_path = pg_catalog, public
as $$
    update public.email_mfa_challenges set used_at = coalesce(used_at, now())
     where challenge_id = p_challenge_id and used_at is null
    returning true
$$;

create or replace function public.authorize_email_mfa_session(p_session_id uuid, p_user_id uuid)
returns boolean
language plpgsql
security definer
set search_path = pg_catalog, public
as $$
begin
    insert into public.email_mfa_sessions (session_id, user_id, authorized_at, expires_at)
    values (p_session_id, p_user_id, now(), now() + interval '30 days')
    on conflict (session_id) do update
      set user_id = excluded.user_id, authorized_at = excluded.authorized_at, expires_at = excluded.expires_at;
    return true;
end;
$$;

revoke all on function public.issue_email_mfa_challenge(uuid, uuid, text, text) from public, anon, authenticated;
revoke all on function public.verify_email_mfa_challenge(uuid, text, text) from public, anon, authenticated;
revoke all on function public.discard_email_mfa_challenge(uuid) from public, anon, authenticated;
revoke all on function public.authorize_email_mfa_session(uuid, uuid) from public, anon, authenticated;
grant execute on function public.issue_email_mfa_challenge(uuid, uuid, text, text) to service_role;
grant execute on function public.verify_email_mfa_challenge(uuid, text, text) to service_role;
grant execute on function public.discard_email_mfa_challenge(uuid) to service_role;
grant execute on function public.authorize_email_mfa_session(uuid, uuid) to service_role;
