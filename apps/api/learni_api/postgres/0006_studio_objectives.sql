alter table public.studio_progress
  add column objective_hits int not null default 0 check (objective_hits >= 0);
