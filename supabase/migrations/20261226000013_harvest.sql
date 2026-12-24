-- Recolector web: tareas de recogida, sus páginas y el ritmo de cada sitio.
-- Se puede aplicar más de una vez sin efecto.
create table if not exists public.harvest_tasks (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  name text not null check (char_length(name) between 3 and 200),
  seeds text[] not null check (cardinality(seeds) between 1 and 50),
  scope text not null default 'prefix' check (scope in ('page','prefix','host')),
  keywords text[] not null default '{}',             -- si las hay, solo se guardan páginas que traten de ellas
  max_pages int not null default 100 check (max_pages between 1 and 2000),
  max_depth int not null default 2 check (max_depth between 0 and 6),
  delay_s numeric(5,1) not null default 2 check (delay_s between 1 and 120),
  doc_kind text not null default 'secondary_text' check (doc_kind in ('primary_text','secondary_text')),
  authors text[] not null default '{}',
  license_code text check (license_code in ('PUBLIC-DOMAIN','USER-PRIVATE')),   -- vacío: solo páginas que declaran una licencia abierta
  rights_statement text not null default '',
  status text not null default 'draft' check (status in ('draft','running','paused','done')),
  note text not null default '',
  preview jsonb,
  created_at timestamptz not null default now(),
  started_at timestamptz,
  finished_at timestamptz
);
create table if not exists public.harvest_pages (
  id bigserial primary key,
  task_id uuid not null references public.harvest_tasks(id) on delete cascade,
  url text not null,
  host text not null,
  depth int not null default 0,
  status text not null default 'queued' check (status in ('queued','fetching','saved','skipped','failed')),
  attempts int not null default 0,
  next_at timestamptz not null default now(),
  claimed_at timestamptz,
  note text not null default '',
  title text not null default '',
  license_code text,
  chars int not null default 0,
  document_id uuid references public.documents(id) on delete set null,
  done_at timestamptz,
  unique (task_id, url)
);
create table if not exists public.harvest_hosts (
  host text primary key,
  next_at timestamptz not null default now(),        -- nadie pide nada a este sitio antes de esa hora
  robots text,
  robots_status int,
  robots_at timestamptz
);
create index if not exists harvest_tasks_owner_idx on public.harvest_tasks (owner_id, created_at desc);
create index if not exists harvest_pages_queue_idx on public.harvest_pages (status, next_at, depth, id) where status in ('queued','fetching');
create index if not exists harvest_pages_task_idx on public.harvest_pages (task_id, id);

alter table public.harvest_tasks enable row level security;
alter table public.harvest_pages enable row level security;
alter table public.harvest_hosts enable row level security;
revoke all on public.harvest_tasks, public.harvest_pages, public.harvest_hosts from anon, authenticated;
grant select on public.harvest_tasks, public.harvest_pages to authenticated;
grant all on public.harvest_tasks, public.harvest_pages, public.harvest_hosts to service_role;
grant usage, select on sequence public.harvest_pages_id_seq to service_role;
drop policy if exists harvest_tasks_select on public.harvest_tasks;
create policy harvest_tasks_select on public.harvest_tasks for select to authenticated using (owner_id = auth.uid());
drop policy if exists harvest_pages_select on public.harvest_pages;
create policy harvest_pages_select on public.harvest_pages for select to authenticated
  using (exists (select 1 from public.harvest_tasks t where t.id = task_id and t.owner_id = auth.uid()));
comment on table public.harvest_tasks is 'Recolector web: qué sitios recorrer, con qué límites y con qué derecho.';
