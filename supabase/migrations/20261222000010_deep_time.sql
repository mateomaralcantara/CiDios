-- Las líneas de tiempo extensas llegan hasta el origen del universo (−13 800 000 000), que no cabe en int4.
alter table public.claims
  alter column date_start type bigint,
  alter column date_end type bigint;
