-- ChatDe: la persona modera (con su nombre), la mesa admite hasta 12 y cada intervención dice a quién responde.
-- Se puede aplicar más de una vez sin efecto.
alter table public.debates drop constraint if exists debates_seats_check;
alter table public.debates add constraint debates_seats_check check (cardinality(seats) between 2 and 12);
alter table public.debates add column if not exists moderator text not null default 'Moderador' check (char_length(moderator) between 1 and 40);
alter table public.debate_messages add column if not exists reply_to text[] not null default '{}';   -- 'user' o códigos de agentes
