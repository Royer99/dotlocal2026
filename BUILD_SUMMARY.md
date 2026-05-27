# BUILD_SUMMARY — MongoDB.local 2026 Demo

## ¿Qué se construyó

```
dotLocal2026/
├── .env                          # MONGODB_URI, ANTHROPIC_API_KEY, VOYAGE_API_KEY (gitignored)
├── .gitignore                    # bloquea .env, .venv, logs, recordings
├── .venv/                        # python 3.13 venv
├── requirements.txt              # pymongo, anthropic, voyageai, langchain-mongodb, mcp, rich, …
├── verify.py                     # pre-flight check (11 verificaciones)
├── Makefile                      # targets verify, seed, demo, reset, backup, …
├── record_backup.sh              # ffmpeg-based screen recording wrapper
├── runbook.md                    # T-24h, T-2h, T-15min, beats narrativos, modos de falla
├── BUILD_SUMMARY.md              # este archivo
│
├── seed/
│   ├── data_pools.py             # 15 categorías, 30 marcas, pools de fragmentos español
│   └── seed.py                   # genera 10k productos + embeddings Voyage paralelos
│
├── agent/
│   ├── run_demo.py               # loop async, streaming, MCP + memoria + render rich
│   ├── tools_voyage.py           # voyage_embed (también es Anthropic tool)
│   ├── tools_index.py            # wait_for_index_ready (poll-en-Python, no en LLM)
│   └── tools_retrieval.py        # run_retrieval_benchmark (3 queries × 2 strategies server-side)
│
├── scripts/
│   ├── reset_indexes.py          # dropea search/vector, preserva embeddings
│   ├── reset_memory.py           # limpia toda memoria
│   ├── reset_session.py SESSION  # limpia solo una sesión
│   └── clean_all.py              # nuclear option (require ALLOW_CLEAN_ALL=yes)
│
├── prompts/
│   └── demo_prompt_es.txt        # el prompt único que se pega en vivo
│
├── logs/                         # JSON + stdout de cada run, gitignored
└── recordings/                   # MP4 backups, gitignored
```

## Comandos para el día del evento

```bash
# T-24h en casa
make verify          # debe salir 11 ✅
make seed            # ~40s si fresco, <1s si ya seedeado
make backup          # genera recordings/backup_<ts>.mp4 como failsafe
make demo SESSION=rehearsal_t24_a   # rehearsal 1/3
make reset           # entre rehearsals; KEEPS embeddings
make demo SESSION=rehearsal_t24_b   # rehearsal 2/3
make reset
make demo SESSION=rehearsal_t24_c   # rehearsal 3/3

# T-2h en el venue (red distinta, IP nueva)
# 1) Atlas UI → Network Access → Add Current IP Address
# 2) make verify
# 3) make reset && make reset-memory && make demo SESSION=venue_silent

# T-15min antes de escena
make reset && make reset-memory
# Tipear pero NO ejecutar todavía:
make demo SESSION=mongodb_local_$(date +%H%M)

# En escena: Enter, pegar prompt de prompts/demo_prompt_es.txt, Enter.
```

## Backup video

Ubicación: `recordings/backup_<timestamp>.mp4`
Genera con: `make backup`
Requisitos: `brew install ffmpeg` + Screen Recording permission para Terminal en macOS Settings → Privacy & Security.

Si la demo en vivo falla más allá de recuperación:
> *"Tengo grabado un rehearsal limpio, vamos a verlo."*
Abre el mp4 en QuickTime/VLC, full screen.

## Stack final

| Componente | Versión / config |
|---|---|
| Modelo | `claude-opus-4-7` (Opus 4.7) |
| Embeddings | Voyage `voyage-3`, 1024 dim, asymmetric (document/query) |
| MCP Server | `mongodb-mcp-server@1` (oficial, npm v1.11.0) vía `npx -y` |
| Agent Skills oficiales | `mongodb-schema-design`, `mongodb-search-and-ai` (plugin oficial v1.1.0) |
| Memoria | `langchain-mongodb` `MongoDBChatMessageHistory` en `agent_memory.demo_sessions` |
| Decisiones de diseño | `agent_memory.design_decisions` vía MCP `insert-one` |
| Catálogo | `local2026_demo.products` — 10,000 docs con embedding pre-computado |
| Atlas tier | M10+ (replica set) — required para Vector/Search |
| Cluster check | `verify.py` valida `setName` (rechaza M0/M2/M5) |

## Optimizaciones clave (lecciones de rehearsals 1-4)

### `wait_for_index_ready` (Python tool nativo)
Los índices de Atlas son async (30-90s). Sin esta tool, el agente poleaba `collection-indexes` 4-5 veces, quemando turns y tokens. Ahora hace UN tool call que polea en Python sin contar contra el LLM budget.

### `run_retrieval_benchmark` (Python tool nativo)
Cada `$vectorSearch` requiere inlinear 1024 floats (~1.75K tokens). 6 aggregations = 10K+ tokens de output + 10 minutos de generación. Esta tool toma TEMPLATES con `QUERY_VECTOR_PLACEHOLDER`, sustituye en Python, corre 6 aggregations server-side. El agente emite ~500 tokens en lugar de ~60K.

### Prompt caching del system block
El system prompt (~6K tokens, skills + instrucciones) es idéntico todos los turns. `cache_control: ephemeral` lo hace 90% más barato del turn 2 en adelante.

### Streaming
`anthropic.AsyncAnthropic.messages.stream` con render por evento. Sin streaming, los responses largos quedaban invisibles 5-10 minutos. Con streaming, deltas aparecen en tiempo real → la audiencia ve al agente "tipear".

### Resultado de optimización
| Versión | Tiempo | Estado |
|---|---|---|
| rehearsal1 (max_tokens 8K, polling) | cortado a 5:53 con `max_tokens` | ❌ |
| rehearsal2 (max_tokens 16K, hybrid pero batchea aggs) | cortado a 10:21 con `max_tokens` | ❌ |
| rehearsal3 (32K + sequential) | timeout API >10 min sin streaming | ❌ |
| rehearsal4 (streaming) | en progreso a 9 min, completaría a ~20 min | ⚠️ |
| **rehearsal5 (benchmark tool + cache + 4K)** | **1:59 ✅** | **✅** |

## Limitaciones conocidas

- **El backup mp4 requiere Screen Recording permission** en macOS y `brew install ffmpeg`. Si no se concedió la permission antes, el primer `make backup` saldrá negro. El script auto-detecta el device "Capture screen 0", pero la permission de macOS se necesita aparte: `System Settings → Privacy & Security → Screen Recording → Terminal` (o el shell que estés usando). Si el mp4 te sale igual negro después de eso, **reinicia el Terminal** — macOS no aplica la permission hasta nuevo proceso.
- **El cluster debe estar despertado** antes de un rehearsal. Atlas M10+ no se pausa automáticamente, pero si el usuario lo paused manualmente, hay que reanudarlo en la UI (~1 min).
- **La IP del laptop debe estar en Network Access del proyecto**. Si cambias de red, repite el step.
- **Las warnings del IDE sobre `mcp`/`anyio`/`langchain_mongodb` no resueltos** son ruido cosmético — el LSP usa Python del sistema, pero el código corre con `.venv/bin/python`.
- **El skill `mongodb-search-and-ai` no garantiza que el agente elija hybrid 100% del tiempo.** En rehearsal1 eligió vector solo. En rehearsals 2-5 eligió hybrid. El system prompt ahora refuerza la decisión, pero LLM variance existe. Plan B narrativo está en `runbook.md`.
- **El cluster del demo solo tiene índices después del primer `make demo` exitoso.** Entre rehearsals, `make reset` los dropea — eso es intencional, porque queremos ver al agente crearlos cada vez.

## Qué hacer si algo falla en vivo

Ver sección "Modos de falla" en `runbook.md`. TL;DR:
1. Errores de tool puntuales → narra el plan B
2. Atlas timeout / network → corta a backup video
3. Agente toma path raro → narra que el agente justificó su decisión

## Costo estimado por rehearsal

- Anthropic Opus 4.7: ~$0.30-0.50 por run completo (con benchmark tool + cache)
- Voyage voyage-3: <$0.01 por run (los embeddings de queries son ~3 × 50 tokens)
- Atlas M10+: cargo fijo, no por consulta

Total: ~$0.50 por rehearsal. 5 rehearsals + el demo en vivo = ~$3 USD.
