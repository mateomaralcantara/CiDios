-- El registro de agentes crece: nuevas disciplinas y el Consejo que contrasta sus hallazgos.
-- Se puede aplicar más de una vez sin efecto.
alter table public.agent_definitions drop constraint if exists agent_definitions_number_check;
alter table public.agent_definitions add constraint agent_definitions_number_check check (number between 1 and 200);
comment on table public.agent_definitions is 'Registro de agentes: contrato, herramientas autorizadas, versión y estado. El nombre, la misión y las skills viven en el código.';
