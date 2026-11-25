-- Server-side speaking assessment, and personalized ads stay off for minor age brackets.

alter table public.issued_exercises
  add column if not exists pronunciation_score double precision;

create or replace function public.enforce_minor_ad_consent()
returns trigger
language plpgsql
as $$
begin
  if new.age_bracket in ('under_16', '16_17') then
    new.consents := jsonb_set(coalesce(new.consents, '{}'::jsonb), '{personalized_ads}', 'false'::jsonb, true);
  end if;
  return new;
end;
$$;

drop trigger if exists profiles_minor_ads on public.profiles;
create trigger profiles_minor_ads
  before insert or update on public.profiles
  for each row execute function public.enforce_minor_ad_consent();
