alter table public.profiles add column interests jsonb not null default '{}';
alter table public.usage_daily add column studio_credits int not null default 0 check (studio_credits >= 0);

create table public.studio_progress (
  user_id text not null references public.profiles(user_id) on delete cascade,
  language text not null references public.languages(code),
  lesson_id text not null,
  spoken_turns int not null default 0,
  last_active_day date not null,
  completed_day date,
  vocabulary_notes int not null default 0,
  grammar_notes int not null default 0,
  comprehension_notes int not null default 0,
  primary key (user_id, language, lesson_id)
);
