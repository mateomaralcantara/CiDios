# Arquitectura

Monolito modular con fronteras funcionales claras; sin microservicios innecesarios.

```
ciencia-de-dios/  (este repositorio)
├── apps/api        FastAPI + Pydantic · HARNESS SUPRA · Evidence Engine · Experience Compiler · worker
│   └── cdd/
│       ├── api/v1.py            API REST versionada (/v1, /v1/admin) + SSE
│       ├── auth.py              Supabase Auth (HS256 o JWKS) + tokens de desarrollo
│       ├── db.py                transacciones con RLS (rol authenticated/anon + request.jwt.claims)
│       ├── library/             pipeline documental, embeddings, búsqueda
│       ├── evidence/            afirmaciones ↔ evidencias ↔ perspectivas, verificación de citas
│       ├── harness/             estados, motor (LangGraph), presupuesto, contexto, registro y agentes
│       ├── experience/          contratos KnowledgePacket/ExperienceSpec, exportación
│       ├── connectors/          OpenAlex, Crossref (descubrimiento bibliográfico)
│       └── security/            detección de inyección de instrucciones
├── apps/web        Next.js 16 · React 19 · TypeScript estricto · Tailwind 4 · PWA
├── supabase/       migraciones SQL (esquema, RLS, búsqueda, hooks de auth) + shim local para pruebas
├── corpus/         corpus semilla verificado (notas editoriales + referencias + afirmaciones)
├── packages/contracts  JSON Schema versionados de los contratos
└── docs/
```

## Flujo de una investigación

```
POST /v1/investigations
  └─ Identity & Policy Engine (authorize) ── CREATED → AUTHORIZED
       └─ cola Postgres (queued) ── Worker (hilo en la API o `python -m cdd.worker`)
            ├─ DAG de arranque (LangGraph): intent → route → plan → budget  → PLANNED
            │     ├─ ¿supera presupuesto? → BUDGET_EXHAUSTED
            │     └─ ¿supera umbral de aprobación? → AWAITING_APPROVAL
            └─ DAG de investigación (LangGraph, ramas paralelas reales)
                 acquire_* (×N en paralelo)                                  → ACQUIRING
                 analyze                                                     → ANALYZING
                 cross_examine (evidencia contraria, perspectivas)           → CROSS_EXAMINING
                 verify (cita literal contra la fuente)                      → VERIFYING
                 consejo: criba, logos, temis → nous (solo en Profunda; temis siempre) → VERIFYING
                 package (KnowledgePacket + sha256)                          → PACKAGING
                 render (ExperienceSpec)                                     → RENDERING
                 qa (contratos e integridad)                                 → QA → READY
  Propietario: approve / pause / resume / cancel / budget / publish          → PUBLISHED
```

Cada tarea: id, estado, presupuesto, herramientas autorizadas, versión del agente, entrada, salida, coste,
intentos, criterio de terminación, checkpoint (sha256 de la salida) y eventos en `harness_events`.

## Agentes, skills y Consejo

- `cdd/harness/registry.py`: quién es cada agente (nombre, misión, contrato, herramientas, skills).
- `cdd/harness/skills/*.md`: criterio de cada disciplina, editable sin tocar código. No contienen hechos.
- `cdd/harness/council.py`: qué especialistas se convocan según la pregunta (`CDD_COUNCIL_SIZE`, 5 por defecto).
- `cdd/harness/agents/deliberation.py`: la deliberación. Trabaja solo con afirmaciones ya verificadas; el sistema descarta lo que
  no señale afirmaciones reales, las cifras ajenas y los acuerdos de un especialista consigo mismo. Un fallo aquí no detiene la investigación.

Lista completa en [AGENTS.md](AGENTS.md). Al publicar una versión con agentes nuevos: `python -m cdd.migrate` y después `python -m cdd.seed`.

## Separación obligatoria KnowledgePacket → ExperienceSpec → Renderer

- **KnowledgePacket** (`cdd/experience/contracts.py`): afirmaciones verificadas con evidencias, perspectivas, fechas,
  incertidumbres y limitaciones; hash `sha256` canónico.
- **ExperienceSpec**: etapas, eventos, misiones, preguntas, mapa, narración e ilustraciones. Solo **referencia**
  afirmaciones por id; la narración debe ser la afirmación literal.
- **Renderer** (`apps/web/app/experiencias/[id]`): lee los textos desde el paquete por id; nunca los reescribe.
- El agente #37 rechaza cualquier spec que altere afirmaciones o fechas, referencie afirmaciones ajenas o rompa el hash
  (`tests/test_contracts.py`).

## Correspondencia con los motores del mandato

| Motor | Implementación actual |
|---|---|
| A. Identity & Policy | `auth.py`, `engine.authorize`, RLS |
| B. Intent Intelligence | agente #1 (determinista) |
| C. Autonomous Planning | agente #2, DAG con criterios de terminación |
| D. Agent Capability Registry | `harness/registry.py` + tabla `agent_definitions` |
| E. Multi-Agent Orchestrator | `engine.build_graph` (LangGraph) + cola Postgres |
| F. Evidence Acquisition | agente #7 + `library/search.py` + conectores |
| G. Adversarial Research | agente #26 (modo `cross_examine`) |
| H. Epistemic Verification | agente #27 + trigger SQL de citas |
| I. Knowledge Compiler | agente #27 (modo `package`) |
| J. Experience Compiler | agentes #31 y #29 |
| K. Recovery & Checkpoint | `harness_checkpoints`, reintentos, pausa/reanudación |
| L. Continuous Evaluation | agente #37 (QA por ejecución); evaluación continua agregada: pendiente |

## Entornos

`CDD_ENV` = `development` | `test` | `staging` | `production`. Los tokens de desarrollo solo se aceptan en
`development`/`test` con `CDD_DEV_AUTH=true`.

## Respuesta directa y modelo local

Ver [`OLLAMA.md`](OLLAMA.md): qué modelo atiende cada modo y cómo se comprueba el dato exacto que encabeza cada resultado.

## Investigación profunda

`preferences.search_mode = "deep"` (en la web: **Investigar → Profunda**). El modo rápido sigue siendo el predeterminado.

```
acquire_published (modo deep, `harness/agents/deep.py`)
  ├─ divide la pregunta en 10 subpreguntas con sus consultas (Gemini; sin él, ángulos fijos)
  ├─ busca en paralelo en OpenAlex (100 por consulta), Crossref, Europe PMC y arXiv, con un tiempo límite por repositorio
  ├─ elige hasta 300 obras por afinidad, citas, revisión por pares y fechas legibles, por turnos entre subpreguntas
  └─ incorpora sus resúmenes (y hasta 25 textos completos de Europe PMC cuando la licencia lo permite)
extract_01 … extract_10   lecturas en paralelo, cada una con su checkpoint y su reserva de gasto
analyze                   unifica los hechos repetidos entre lecturas
render                    cronología por épocas, del origen del universo a hoy (`experience/eras.py`)
```

- **Fechas comprobadas** (`evidence/dates.py`): un año solo se acepta si se lee en el fragmento citado. Si no, el hecho queda sin fecha.
- **Gasto**: antes de cada lectura se aparta su coste máximo. Si no cabe en el presupuesto, la lectura se omite y la
  investigación termina con lo ya leído.
- **Ajustes**: `CDD_DEEP_*` en `config.py`. Límite por usuario: `CDD_DEEP_INVESTIGATIONS_PER_DAY` (3).
- **Límites**: de la mayoría de las obras de humanidades solo se lee el resumen; el texto completo llega hoy solo de Europe PMC.
- Requiere la migración `20261222000010_deep_time.sql` (años de más de 2000 millones). Aplícala **antes** de desplegar el código.
