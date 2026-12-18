create table public.email_mfa_enrollments (
    user_id text primary key,
    email_hash text not null
);

-- Existing users with a verified Learni session keep their enrolled destination.
insert into public.email_mfa_enrollments (user_id, email_hash)
select distinct on (user_id) user_id, email_hash
from public.email_mfa_sessions
order by user_id, expires_at desc, proof_hash;

alter table public.email_mfa_enrollments enable row level security;
create policy account_owner on public.email_mfa_enrollments
    using (user_id = nullif(current_setting('learni.uid', true), ''))
    with check (user_id = nullif(current_setting('learni.uid', true), ''));
