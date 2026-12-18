-- The signed webhook and the pending Firestore projection commit together.
create sequence public.entitlement_revisions;
alter table public.memberships
    add column entitlement_revision bigint,
    add column entitlement_synced_at timestamptz;

update public.memberships set entitlement_revision = nextval('public.entitlement_revisions')
where source in ('stripe', 'revenuecat') or tier = 'pro';

create index memberships_entitlement_pending_idx on public.memberships (entitlement_revision)
where entitlement_revision is not null and entitlement_synced_at is null;

create function public.learni_queue_entitlement()
returns trigger language plpgsql set search_path = pg_catalog, public as $$
begin
    if tg_op = 'INSERT' then
        if new.tier = 'free' and new.source = 'none' then
            return new;
        end if;
    elsif (new.tier, new.status, new.trial, new.expires_at)
          is not distinct from (old.tier, old.status, old.trial, old.expires_at) then
        return new;
    end if;
    new.entitlement_revision := nextval('public.entitlement_revisions');
    new.entitlement_synced_at := null;
    return new;
end;
$$;

create trigger queue_entitlement before insert or update of tier, status, trial, expires_at
on public.memberships for each row execute function public.learni_queue_entitlement();

create function public.learni_pending_entitlements()
returns table (user_id text) language sql stable security definer set search_path = pg_catalog, public as $$
    select memberships.user_id from public.memberships
    where entitlement_revision is not null and entitlement_synced_at is null
    order by entitlement_revision limit 25
$$;

revoke execute on function public.learni_pending_entitlements() from public;
