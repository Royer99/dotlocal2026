# Runbook — MongoDB.local 2026 Demo

**Charla:** "Dos clientes, una plataforma — ¿por qué tanto desarrolladores como agentes eligen MongoDB?"
**Duración del demo:** ~2 minutos en vivo (validado en rehearsal5 a 1:59)
**Audiencia:** 200-400 personas, fila 30 = última visible

---

## T-24h — en casa

1. Asegurar que el cluster Atlas esté **encendido** (no paused) y que la **IP del laptop esté en el Network Access** del proyecto.
2. Pre-flight completo:
   ```bash
   make verify
   ```
   Espera 11 ✅ verdes. Si algo falla, fix antes de continuar.
3. Seed (si nunca se ha corrido, o si la colección no tiene 10,000 docs con embeddings):
   ```bash
   make seed
   ```
   Toma ~40 segundos: generate 0.2s + Voyage 15s + insert 26s. **Idempotente** — si ya hay 10,000 docs con embeddings, sale en <1 seg.
4. **Tres rehearsals completos** con session distintas:
   ```bash
   make reset && make reset-memory
   make demo SESSION=rehearsal_t24_a
   make reset
   make demo SESSION=rehearsal_t24_b
   make reset
   make demo SESSION=rehearsal_t24_c
   ```
5. Guardar los 3 JSON logs (`logs/demo_run_<sess>_*.json`). Comparar:
   - ¿Eligió hybrid en los 3? (Debería — el skill lo guía claramente.)
   - ¿Las queries comparativas mostraron una diferencia real entre hybrid y naive?
   - ¿Cuánto tardó? Esperado: <3 minutos en cada uno.
6. Generar el **backup mp4**:
   ```bash
   make backup
   ```
   Esto resetea, recorre, recorta vídeo. Sale en `recordings/backup_<ts>.mp4`. **Abre el mp4 y mira al menos los primeros 30 segundos** para confirmar que no quedó negro / cortado / con el shell de otra app encima.

## T-2h — en el venue

1. Conectar laptop al proyector. Ajustar resolución para que la terminal se vea desde fila 30.
   - Font size en el terminal: 18-22pt mínimo
   - Ancho de la terminal: 120 columnas (es el `width=120` que tiene `make_console` en `agent/run_demo.py`)
   - Tema: oscuro (los paneles de rich están coloreados para fondo oscuro)
2. Conectar a la red del venue. **La IP cambió.** Ir a Atlas → Network Access → Add Current IP Address. Esperar 30-60 seg que propague.
3. `make verify` otra vez. Si MONGODB_URI no conecta, ese es el problema del IP allowlist.
4. Un rehearsal silencioso (sin audio, con `make demo SESSION=venue_silent`). Solo para confirmar que el ambiente del venue (red, latencia) no rompe nada.

## T-15 min — antes de salir a escena

1. Cluster limpio:
   ```bash
   make reset && make reset-memory
   ```
2. Abrir la terminal con el comando escrito pero **sin presionar Enter**:
   ```bash
   make demo SESSION=mongodb_local_$(date +%H%M)
   ```
3. Beber agua. Respirar.

## En vivo — beats narrativos

Después de tu última slide, ya transicionando al demo:

### 0:00 (saliendo de la slide)
> *"Hasta aquí les he dicho que un agente PUEDE usar MongoDB. Ahora se los voy a mostrar. Un solo prompt, dos minutos."*

### 0:15 — presionas Enter en la terminal
Pegas el prompt (está en `prompts/demo_prompt_es.txt`). Presionas Enter otra vez.

**Estás silencioso 5 segundos** mientras el system context se imprime y el MCP server arranca.

### 0:30 — 1:00 — agente inspeccionando (collection-schema, collection-indexes, find)
> *"Miren lo primero que hace. No empieza a programar — empieza a investigar el dato. Igual que haría un arquitecto senior."*

### 1:00 — 1:15 — agente razona vector vs hybrid y emite create-index ×2 + voyage_embed en paralelo
> *"Ahora está decidiendo. Vector search solo no le basta porque hay filtros estructurados y recencia. Está pensando en hybrid. Esto es el skill oficial `mongodb-search-and-ai` — el playbook de MongoDB para esta decisión, cargado en su contexto."*

### 1:15 — 1:50 — wait_for_index_ready ×2 muestra build async (~35s)
> *"Mientras Atlas construye los índices — vector + Atlas Search — el agente espera. Builds asíncronos, una sola plataforma soportando ambos."*

### 1:50 — 2:00 — run_retrieval_benchmark dispara 3 queries × 2 strategies
> *"Y aquí está la prueba. Tres queries. A la izquierda, su diseño hybrid. A la derecha, vector search ingenuo. Miren la diferencia: hybrid respeta el filtro de precio y muestra productos más recientes; el ingenuo trae cosas caras o viejas."*

### 2:00 — 2:30 — agente comenta resultados + emite insert-one para design_decisions
> *"Y antes de terminar — guarda sus decisiones de diseño. En MongoDB. La misma base que el dato operacional, el vector, y la memoria del agente. Una plataforma."*

### 2:30 — cierre
> *"Lo que vieron es un agente eligiendo MongoDB por las mismas razones que ustedes lo eligen: schema flexible, query expresivo, una plataforma. Dos clientes. Una plataforma. Gracias."*

## Modos de falla — recuperación de 1 línea

| Síntoma | Línea de recuperación |
|---|---|
| Primera respuesta tarda >15 seg | *"Está leyendo los dos skills, son varios miles de palabras."* |
| MCP timeout / error visible | *"Déjenme mostrarles cómo se ve cuando todo conecta."* → corta a backup video |
| Voyage rate limit (raro con 3 queries) | *"El embedding model está warm-up."* |
| Agente elige path inesperado (ej. solo vector) | *"El agente justificó su decisión con criterio, aun si yo hubiera elegido diferente."* |
| Agente alucina nombre de operador | *"Ahí — esa es la diferencia entre un agente con skills oficiales y uno sin contexto. Déjenme mostrarles el ejemplo con skills."* |
| Index timeout (>120s en wait_for_index_ready) | *"El build de Atlas Search tarda más cuando el cluster está bajo carga. Vamos al backup."* → corta a backup video |
| Algo se rompe sin recuperación | *"Tengo grabado un rehearsal limpio, vamos a verlo."* → corta a backup video |

## Cosas que NO hacer en vivo

- ❌ No interrumpir al agente mientras razona. Silencio en escena es OK.
- ❌ No leer el output palabra por palabra — narras la decisión, no transcribes.
- ❌ No prometer "esto va a funcionar." Déjalo funcionar.
- ❌ No mencionar nombres de competidores (Pinecone, Elastic). Tu tesis ya lo implica.
- ❌ No correr `make seed` en vivo. Toma ~40s y consume créditos.
- ❌ No correr `make clean-all` jamás antes del evento. Re-seedear toma 3-5 min.

## Post-evento

- Guardar el log final: `logs/demo_run_mongodb_local_*.json`
- Subir el mp4 backup a Drive interno por si alguien lo pide
- Si alguien preguntó por el código: GitHub repo público (a definir post-evento)
