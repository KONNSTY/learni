create table public.studio_activity (
  user_id text not null references public.profiles(user_id) on delete cascade,
  language text not null references public.languages(code),
  day date not null,
  primary key (user_id, language, day)
);

insert into public.studio_activity (user_id, language, day)
select user_id, language, last_active_day from public.studio_progress
on conflict do nothing;
