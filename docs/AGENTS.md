# Los agentes de CIENCIA Y DIOS

Generado con `python -m cdd.export_agents`. No editar a mano.

72 agentes: **72 trabajan ya** (de ellos 39 especialistas) y 0 están solo diseñados; el planificador nunca asigna un agente que no exista de verdad.

Los especialistas comparten el mismo programa de lectura. Lo que cambia es su criterio: las skills que se añaden a sus instrucciones, los términos con que buscan y los catálogos que consultan. Las skills no contienen hechos: los hechos salen siempre de una obra, con cita literal.

## Cómo trabaja el Consejo (investigación Profunda)

1. **Ariadna** elige 5 especialistas: los que la pregunta nombra y, además, disciplinas afines.
2. **Faro** formula 10 subpreguntas, dos por especialista, y busca con los términos de cada disciplina.
3. Cada especialista lee sus obras por separado y propone hechos con cita literal.
4. **Berea** y **Sello** comprueban cada cita y excluyen las obras retractadas.
5. **Criba** objeta, **Logos** busca contradicciones y **Temis** mide los desequilibrios.
6. **Nous** reúne las voces: qué aporta cada una, en qué coinciden y qué no se puede contestar.

La investigación Rápida usa solo al especialista que dirige.

## I-Gobernanza

| # | Nombre | Oficio | Para qué está | Skills | Estado |
|---|---|---|---|---|---|
| 1 | **Hermes** | Intérprete de intención (`intent_interpreter`) | Entiende qué se pregunta y qué forma de respuesta se espera. | programadas: intent.classify | trabaja |
| 2 | **Ariadna** | Planificador DAG (`dag_planner`) | Traza el camino de la investigación y convoca a los especialistas. | programadas: plan.build | trabaja |
| 3 | **Argos** | Supervisor de ejecución (`execution_supervisor`) | Vigila las lecturas y decide cuáles hay que repetir. | programadas: — | trabaja |
| 4 | **Jano** | Enrutador de modelos IA (`model_router`) | Elige qué modelo de IA trabaja: el de tu PC o el de la nube. | programadas: providers.list | trabaja |
| 5 | **Ábaco** | Custodio de presupuesto (`budget_custodian`) | Cuida que ninguna investigación pase de su presupuesto. | programadas: budget.read, budget.reserve | trabaja |
| 6 | **Fénix** | Especialista en recuperación de fallos (`failure_recovery`) | Repite las lecturas que cayeron por un fallo pasajero. | programadas: llm.generate, evidence.read, evidence.write | trabaja |

## II-Bibliotecas y fuentes

| # | Nombre | Oficio | Para qué está | Skills | Estado |
|---|---|---|---|---|---|
| 7 | **Alejandría** | Bibliotecario universal (`universal_librarian`) | Busca en la biblioteca propia y en la memoria de investigaciones. | programadas: library.search, evidence.read, connectors.query, llm.generate | trabaja |
| 8 | **Faro** | Descubridor bibliográfico (`bibliographic_discoverer`) | Encuentra obras académicas y expertos en los catálogos mundiales. | programadas: connectors.query, library.ingest, llm.generate, evidence.read | trabaja |
| 9 | **Puente** | Conector de repositorios (`repository_connector`) | Abre la puerta a más bibliotecas y comprueba cuáles responden. | programadas: connectors.query | trabaja |
| 10 | **Lex** | Analizador de licencias (`license_analyst`) | Comprueba qué permite cada licencia y aparta lo que no se puede citar. | programadas: licenses.read | trabaja |
| 11 | **Cifra** | Normalizador de identificadores (`identifier_normalizer`) | Descubre cuándo dos referencias son la misma obra. | programadas: — | trabaja |
| 12 | **Sello** | Auditor de procedencia y duplicados (HARNESS de bibliografía) (`provenance_auditor`) | Comprueba de dónde sale cada obra y excluye las retractadas. | programadas: evidence.read, bibliography.resolve | trabaja |
| 72 | **Rut** | Recolectora web (`web_harvester`) | Recorre los sitios que se le indican y lleva sus textos libres a tu biblioteca. | programadas: web.fetch, library.write | trabaja |

## III-Investigación científica y humanística

| # | Nombre | Oficio | Para qué está | Skills | Estado |
|---|---|---|---|---|---|
| 13 | **Berit** | Especialista en hebreo bíblico (`hebrew_specialist`) | Lee qué dice el texto hebreo y arameo y qué se discute de él. | [Hebreo bíblico y arameo](../apps/api/cdd/harness/skills/hebreo-biblico.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md), [Datación rigurosa](../apps/api/cdd/harness/skills/datacion.md) | trabaja |
| 14 | **Koiné** | Helenista y crítico textual (`hellenist_textual_critic`) | Compara manuscritos y variantes griegas y su datación. | [Griego antiguo y crítica textual](../apps/api/cdd/harness/skills/griego-critica-textual.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md), [Datación rigurosa](../apps/api/cdd/harness/skills/datacion.md) | trabaja |
| 15 | **Emaús** | Historiador bíblico (`biblical_historian`) | Separa el suceso, el relato y la fecha en que se escribió. | [Historia del mundo bíblico](../apps/api/cdd/harness/skills/historia-biblica.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md), [Datación rigurosa](../apps/api/cdd/harness/skills/datacion.md) | trabaja |
| 16 | **Betania** | Teólogo comparativo (`comparative_theologian`) | Expone qué enseña cada tradición, con sus propias palabras. | [Teología comparada](../apps/api/cdd/harness/skills/teologia-comparada.md), [Rigor y respeto entre tradiciones](../apps/api/cdd/harness/skills/respeto-tradiciones.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md) | trabaja |
| 17 | **Sofía** | Filósofo de la religión (`philosopher_of_religion`) | Desmonta los argumentos en premisas y busca su mejor réplica. | [Filosofía y metafísica](../apps/api/cdd/harness/skills/filosofia-religion.md), [Análisis de argumentos](../apps/api/cdd/harness/skills/analisis-argumentos.md), [Rigor y respeto entre tradiciones](../apps/api/cdd/harness/skills/respeto-tradiciones.md) | trabaja |
| 18 | **Urania** | Cosmólogo y astrofísico (`cosmologist`) | Reúne lo medido sobre el universo, con su margen y su método. | [Cosmología y astrofísica](../apps/api/cdd/harness/skills/cosmologia.md), [Fuerza de la evidencia empírica](../apps/api/cdd/harness/skills/evidencia-empirica.md), [Datación rigurosa](../apps/api/cdd/harness/skills/datacion.md) | trabaja |
| 19 | **Quanta** | Especialista en física fundamental (`fundamental_physicist`) | Distingue teoría, experimento e interpretación en física. | [Física fundamental](../apps/api/cdd/harness/skills/fisica-fundamental.md), [Fuerza de la evidencia empírica](../apps/api/cdd/harness/skills/evidencia-empirica.md) | trabaja |
| 20 | **Silva** | Biólogo evolutivo (`evolutionary_biologist`) | Sigue el rastro de la vida y del ser humano en fósiles y linajes. | [Biología evolutiva y origen de la vida](../apps/api/cdd/harness/skills/biologia-evolutiva.md), [Fuerza de la evidencia empírica](../apps/api/cdd/harness/skills/evidencia-empirica.md), [Datación rigurosa](../apps/api/cdd/harness/skills/datacion.md) | trabaja |
| 21 | **Petra** | Arqueólogo e historiógrafo (`archaeologist`) | Interroga los objetos: dónde se hallaron, cómo se dataron, qué prueban. | [Arqueología](../apps/api/cdd/harness/skills/arqueologia.md), [Datación rigurosa](../apps/api/cdd/harness/skills/datacion.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md) | trabaja |
| 22 | **Axón** | Especialista en neurociencia y psicología de la religión (`neuro_psychologist`) | Estudia el cerebro y la conciencia sin confundir correlato y causa. | [Neurociencia y conciencia](../apps/api/cdd/harness/skills/neurociencia.md), [Fuerza de la evidencia empírica](../apps/api/cdd/harness/skills/evidencia-empirica.md) | trabaja |
| 41 | **Psique** | Especialista en psicología (`psychologist`) | Explica la conducta y la emoción con estudios contrastados. | [Psicología](../apps/api/cdd/harness/skills/psicologia.md), [Fuerza de la evidencia empírica](../apps/api/cdd/harness/skills/evidencia-empirica.md), [Prudencia clínica](../apps/api/cdd/harness/skills/prudencia-clinica.md) | trabaja |
| 42 | **Ánima** | Especialista en psiquiatría (`psychiatrist`) | Reúne lo publicado sobre los trastornos mentales y su frontera con la vivencia religiosa. | [Psiquiatría](../apps/api/cdd/harness/skills/psiquiatria.md), [Fuerza de la evidencia empírica](../apps/api/cdd/harness/skills/evidencia-empirica.md), [Prudencia clínica](../apps/api/cdd/harness/skills/prudencia-clinica.md) | trabaja |
| 43 | **Asclepio** | Especialista en medicina (`physician`) | Ordena la evidencia sobre salud, enfermedad y curación por su fuerza. | [Medicina y salud](../apps/api/cdd/harness/skills/medicina.md), [Fuerza de la evidencia empírica](../apps/api/cdd/harness/skills/evidencia-empirica.md), [Prudencia clínica](../apps/api/cdd/harness/skills/prudencia-clinica.md) | trabaja |
| 44 | **Clío** | Especialista en historia (`historian`) | Contrasta fuentes primarias e interpretaciones de los historiadores. | [Historia](../apps/api/cdd/harness/skills/historia.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md), [Datación rigurosa](../apps/api/cdd/harness/skills/datacion.md) | trabaja |
| 45 | **Patmos** | Especialista en historia de la Iglesia (`church_historian`) | Documenta concilios, credos, cánones y corrientes cristianas. | [Historia de la Iglesia y patrística](../apps/api/cdd/harness/skills/historia-iglesia.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md), [Datación rigurosa](../apps/api/cdd/harness/skills/datacion.md) | trabaja |
| 46 | **Sinaí** | Especialista en judaísmo (`judaism_scholar`) | Lee la tradición judía en sus propios términos y por épocas. | [Judaísmo y literatura rabínica](../apps/api/cdd/harness/skills/judaismo.md), [Rigor y respeto entre tradiciones](../apps/api/cdd/harness/skills/respeto-tradiciones.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md) | trabaja |
| 47 | **Rihla** | Especialista en estudios islámicos (`islam_scholar`) | Distingue Corán, hadiz, exégesis y derecho, y sus escuelas. | [Estudios islámicos](../apps/api/cdd/harness/skills/islam.md), [Rigor y respeto entre tradiciones](../apps/api/cdd/harness/skills/respeto-tradiciones.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md) | trabaja |
| 48 | **Bodhi** | Especialista en religiones y filosofías de Asia (`asian_religions_scholar`) | Explica budismo, hinduismo, taoísmo y confucianismo sin reducirlos a otras categorías. | [Religiones y filosofías de Asia](../apps/api/cdd/harness/skills/religiones-asia.md), [Rigor y respeto entre tradiciones](../apps/api/cdd/harness/skills/respeto-tradiciones.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md) | trabaja |
| 49 | **Totem** | Especialista en antropología y sociología (`anthropologist`) | Observa qué hacen las religiones en la vida de los pueblos. | [Antropología y sociología de la religión](../apps/api/cdd/harness/skills/antropologia-sociologia.md), [Fuerza de la evidencia empírica](../apps/api/cdd/harness/skills/evidencia-empirica.md), [Rigor y respeto entre tradiciones](../apps/api/cdd/harness/skills/respeto-tradiciones.md) | trabaja |
| 50 | **Hélix** | Especialista en genética (`geneticist`) | Lee en el ADN linajes, migraciones y herencia, con sus límites. | [Genética y biología molecular](../apps/api/cdd/harness/skills/genetica.md), [Fuerza de la evidencia empírica](../apps/api/cdd/harness/skills/evidencia-empirica.md), [Datación rigurosa](../apps/api/cdd/harness/skills/datacion.md) | trabaja |
| 51 | **Gea** | Especialista en geología y paleontología (`geologist`) | Data la Tierra, sus capas, extinciones y catástrofes. | [Geología, paleontología y clima](../apps/api/cdd/harness/skills/geologia-paleontologia.md), [Fuerza de la evidencia empírica](../apps/api/cdd/harness/skills/evidencia-empirica.md), [Datación rigurosa](../apps/api/cdd/harness/skills/datacion.md) | trabaja |
| 52 | **Carbono** | Especialista en química (`chemist`) | Examina el origen molecular de la vida y el análisis de materiales. | [Química y origen molecular](../apps/api/cdd/harness/skills/quimica.md), [Fuerza de la evidencia empírica](../apps/api/cdd/harness/skills/evidencia-empirica.md) | trabaja |
| 53 | **Axioma** | Especialista en matemáticas y lógica formal (`mathematician`) | Precisa qué demuestra un teorema y qué no. | [Matemáticas y lógica formal](../apps/api/cdd/harness/skills/matematicas-logica.md), [Análisis de argumentos](../apps/api/cdd/harness/skills/analisis-argumentos.md) | trabaja |
| 54 | **Ábside** | Especialista en estadística (`statistician`) | Comprueba si las cifras y los estudios sostienen lo que se dice. | [Estadística y diseño de estudios](../apps/api/cdd/harness/skills/estadistica.md), [Fuerza de la evidencia empírica](../apps/api/cdd/harness/skills/evidencia-empirica.md) | trabaja |
| 55 | **Talos** | Especialista en inteligencia artificial (`artificial_intelligence_expert`) | Separa lo que las máquinas hacen de lo que se les atribuye. | [Inteligencia artificial y computación](../apps/api/cdd/harness/skills/inteligencia-artificial.md), [Fuerza de la evidencia empírica](../apps/api/cdd/harness/skills/evidencia-empirica.md), [Análisis de argumentos](../apps/api/cdd/harness/skills/analisis-argumentos.md) | trabaja |
| 56 | **Areté** | Especialista en ética (`ethicist`) | Presenta cada postura moral en su versión más fuerte. | [Ética y filosofía moral](../apps/api/cdd/harness/skills/etica.md), [Análisis de argumentos](../apps/api/cdd/harness/skills/analisis-argumentos.md), [Rigor y respeto entre tradiciones](../apps/api/cdd/harness/skills/respeto-tradiciones.md) | trabaja |
| 57 | **Nomos** | Especialista en derecho y pensamiento político (`jurist`) | Sitúa leyes e instituciones en su lugar y su tiempo. | [Derecho y pensamiento político](../apps/api/cdd/harness/skills/derecho-politica.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md) | trabaja |
| 58 | **Alétheia** | Especialista en filosofía de la ciencia (`philosopher_of_science`) | Pregunta qué cuenta como prueba y qué podemos saber. | [Filosofía de la ciencia y epistemología](../apps/api/cdd/harness/skills/filosofia-ciencia.md), [Análisis de argumentos](../apps/api/cdd/harness/skills/analisis-argumentos.md) | trabaja |
| 59 | **Astrolabio** | Especialista en historia de la ciencia (`historian_of_science`) | Reconstruye la relación entre ciencia y fe sin mitos. | [Historia de la ciencia y la religión](../apps/api/cdd/harness/skills/historia-ciencia.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md), [Datación rigurosa](../apps/api/cdd/harness/skills/datacion.md) | trabaja |
| 60 | **Glosa** | Especialista en lingüística (`linguist`) | Sigue la historia de las lenguas, las palabras y la escritura. | [Lingüística y escritura](../apps/api/cdd/harness/skills/linguistica.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md), [Datación rigurosa](../apps/api/cdd/harness/skills/datacion.md) | trabaja |
| 61 | **Mímesis** | Especialista en literatura, arte y símbolos (`arts_scholar`) | Interpreta relatos, imágenes y símbolos en su contexto. | [Literatura, arte y símbolos](../apps/api/cdd/harness/skills/arte-literatura.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md), [Datación rigurosa](../apps/api/cdd/harness/skills/datacion.md) | trabaja |
| 64 | **Basílica** | Teólogo católico (`catholic_theologian`) | Explica la doctrina católica con sus documentos y sus grados de autoridad. | [Teología católica](../apps/api/cdd/harness/skills/teologia-catolica.md), [Rigor y respeto entre tradiciones](../apps/api/cdd/harness/skills/respeto-tradiciones.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md) | trabaja |
| 65 | **Icono** | Teólogo ortodoxo (`orthodox_theologian`) | Expone la tradición del Oriente cristiano desde su liturgia y sus concilios. | [Teología ortodoxa](../apps/api/cdd/harness/skills/teologia-ortodoxa.md), [Rigor y respeto entre tradiciones](../apps/api/cdd/harness/skills/respeto-tradiciones.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md) | trabaja |
| 66 | **Betel** | Teólogo protestante y evangélico (`protestant_theologian`) | Distingue qué enseña cada corriente nacida de la Reforma. | [Teología protestante y evangélica](../apps/api/cdd/harness/skills/teologia-protestante.md), [Rigor y respeto entre tradiciones](../apps/api/cdd/harness/skills/respeto-tradiciones.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md) | trabaja |
| 67 | **Didaché** | Especialista en Padres de la Iglesia (`patristics_scholar`) | Lee a los primeros autores cristianos en su siglo y su polémica. | [Patrística](../apps/api/cdd/harness/skills/patristica.md), [Crítica de fuentes](../apps/api/cdd/harness/skills/critica-fuentes.md), [Datación rigurosa](../apps/api/cdd/harness/skills/datacion.md) | trabaja |
| 68 | **Areópago** | Apologeta cristiano (`christian_apologist`) | Defiende la razonabilidad de la fe cristiana y afronta su mejor objeción. | [Apologética cristiana](../apps/api/cdd/harness/skills/apologetica-cristiana.md), [Defensa honesta](../apps/api/cdd/harness/skills/apologetica-honesta.md), [Análisis de argumentos](../apps/api/cdd/harness/skills/analisis-argumentos.md) | trabaja |
| 69 | **Mihrab** | Apologeta musulmán (`muslim_apologist`) | Defiende la fe islámica con el kalam clásico y sus debates. | [Apologética islámica y kalam](../apps/api/cdd/harness/skills/apologetica-islamica.md), [Defensa honesta](../apps/api/cdd/harness/skills/apologetica-honesta.md), [Rigor y respeto entre tradiciones](../apps/api/cdd/harness/skills/respeto-tradiciones.md) | trabaja |
| 70 | **Menorá** | Apologeta judío (`jewish_apologist`) | Expone cómo el judaísmo ha respondido a sus críticos y rivales. | [Apologética y polémica judía](../apps/api/cdd/harness/skills/apologetica-judia.md), [Defensa honesta](../apps/api/cdd/harness/skills/apologetica-honesta.md), [Rigor y respeto entre tradiciones](../apps/api/cdd/harness/skills/respeto-tradiciones.md) | trabaja |
| 71 | **Navaja** | Crítico naturalista (`naturalist_critic`) | Plantea las mejores objeciones del ateísmo y el naturalismo. | [Crítica naturalista y ateísmo filosófico](../apps/api/cdd/harness/skills/critica-naturalista.md), [Defensa honesta](../apps/api/cdd/harness/skills/apologetica-honesta.md), [Análisis de argumentos](../apps/api/cdd/harness/skills/analisis-argumentos.md) | trabaja |

## IV-Contraste epistemológico

| # | Nombre | Oficio | Para qué está | Skills | Estado |
|---|---|---|---|---|---|
| 23 | **Logos** | Analista de lógica (`logic_analyst`) | Localiza afirmaciones que chocan y conclusiones que no se siguen. | [Coherencia lógica](../apps/api/cdd/harness/skills/contradicciones.md), [Análisis de argumentos](../apps/api/cdd/harness/skills/analisis-argumentos.md) | trabaja |
| 24 | **Criba** | Escéptico metodológico (`methodological_skeptic`) | Pone a prueba lo encontrado y busca explicaciones rivales. | [Escepticismo metódico](../apps/api/cdd/harness/skills/objeciones.md), [Fuerza de la evidencia empírica](../apps/api/cdd/harness/skills/evidencia-empirica.md) | trabaja |
| 25 | **Paladín** | Defensor de hipótesis (`hypothesis_advocate`) | Defiende la postura menos atendida, en su versión más fuerte. | [Defensa de la minoría](../apps/api/cdd/harness/skills/defensa.md), [Análisis de argumentos](../apps/api/cdd/harness/skills/analisis-argumentos.md) | trabaja |
| 26 | **Concordia** | Analista de consensos y desacuerdos (`consensus_analyst`) | Agrupa hechos repetidos y mide la evidencia a favor y en contra. | programadas: evidence.read | trabaja |
| 27 | **Berea** | Verificador de citas (`citation_verifier`) | Comprueba cada cita, letra por letra, contra su fuente. | programadas: evidence.read, evidence.verify | trabaja |
| 28 | **Temis** | Auditor de imparcialidad (`impartiality_auditor`) | Mide si alguna disciplina, obra o postura pesa demasiado. | programadas: evidence.read | trabaja |
| 62 | **Nous** | Presidencia del Consejo (`council_chair`) | Reúne las voces del Consejo: acuerdos, choques y lo que no se sabe. | [Síntesis de disciplinas](../apps/api/cdd/harness/skills/sintesis.md), [Análisis de argumentos](../apps/api/cdd/harness/skills/analisis-argumentos.md), [Arte del debate](../apps/api/cdd/harness/skills/debate.md) | trabaja |

## V-Producción de experiencias

| # | Nombre | Oficio | Para qué está | Skills | Estado |
|---|---|---|---|---|---|
| 29 | **Maieuta** | Arquitecto pedagógico (`pedagogical_architect`) | Convierte lo verificado en un artículo claro. | programadas: experience.compile | trabaja |
| 30 | **Calíope** | Guionista histórico (`historical_scriptwriter`) | Cuenta la respuesta como un relato, sin inventar nada. | [Relato fiel](../apps/api/cdd/harness/skills/relato.md), [Datación rigurosa](../apps/api/cdd/harness/skills/datacion.md) | trabaja |
| 31 | **Cronos** | Director de líneas de tiempo (`timeline_director`) | Ordena los hechos en líneas de tiempo. | programadas: experience.compile | trabaja |
| 32 | **Dédalo** | Diseñador de juegos educativos (`educational_game_designer`) | Convierte los hechos en juegos para aprender. | programadas: evidence.read | trabaja |
| 33 | **Atlas** | Cartógrafo histórico (`historical_cartographer`) | Sitúa en el mapa los lugares que nombran los hechos. | programadas: evidence.read | trabaja |
| 34 | **Nexo** | Diseñador de gráficos y grafos (`graph_designer`) | Dibuja qué nombres aparecen juntos en los hechos. | programadas: evidence.read | trabaja |
| 35 | **Iris** | Director de ilustraciones (`illustration_director`) | Busca fotografías libres de los lugares, con autor y licencia. | programadas: connectors.query | trabaja |
| 36 | **Orfeo** | Productor de audio y video (`audio_video_producer`) | Monta una presentación narrada con voz, texto e imágenes. | programadas: evidence.read | trabaja |
| 63 | **Plutarco** | Biógrafo (`biographer`) | Cuenta quiénes son las personas que nombran los hechos. | [Biografía](../apps/api/cdd/harness/skills/biografia.md) | trabaja |

## VI-Calidad

| # | Nombre | Oficio | Para qué está | Skills | Estado |
|---|---|---|---|---|---|
| 37 | **Norma** | Validador de estructuras y contratos (`contract_validator`) | Revisa que el resultado cumpla las reglas antes de mostrarlo. | programadas: contracts.validate | trabaja |
| 38 | **Lince** | Auditor visual e interactivo (`visual_auditor`) | Avisa de lo que se verá mal en pantalla. | programadas: — | trabaja |
| 39 | **Babel** | Especialista en accesibilidad y localización (`accessibility_localization`) | Da una versión de lectura fácil y otra en inglés. | [Lectura fácil](../apps/api/cdd/harness/skills/lectura-facil.md) | trabaja |
| 40 | **Omega** | Auditor editorial final (`final_editorial_auditor`) | Lee el resultado al final y dice si contesta a lo que preguntaste. | [Revisión final](../apps/api/cdd/harness/skills/revision-final.md) | trabaja |

## Skills

55 archivos en `apps/api/cdd/harness/skills`. Editar uno cambia cómo trabaja el agente.

| Skill | Clase | Catálogos |
|---|---|---|
| Análisis de argumentos (`analisis-argumentos`) | Método | — |
| Antropología y sociología de la religión (`antropologia-sociologia`) | Disciplina | openalex, crossref |
| Apologética cristiana (`apologetica-cristiana`) | Disciplina | openalex, crossref, wikisource |
| Defensa honesta (`apologetica-honesta`) | Método | — |
| Apologética islámica y kalam (`apologetica-islamica`) | Disciplina | openalex, crossref, doaj |
| Apologética y polémica judía (`apologetica-judia`) | Disciplina | openalex, crossref, hal |
| Arqueología (`arqueologia`) | Disciplina | openalex, crossref |
| Literatura, arte y símbolos (`arte-literatura`) | Disciplina | openalex, crossref |
| Biografía (`biografia`) | Método | — |
| Biología evolutiva y origen de la vida (`biologia-evolutiva`) | Disciplina | openalex, europepmc, crossref |
| Coherencia lógica (`contradicciones`) | Control | — |
| Cosmología y astrofísica (`cosmologia`) | Disciplina | openalex, arxiv, crossref |
| Crítica de fuentes (`critica-fuentes`) | Método | — |
| Crítica naturalista y ateísmo filosófico (`critica-naturalista`) | Disciplina | openalex, crossref |
| Datación rigurosa (`datacion`) | Método | — |
| Arte del debate (`debate`) | Método | — |
| Defensa de la minoría (`defensa`) | Control | — |
| Derecho y pensamiento político (`derecho-politica`) | Disciplina | openalex, crossref |
| Estadística y diseño de estudios (`estadistica`) | Disciplina | openalex, arxiv, europepmc |
| Ética y filosofía moral (`etica`) | Disciplina | openalex, crossref, europepmc |
| Fuerza de la evidencia empírica (`evidencia-empirica`) | Método | — |
| Filosofía de la ciencia y epistemología (`filosofia-ciencia`) | Disciplina | openalex, crossref |
| Filosofía y metafísica (`filosofia-religion`) | Disciplina | openalex, crossref |
| Física fundamental (`fisica-fundamental`) | Disciplina | openalex, arxiv, crossref |
| Genética y biología molecular (`genetica`) | Disciplina | openalex, europepmc, crossref |
| Geología, paleontología y clima (`geologia-paleontologia`) | Disciplina | openalex, crossref, europepmc |
| Griego antiguo y crítica textual (`griego-critica-textual`) | Disciplina | openalex, crossref |
| Hebreo bíblico y arameo (`hebreo-biblico`) | Disciplina | openalex, crossref |
| Historia del mundo bíblico (`historia-biblica`) | Disciplina | openalex, crossref |
| Historia de la ciencia y la religión (`historia-ciencia`) | Disciplina | openalex, crossref |
| Historia de la Iglesia y patrística (`historia-iglesia`) | Disciplina | openalex, crossref |
| Historia (`historia`) | Disciplina | openalex, crossref |
| Inteligencia artificial y computación (`inteligencia-artificial`) | Disciplina | openalex, arxiv, crossref |
| Estudios islámicos (`islam`) | Disciplina | openalex, crossref |
| Judaísmo y literatura rabínica (`judaismo`) | Disciplina | openalex, crossref |
| Lectura fácil (`lectura-facil`) | Control | — |
| Lingüística y escritura (`linguistica`) | Disciplina | openalex, crossref |
| Matemáticas y lógica formal (`matematicas-logica`) | Disciplina | openalex, arxiv, crossref |
| Medicina y salud (`medicina`) | Disciplina | openalex, europepmc, crossref |
| Neurociencia y conciencia (`neurociencia`) | Disciplina | openalex, europepmc, crossref |
| Escepticismo metódico (`objeciones`) | Control | — |
| Patrística (`patristica`) | Disciplina | openalex, crossref, hal, wikisource |
| Prudencia clínica (`prudencia-clinica`) | Método | — |
| Psicología (`psicologia`) | Disciplina | openalex, europepmc, crossref |
| Psiquiatría (`psiquiatria`) | Disciplina | openalex, europepmc, crossref |
| Química y origen molecular (`quimica`) | Disciplina | openalex, europepmc, crossref |
| Relato fiel (`relato`) | Control | — |
| Religiones y filosofías de Asia (`religiones-asia`) | Disciplina | openalex, crossref |
| Rigor y respeto entre tradiciones (`respeto-tradiciones`) | Método | — |
| Revisión final (`revision-final`) | Control | — |
| Síntesis de disciplinas (`sintesis`) | Control | — |
| Teología católica (`teologia-catolica`) | Disciplina | openalex, crossref, hal, wikisource |
| Teología comparada (`teologia-comparada`) | Disciplina | openalex, crossref |
| Teología ortodoxa (`teologia-ortodoxa`) | Disciplina | openalex, crossref, hal |
| Teología protestante y evangélica (`teologia-protestante`) | Disciplina | openalex, crossref, wikisource |

### Añadir un especialista

1. Crea `skills/mi-disciplina.md` copiando una de clase «disciplina».
2. Añade su fila a `SPECIALISTS` en `apps/api/cdd/harness/registry.py`, con un número y un nombre libres.
3. Ejecuta `python -m cdd.seed` y `python -m cdd.export_agents`.
