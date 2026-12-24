-- ChatDe: debates entre agentes. Cada debate es privado de quien lo abre; solo el servidor escribe en él.
-- Se puede aplicar más de una vez sin efecto.
create table if not exists public.debates (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  topic text not null check (char_length(topic) between 5 and 1000),
  seats text[] not null check (cardinality(seats) between 2 and 6),   -- códigos de los agentes que debaten
  stances jsonb not null default '{}',                                -- postura que declaró cada uno al empezar
  engine text check (engine in ('ollama','gemini')),
  run_id uuid references public.harness_runs(id) on delete set null,   -- investigación de la que parte, si la hay
  claim_ids uuid[] not null default '{}',                             -- hechos comprobados que pueden usar
  status text not null default 'open' check (status in ('open','closed')),
  spent_usd numeric(12,6) not null default 0,
  busy_until timestamptz,                                             -- alguien está hablando: evita dos turnos a la vez
  created_at timestamptz not null default now()
);
create table if not exists public.debate_messages (
  id bigserial primary key,
  debate_id uuid not null references public.debates(id) on delete cascade,
  author text not null,                                               -- 'user' o el código del agente
  kind text not null check (kind in ('user','turn','closing')),
  body text not null,
  claim_ids uuid[] not null default '{}',
  model text,
  created_at timestamptz not null default now()
);
create index if not exists debates_owner_idx on public.debates (owner_id, created_at desc);
create index if not exists debate_messages_debate_idx on public.debate_messages (debate_id, id);

alter table public.debates enable row level security;
alter table public.debate_messages enable row level security;
revoke all on public.debates, public.debate_messages from anon, authenticated;
grant select on public.debates, public.debate_messages to authenticated;
grant all on public.debates, public.debate_messages to service_role;
grant usage, select on sequence public.debate_messages_id_seq to service_role;
drop policy if exists debates_select on public.debates;
create policy debates_select on public.debates for select to authenticated using (owner_id = auth.uid());
drop policy if exists debate_messages_select on public.debate_messages;
create policy debate_messages_select on public.debate_messages for select to authenticated
  using (exists (select 1 from public.debates d where d.id = debate_id and d.owner_id = auth.uid()));
comment on table public.debates is 'ChatDe: debates entre agentes, privados de quien los abre.';
