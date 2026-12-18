alter table public.studio_progress
    add column verified_objective_hits integer not null default 0 check (verified_objective_hits >= 0);
