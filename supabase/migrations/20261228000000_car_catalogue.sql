-- The car catalogue: one clean 3D model per car, shared by everyone who owns one.
-- See docs/catalogue-builds.md. Safe to run more than once.

create table if not exists public.car_models (
  id          text primary key,
  make        text not null,
  model       text not null,
  trim        text not null default '',
  year_from   int  not null,
  year_to     int  not null,
  glb_sha256  text not null,
  manifest    jsonb not null,            -- sizes, wheel positions, add-on lines
  licence     text not null,             -- never publish a model without one
  credit      text not null default '',
  created_at  timestamptz not null default now(),
  check (year_from <= year_to)
);

-- Only the 3D service (service key) reads or writes this table. With row level
-- security on and no policies, the app's public key can do neither.
alter table public.car_models enable row level security;

-- The model files. Private: licences usually forbid offering the bare file.
insert into storage.buckets (id, name, public)
values ('car-models', 'car-models', false)
on conflict (id) do update set public = false;

-- Each person's car remembers its base model and what was changed.
alter table if exists public.cars
  add column if not exists base_model_id text references public.car_models (id),
  add column if not exists build_spec jsonb;
