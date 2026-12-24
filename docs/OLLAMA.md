# Ollama y la respuesta directa

## Qué modelo atiende cada investigación

| Modo | Modelo | Coste |
|---|---|---|
| Rápida | Ollama, si está configurado; si falla o no logra ninguna cita válida, Gemini | 0 con Ollama |
| Profunda | Gemini siempre | según tokens |

En «Investigar» se puede elegir el motor de una rápida. La elección es estricta: con Ollama elegido no se gasta en Gemini aunque falle. Desde
la API, sin `preferences.engine`, se aplica la tabla.

Ollama se ejecuta en el mismo ordenador que la API. En Render no está disponible: allí `CDD_OLLAMA_MODEL` se deja vacío y la rápida usa Gemini.

| Variable | Por defecto | Para qué |
|---|---|---|
| `CDD_OLLAMA_MODEL` | vacío (en `probar-local.ps1`: `auto`) | `auto` elige el mejor instalado; o un nombre |
| `CDD_OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | dónde escucha Ollama |
| `CDD_OLLAMA_NUM_CTX` | 8192 | contexto; más grande ocupa más memoria |
| `CDD_OLLAMA_TIMEOUT_S` | 420 | espera máxima por llamada |
| `CDD_OLLAMA_FALLBACK_GEMINI` | true | `false` impide que la rápida gaste en Gemini |

`auto` descarta los modelos de embeddings, visión y código, y los «cloud» de Ollama, porque estos enviarían la pregunta fuera del ordenador.
Los modelos que razonan siempre en voz alta (`qwen3:4b` es uno) agotarían la respuesta: en los Qwen se les entrega el razonamiento ya
cerrado; los demás se cortan pronto con un aviso.

## Citas con un modelo local

Los modelos pequeños copian peor. Una cita se acepta si sus palabras están en la fuente en el mismo orden, y se guarda siempre el texto
de la fuente (`cdd/evidence/quotes.py`). Si cambia una palabra o una cifra, se descarta.

## «Qué dice la ciencia»: el dato exacto

Toda investigación con modelo termina con una tarea `answer` (`cdd/harness/agents/answer.py`) que responde a la pregunta concreta. El
resultado va en `KnowledgePacket.answer` (contrato 1.2.0) y encabeza la página. Después de que el modelo la redacte, el sistema comprueba:

- que cada punto cite afirmaciones verificadas del paquete;
- que la parte científica no se apoye en creencias, teología ni argumentos filosóficos, que van aparte con su nombre;
- que cada cifra figure en la cita literal de la fuente (`cdd/evidence/figures.py`); si no, se retira.

La certeza «alta» exige dos obras distintas o un consenso declarado. Con Ollama la explicación son las propias afirmaciones citadas, sin
redacción añadida: los modelos pequeños tienden a completarla con lo que saben.

El dato lleva siempre qué mide. Si no es exactamente lo preguntado (la edad de unos fósiles cuando se pregunta por Adán), se avisa antes
de mostrarlo; que lo sea o no lo decide el modelo.

Si no hay dato, dice «Sin dato exacto» y explica por qué. No se comprueba de forma automática que la explicación interprete bien la
fuente: por eso siempre muestra sus referencias.

## Qué se puede esperar de cada modelo

Medido con la misma pregunta («cronología de lo que se dijo de Jesucristo desde el Edén hasta su nacimiento»), buscadores reales y sin
tarjeta gráfica (4 núcleos). Las preguntas que piden un recorrido se leen en 5 partes en vez de una (`CDD_OLLAMA_WIDE_READINGS`).

| Modelo | Tiempo | Resultado |
|---|---|---|
| `qwen3:1.7b` | 8 min | 13 hechos, varios ajenos al tema y uno traducido al revés. La web avisa cuando se usa un modelo así de pequeño |
| `qwen3:4b` | 25 min | 19 hechos sobre el tema, casi sin fechas y con alguna traducción torpe |

Para una cronología extensa, usa la investigación profunda (Gemini).
