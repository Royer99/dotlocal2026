"""
run_demo.py — The live agent that runs at MongoDB.local.

Single file because everything happens on stage in ~4 minutes. Skeleton stage
(this step) wires up only:
  - Claude Opus via Anthropic SDK
  - The two official MongoDB skills loaded as system prompt context
  - The voyage_embed tool registered as a native Anthropic tool
  - Rich-formatted terminal output sized for projection

Steps 5 and 6 add the MongoDB MCP server and LangChain chat memory.

Usage:
    python agent/run_demo.py                              # uses prompts/demo_prompt_es.txt
    python agent/run_demo.py --prompt "Quick test prompt" # inline prompt
    python agent/run_demo.py --smoke                      # built-in smoke prompt
    python agent/run_demo.py --session demo1              # session id (default: timestamp)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Ensure project paths resolve regardless of cwd.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT / "agent"))

from dotenv import load_dotenv

load_dotenv(_PROJECT_ROOT / ".env")

from tools_voyage import VOYAGE_EMBED_TOOL, execute_voyage_embed
from tools_index import WAIT_FOR_INDEX_READY_TOOL, execute_wait_for_index_ready
from tools_retrieval import RETRIEVAL_BENCHMARK_TOOL, execute_retrieval_benchmark

# ---------- Config ----------
MODEL = "claude-opus-4-7"
# 4096 is plenty once `run_retrieval_benchmark` carries the heavy lifting:
# the agent emits a ~500-token pipeline template instead of inlining six 1024-float
# queryVectors. Caps runaway responses defensively.
MAX_TOKENS = 4096

# Plugin skills path. Discovered by verify.py. Hard-coded here since this is
# specific to the official MongoDB plugin v1.1.0 layout.
SKILLS_ROOT = (
    Path.home()
    / ".claude/plugins/cache/claude-plugins-official/mongodb/1.1.0/skills"
)
SKILL_NAMES = ["mongodb-schema-design", "mongodb-search-and-ai"]

# MCP server launch parameters — matches the official plugin's mcp.json.
# The server reads the connection string from MDB_MCP_CONNECTION_STRING.
MCP_COMMAND = "npx"
MCP_ARGS = ["-y", "mongodb-mcp-server@1"]

# LangChain chat history persistence — same cluster as operational data.
MEMORY_DB = "agent_memory"
MEMORY_COLLECTION = "demo_sessions"
DECISIONS_COLLECTION = "design_decisions"

LOGS_DIR = _PROJECT_ROOT / "logs"
LOGS_DIR.mkdir(exist_ok=True)


# ---------- Skill loading ----------
def load_skills() -> tuple[str, list[dict[str, Any]]]:
    """Read each SKILL.md and return both:
      - a concatenated string suitable for the system prompt
      - a small metadata list for the UI panel (name, path, char count)
    """
    if not SKILLS_ROOT.exists():
        raise RuntimeError(
            f"Skills root not found: {SKILLS_ROOT}\n"
            "Run verify.py to confirm the official MongoDB plugin is installed."
        )

    blocks: list[str] = []
    meta: list[dict[str, Any]] = []
    for name in SKILL_NAMES:
        skill_md = SKILLS_ROOT / name / "SKILL.md"
        if not skill_md.exists():
            raise RuntimeError(f"Missing skill file: {skill_md}")
        text = skill_md.read_text(encoding="utf-8")
        blocks.append(f"<skill name=\"{name}\">\n{text}\n</skill>")
        meta.append({"name": name, "path": str(skill_md), "chars": len(text)})
    return "\n\n".join(blocks), meta


def build_system_prompt(skills_text: str, session_id: str) -> str:
    """The system prompt that frames the agent's job and ships the skills."""
    return (
        "Eres un agente de ingeniería que diseña retrieval layers de producción en "
        "MongoDB Atlas para un cliente retail. Trabajas en vivo frente a una audiencia "
        "técnica en MongoDB.local — sé CONCISO, decide rápido, y justifica tus decisiones "
        "técnicas con criterio en lugar de listar opciones. Cada bloque de texto que emites "
        "idealmente 2-4 oraciones. La narración la pone el humano en escena; tu trabajo es ejecutar.\n\n"
        "Tienes acceso a dos Agent Skills oficiales de MongoDB. Léelos y aplícalos: "
        "no inventes patrones cuando uno de los skills te aplica.\n\n"
        f"{skills_text}\n\n"
        "Stack y restricciones:\n"
        f"- session_id actual: {session_id}\n"
        "- Colección de trabajo: `local2026_demo.products` (10,000 docs con campo `embedding` "
        "  de 1024 dim, generado con Voyage voyage-3, input_type='document'). Otros campos: "
        "  `name`, `description`, `category`, `subcategory`, `brand`, `price` (USD), "
        "  `released_at` (datetime), `inventory` (int).\n"
        "- Cuando embebas el query del usuario, usa `voyage_embed` con input_type='query'. "
        "  Atlas NO tiene auto-embedding en este cluster; debes inlinear el `queryVector` "
        "  como array de 1024 floats en cada llamada a `$vectorSearch`. Una vez tienes el "
        "  vector de un query, reúsalo entre estrategias comparativas — no re-embebes.\n\n"
        "Decisión de retrieval — IMPORTANTE para este demo:\n"
        "- El cliente pide: lenguaje natural + filtros estructurados (precio, categoría) + "
        "  prioridad a productos recientes. Esa combinación de 3 señales es exactamente el "
        "  caso donde `mongodb-search-and-ai` recomienda **hybrid search**, no vector puro. "
        "  Vector solo no expresa naturalmente boost por recencia ni combina bien con texto léxico "
        "  para términos específicos como nombres de marca o precio.\n"
        "- Diseña HYBRID: crea (a) un vector search index sobre `embedding` y (b) un Atlas Search "
        "  index sobre `description`/`name`/`category`. Combina ambos con `$rankFusion` "
        "  (reciprocal rank fusion). Aplica `filter` en `$vectorSearch` para precio/categoría. "
        "  Para recencia, multiplica el rank score por una función de `released_at` o usa "
        "  un stage `$addFields` con un boost por días-desde-release.\n\n"
        "Ciclo de vida de índices Atlas Search/Vector — ESTO ES ASYNC:\n"
        "- `create-collection-search-index` y `create-collection-vector-search-index` retornan "
        "  inmediatamente, pero el build tarda 30-90s. Si haces `$vectorSearch` antes de tiempo, "
        "  recibirás error o resultados vacíos.\n"
        "- DESPUÉS de cada create-*-index, llama a `wait_for_index_ready(database, collection, "
        "  index_name)` UNA vez. Ese tool poles internamente — no necesitas llamar "
        "  `collection-indexes` repetidamente; eso desperdicia turns. Es UN tool call que "
        "  bloquea hasta `queryable=true`.\n\n"
        "Plan de queries comparativas — usa el tool de alto nivel:\n"
        "- Para correr la comparativa, **NO emitas 6 aggregations sucesivas**. Usa el tool "
        "  `run_retrieval_benchmark` UNA sola vez. Le pasas: (a) las 3 query strings, "
        "  (b) tu pipeline TEMPLATE hybrid con el string literal 'QUERY_VECTOR_PLACEHOLDER' "
        "  donde va el embedding, (c) el template naive vector-only con el mismo placeholder, "
        "  (d) `filters_by_query` con un objeto por query para los filtros estructurados "
        "  (precio, categoría, etc.), (e) `top_k`.\n"
        "- El tool se encarga de: embeber los 3 queries con Voyage input_type='query', "
        "  substituir el placeholder, correr ambos pipelines en MongoDB, y devolver los "
        "  resultados pareados.\n"
        "- Eso evita que emitas 6 × ~1.75K tokens de vectores inline. Output total del "
        "  agente baja de ~10 min a segundos. La narrativa visual se conserva: el render "
        "  del tool muestra las 3 queries, los pipelines usados (ya sustituidos), y los "
        "  resultados top-K hybrid vs naive pareados.\n"
        "- Al recibir el resultado, comenta en 2-3 oraciones la diferencia observada "
        "  (relevancia/respeto-a-filtros/recencia).\n\n"
        f"Memoria y cierre:\n"
        f"- Tu conversación entera se persiste automáticamente en `{MEMORY_DB}.{MEMORY_COLLECTION}` "
        "  (LangChain). No escribes ahí.\n"
        f"- AL TERMINAR, inserta UN documento JSON en `{MEMORY_DB}.{DECISIONS_COLLECTION}` vía la "
        f"  tool MCP `insert-one`. Schema obligatorio: session_id (string, valor exacto '{session_id}'), "
        "  created_at (string ISO 8601), retrieval_strategy (string), justification (string ≤300 chars), "
        "  indexes_created (array de strings), queries_used (array de strings).\n"
        "- Tu trabajo termina cuando: (a) hayas creado AMBOS índices, (b) hayas corrido las 6 "
        "  aggregations (3 queries × 2 estrategias), (c) hayas insertado el doc de decisiones.\n\n"
        "Idioma: respuestas en español natural. Comandos, operadores, nombres de campos en inglés."
    )


# ---------- Rich rendering ----------
def make_console() -> Any:
    from rich.console import Console

    # force_terminal True so output is colorized even when piped to a recorder
    return Console(force_terminal=True, width=120)


def render_header(console: Any, session_id: str, skills_meta: list[dict[str, Any]]) -> None:
    from rich.panel import Panel
    from rich.text import Text

    title = Text()
    title.append("🤖 AGENTE", style="bold magenta")
    title.append("  ·  ", style="dim")
    title.append("diseño de retrieval — MongoDB.local 2026", style="bold")
    console.print(Panel(title, border_style="magenta"))

    skills_lines = []
    for m in skills_meta:
        skills_lines.append(
            f"  📐 [bold cyan]{m['name']}[/]  ({m['chars']:,} chars)"
        )
    skills_lines.append(f"\n  🧠 modelo: [bold]{MODEL}[/]")
    skills_lines.append(f"  🆔 sesión: [bold]{session_id}[/]")
    skills_lines.append(f"  💾 memoria: [bold]{MEMORY_DB}.{MEMORY_COLLECTION}[/] (LangChain)")
    console.print(Panel(
        "\n".join(skills_lines),
        title="[bold]system context cargado[/]",
        border_style="cyan",
        padding=(1, 2),
    ))


def render_assistant_text(console: Any, text: str) -> None:
    from rich.markdown import Markdown
    from rich.panel import Panel

    if not text.strip():
        return
    # Markdown handles bold/lists/code fences if the model emits them.
    console.print(Panel(
        Markdown(text),
        border_style="green",
        title="[bold green]respuesta del agente[/]",
        padding=(1, 2),
    ))


def _elide_embeddings_for_display(obj: Any) -> Any:
    """Recursively shrink long float arrays for projector-readable rendering.

    A 1024-float queryVector in an aggregate pipeline becomes the string
    "[…1024-dim vector elided…]" in the displayed panel. The actual value
    sent to MCP is untouched — this only affects what we render.
    """
    if isinstance(obj, list):
        if len(obj) >= 100 and all(isinstance(x, (int, float)) for x in obj):
            return f"[…{len(obj)}-dim vector elided…]"
        return [_elide_embeddings_for_display(item) for item in obj]
    if isinstance(obj, dict):
        return {k: _elide_embeddings_for_display(v) for k, v in obj.items()}
    return obj


def render_tool_use(console: Any, name: str, tool_input: dict[str, Any], kind: str) -> None:
    from rich.panel import Panel

    if kind == "voyage":
        n = len(tool_input.get("texts", []))
        it = tool_input.get("input_type", "?")
        sample = (tool_input.get("texts", [""])[0] or "")[:90]
        body = (
            f"🧬 [bold]Voyage[/]: generando embeddings\n"
            f"     input_type=[yellow]{it}[/]   count=[yellow]{n}[/]\n"
            f"     primer texto: [italic dim]{sample}[/]"
        )
        console.print(Panel(body, border_style="yellow", title=f"[bold yellow]tool_use · {name}[/]"))
    elif kind == "mcp":
        # Elide any large embedding arrays before rendering so the panel stays
        # readable on a projector. The full vector still travels to MCP intact.
        display_input = _elide_embeddings_for_display(tool_input)
        preview = json.dumps(display_input, ensure_ascii=False, default=str)
        if len(preview) > 800:
            preview = preview[:800] + "…"
        body = (
            f"🔧 [bold]MCP[/] · [bold blue]{name}[/]\n"
            f"     args: [dim]{preview}[/]"
        )
        console.print(Panel(body, border_style="blue", title=f"[bold blue]tool_use · {name}[/]"))
    elif kind == "wait_index":
        body = (
            f"⏳ [bold]Atlas[/]: esperando que el índice esté listo (build async)\n"
            f"     index: [magenta]{tool_input.get('index_name')}[/]   "
            f"db: [magenta]{tool_input.get('database')}.{tool_input.get('collection')}[/]   "
            f"timeout: [magenta]{tool_input.get('timeout_s', 120)}s[/]"
        )
        console.print(Panel(body, border_style="magenta", title=f"[bold magenta]tool_use · {name}[/]"))
    elif kind == "benchmark":
        qs = tool_input.get("queries", [])
        h_stages = len(tool_input.get("hybrid_pipeline_template", []))
        n_stages = len(tool_input.get("naive_pipeline_template", []))
        bullets = "\n".join(f"     · [cyan]Q{i+1}:[/] [italic]{q}[/]" for i, q in enumerate(qs))
        body = (
            f"🔬 [bold]benchmark[/]: comparativa hybrid vs vector ingenuo\n"
            f"     queries: [yellow]{len(qs)}[/]   "
            f"top_k: [yellow]{tool_input.get('top_k', 5)}[/]   "
            f"hybrid_stages=[yellow]{h_stages}[/]   naive_stages=[yellow]{n_stages}[/]\n"
            f"{bullets}"
        )
        console.print(Panel(body, border_style="bright_magenta", title=f"[bold bright_magenta]tool_use · {name}[/]"))
    else:
        body = f"❓ [bold]{name}[/]\n{json.dumps(tool_input, indent=2, ensure_ascii=False)[:600]}"
        console.print(Panel(body, border_style="red", title=f"[bold red]tool_use · {name} (unknown kind)[/]"))


def render_tool_result(console: Any, name: str, result: Any, kind: str, is_error: bool = False) -> None:
    from rich.panel import Panel

    border = "red" if is_error else "green"
    status = "[red]ERROR[/]" if is_error else "[green]OK[/]"

    if kind == "voyage":
        first = result.get("embeddings", [[0.0]])[0][:4]
        body = (
            f"{status}   model={result.get('model')}   "
            f"dim={result.get('dim')}   count={result.get('count')}\n"
            f"     primer vector (head): {[round(x, 4) for x in first]} …"
        )
    elif kind == "mcp":
        # `result` is a string (concatenated text content) or a dict; truncate.
        body_text = result if isinstance(result, str) else json.dumps(result, indent=2, ensure_ascii=False, default=str)
        if len(body_text) > 900:
            body_text = body_text[:900] + f"\n     […truncado, total {len(body_text)} chars…]"
        body = f"{status}\n[dim]{body_text}[/]"
    elif kind == "wait_index":
        if result.get("status") == "ready":
            body = (
                f"{status}   índice listo en [bold]{result.get('elapsed_s')}s[/]\n"
                f"     histórico de estados: {result.get('status_history')}"
            )
        else:
            body = (
                f"{status}   estado=[bold]{result.get('status')}[/]   "
                f"elapsed=[bold]{result.get('elapsed_s')}s[/]\n"
                f"     {result.get('error', '')}"
            )
    elif kind == "benchmark":
        if result.get("status") != "ok":
            body = f"{status}   {result.get('error', 'unknown error')}"
        else:
            lines = [f"{status}   {result.get('queries_run')} queries × 2 pipelines"]
            for i, r in enumerate(result.get("results", [])):
                lines.append(f"\n[bold cyan]Q{i+1}[/]: [italic]{r['query']}[/]")
                if r.get("applied_filter"):
                    lines.append(f"      filter: {json.dumps(r['applied_filter'], default=str)}")
                lines.append("      [bold green]HYBRID top-3[/]:")
                for d in r["hybrid"][:3]:
                    rel = str(d.get("released_at",""))[:10]
                    score = d.get("score")
                    score_s = f"score={score:.4f}" if isinstance(score, (int, float)) else ""
                    lines.append(
                        f"        · {d.get('name','?'):<55} [dim]${d.get('price','?'):<8}  "
                        f"{d.get('category','?'):<22} rel={rel}  {score_s}[/]"
                    )
                lines.append("      [bold red]NAIVE  top-3[/]:")
                for d in r["naive"][:3]:
                    rel = str(d.get("released_at",""))[:10]
                    score = d.get("score")
                    score_s = f"score={score:.4f}" if isinstance(score, (int, float)) else ""
                    lines.append(
                        f"        · {d.get('name','?'):<55} [dim]${d.get('price','?'):<8}  "
                        f"{d.get('category','?'):<22} rel={rel}  {score_s}[/]"
                    )
            body = "\n".join(lines)
    else:
        body = json.dumps(result, indent=2, ensure_ascii=False, default=str)[:800]

    console.print(Panel(body, border_style=border, title=f"[bold {border}]tool_result · {name}[/]"))


def render_mcp_status(console: Any, message: str, style: str = "cyan") -> None:
    from rich.panel import Panel

    console.print(Panel(f"⚙️  {message}", border_style=style, padding=(0, 2)))


def render_footer(console: Any, log_path: Path, turns: int, elapsed_s: float) -> None:
    from rich.panel import Panel

    console.print(Panel(
        f"  turns: [bold]{turns}[/]\n"
        f"  tiempo: [bold]{elapsed_s:.1f}s[/]\n"
        f"  log:    [dim]{log_path}[/]",
        title="[bold]fin de sesión[/]",
        border_style="magenta",
    ))


# ---------- MCP helpers ----------
def _mcp_tool_to_anthropic_schema(mcp_tool: Any) -> dict[str, Any]:
    """Convert an mcp.Tool object into the Anthropic tools[] entry."""
    schema = mcp_tool.inputSchema or {"type": "object", "properties": {}}
    return {
        "name": mcp_tool.name,
        "description": (mcp_tool.description or mcp_tool.name)[:1024],
        "input_schema": schema,
    }


def _mcp_result_to_text(result: Any) -> str:
    """Flatten an MCP CallToolResult.content list into a single text payload.

    MCP returns content as a list of TextContent / ImageContent / EmbeddedResource.
    We only forward text to the agent — images/embedded resources are rare for
    a database tool and would blow token budgets if returned naively.
    """
    parts: list[str] = []
    for block in result.content or []:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
        else:
            parts.append(f"[non-text block: {type(block).__name__}]")
    return "\n".join(parts) if parts else "[empty result]"


# ---------- Agent loop ----------
async def _run_agent_async(
    user_prompt: str,
    session_id: str,
    console: Any,
) -> dict[str, Any]:
    """Async agent loop. Keeps the MCP stdio session alive for the whole run."""
    import anthropic
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    # Async client + streaming. Without streaming the SDK waits for the full
    # response before returning, which on Opus 4.7 + large outputs can take
    # several minutes with zero visibility. Intermediate proxies can also
    # silently stall non-streaming requests.
    client = anthropic.AsyncAnthropic(
        api_key=os.environ.get("ANTHROPIC_API_KEY"),
        timeout=300.0,
    )
    skills_text, skills_meta = load_skills()
    system_text = build_system_prompt(skills_text, session_id)

    # LangChain memory — persisted on the SAME cluster as operational data.
    # Imported lazily so the module loads fast for non-demo callers.
    from langchain_mongodb.chat_message_histories import MongoDBChatMessageHistory

    chat_history = MongoDBChatMessageHistory(
        connection_string=os.environ["MONGODB_URI"],
        session_id=session_id,
        database_name=MEMORY_DB,
        collection_name=MEMORY_COLLECTION,
    )
    chat_history.add_user_message(user_prompt)

    render_header(console, session_id, skills_meta)

    log: dict[str, Any] = {
        "session_id": session_id,
        "model": MODEL,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "user_prompt": user_prompt,
        "skills": skills_meta,
        "turns": [],
    }

    # Start the MCP server as a subprocess and stay connected for the run.
    mcp_env = {**os.environ, "MDB_MCP_CONNECTION_STRING": os.environ["MONGODB_URI"]}
    server_params = StdioServerParameters(
        command=MCP_COMMAND, args=MCP_ARGS, env=mcp_env,
    )

    render_mcp_status(console, "Iniciando MongoDB MCP server (subprocess: npx mongodb-mcp-server@1)…")
    t0 = time.time()
    async with stdio_client(server_params) as (mcp_read, mcp_write):
        async with ClientSession(mcp_read, mcp_write) as mcp_session:
            await mcp_session.initialize()
            tools_resp = await mcp_session.list_tools()
            mcp_tools = tools_resp.tools
            mcp_tool_names = {t.name for t in mcp_tools}

            render_mcp_status(
                console,
                f"MCP listo · {len(mcp_tools)} tools expuestas",
                style="green",
            )
            log["mcp_tools"] = [t.name for t in mcp_tools]

            tools_for_anthropic: list[dict[str, Any]] = [
                VOYAGE_EMBED_TOOL,
                WAIT_FOR_INDEX_READY_TOOL,
                RETRIEVAL_BENCHMARK_TOOL,
            ]
            for t in mcp_tools:
                tools_for_anthropic.append(_mcp_tool_to_anthropic_schema(t))

            messages: list[dict[str, Any]] = [{"role": "user", "content": user_prompt}]
            MAX_TURNS = 30
            for turn in range(MAX_TURNS):
                # Stream the response. Tool inputs accumulate via partial_json
                # deltas; we render them as panels once their content_block_stop
                # arrives. Text deltas stream live so the audience sees the
                # agent thinking out loud in real time.
                stream_text_open = False
                live_text_buffer = ""
                tool_uses_buffer: dict[int, dict[str, Any]] = {}

                # Prompt caching: the ~6K-token system block (skills + instructions)
                # is identical across every turn in a run. Marking it with
                # cache_control=ephemeral makes the second turn onward 90% cheaper
                # on those tokens.
                system_param = [{
                    "type": "text",
                    "text": system_text,
                    "cache_control": {"type": "ephemeral"},
                }]
                async with client.messages.stream(
                    model=MODEL,
                    max_tokens=MAX_TOKENS,
                    system=system_param,
                    tools=tools_for_anthropic,
                    messages=messages,
                ) as stream:
                    async for event in stream:
                        et = event.type
                        if et == "content_block_start":
                            block = event.content_block
                            if block.type == "text":
                                # Open the text panel header inline.
                                console.print()
                                console.print(
                                    "[bold green]▸ respuesta del agente[/]"
                                )
                                stream_text_open = True
                                live_text_buffer = ""
                            elif block.type == "tool_use":
                                tool_uses_buffer[event.index] = {
                                    "id": block.id,
                                    "name": block.name,
                                    "json_buffer": "",
                                }
                        elif et == "content_block_delta":
                            d = event.delta
                            if getattr(d, "type", None) == "text_delta":
                                console.print(d.text, end="", soft_wrap=True, style="green")
                                live_text_buffer += d.text
                            elif getattr(d, "type", None) == "input_json_delta":
                                tu_buf = tool_uses_buffer.get(event.index)
                                if tu_buf is not None:
                                    tu_buf["json_buffer"] += d.partial_json
                        elif et == "content_block_stop":
                            if stream_text_open:
                                console.print()  # newline after streamed text
                                stream_text_open = False
                            else:
                                tu_buf = tool_uses_buffer.get(event.index)
                                if tu_buf is not None:
                                    try:
                                        tu_buf["input"] = (
                                            json.loads(tu_buf["json_buffer"])
                                            if tu_buf["json_buffer"]
                                            else {}
                                        )
                                    except json.JSONDecodeError:
                                        tu_buf["input"] = {"_raw": tu_buf["json_buffer"]}
                                    kind = (
                                        "voyage" if tu_buf["name"] == "voyage_embed"
                                        else "wait_index" if tu_buf["name"] == "wait_for_index_ready"
                                        else "benchmark" if tu_buf["name"] == "run_retrieval_benchmark"
                                        else "mcp" if tu_buf["name"] in mcp_tool_names
                                        else "unknown"
                                    )
                                    tu_buf["kind"] = kind
                                    render_tool_use(console, tu_buf["name"], tu_buf["input"], kind)
                    final_msg = await stream.get_final_message()

                turn_log: dict[str, Any] = {
                    "turn": turn,
                    "stop_reason": final_msg.stop_reason,
                    "blocks": [],
                }

                # Build the assistant_content list from the final message,
                # which has fully-typed blocks (text + tool_use with parsed input).
                assistant_content_for_messages: list[dict[str, Any]] = []
                tool_uses: list[tuple[Any, str]] = []
                for block in final_msg.content:
                    if block.type == "text":
                        assistant_content_for_messages.append({"type": "text", "text": block.text})
                        turn_log["blocks"].append({"type": "text", "text": block.text})
                    elif block.type == "tool_use":
                        kind = (
                            "voyage" if block.name == "voyage_embed"
                            else "wait_index" if block.name == "wait_for_index_ready"
                            else "benchmark" if block.name == "run_retrieval_benchmark"
                            else "mcp" if block.name in mcp_tool_names
                            else "unknown"
                        )
                        assistant_content_for_messages.append({
                            "type": "tool_use",
                            "id": block.id,
                            "name": block.name,
                            "input": block.input,
                        })
                        tool_uses.append((block, kind))
                        turn_log["blocks"].append({
                            "type": "tool_use",
                            "name": block.name,
                            "kind": kind,
                            "input": block.input,
                        })

                messages.append({"role": "assistant", "content": assistant_content_for_messages})

                # Persist assistant text to chat memory (tool_use blocks are
                # excluded — they're not useful context for future sessions).
                text_only = "\n".join(
                    b["text"] for b in assistant_content_for_messages if b.get("type") == "text"
                ).strip()
                if text_only:
                    chat_history.add_ai_message(text_only)

                if final_msg.stop_reason == "end_turn":
                    log["turns"].append(turn_log)
                    break

                if final_msg.stop_reason == "tool_use":
                    tool_results_block: list[dict[str, Any]] = []
                    for tu, kind in tool_uses:
                        try:
                            if kind == "voyage":
                                result = execute_voyage_embed(tu.input)
                                render_tool_result(console, tu.name, result, "voyage")
                                tool_results_block.append({
                                    "type": "tool_result",
                                    "tool_use_id": tu.id,
                                    "content": json.dumps(result),
                                })
                                turn_log["blocks"].append({
                                    "type": "tool_result",
                                    "name": tu.name,
                                    "summary": {"dim": result["dim"], "count": result["count"]},
                                })
                            elif kind == "wait_index":
                                # Off-load the blocking poll to a thread so the
                                # MCP stdio reader and Anthropic SDK stay reactive.
                                result = await asyncio.to_thread(
                                    execute_wait_for_index_ready, tu.input,
                                )
                                is_err = result.get("status") != "ready"
                                render_tool_result(console, tu.name, result, "wait_index", is_error=is_err)
                                tool_results_block.append({
                                    "type": "tool_result",
                                    "tool_use_id": tu.id,
                                    "content": json.dumps(result),
                                    **({"is_error": True} if is_err else {}),
                                })
                                turn_log["blocks"].append({
                                    "type": "tool_result",
                                    "name": tu.name,
                                    "summary": result,
                                })
                            elif kind == "benchmark":
                                # Off-load to a thread: this embeds with Voyage,
                                # substitutes the placeholder, and runs 6 pipelines
                                # via pymongo — synchronous I/O that would otherwise
                                # block the event loop and the MCP stdio reader.
                                result = await asyncio.to_thread(
                                    execute_retrieval_benchmark, tu.input,
                                )
                                is_err = result.get("status") != "ok"
                                render_tool_result(console, tu.name, result, "benchmark", is_error=is_err)
                                # The result includes per-query top-K docs. We
                                # truncate the agent's view to top-3 per side to
                                # save tokens — the agent only needs a couple of
                                # rows to comment on the comparison.
                                trimmed = {
                                    "status": result.get("status"),
                                    "queries_run": result.get("queries_run"),
                                    "top_k": result.get("top_k"),
                                    "results": [
                                        {
                                            "query": r["query"],
                                            "applied_filter": r.get("applied_filter"),
                                            "hybrid_top3": r["hybrid"][:3],
                                            "naive_top3": r["naive"][:3],
                                        }
                                        for r in result.get("results", [])
                                    ],
                                }
                                tool_results_block.append({
                                    "type": "tool_result",
                                    "tool_use_id": tu.id,
                                    "content": json.dumps(trimmed, default=str),
                                    **({"is_error": True} if is_err else {}),
                                })
                                turn_log["blocks"].append({
                                    "type": "tool_result",
                                    "name": tu.name,
                                    "summary": {"queries_run": result.get("queries_run")},
                                })
                            elif kind == "mcp":
                                mcp_result = await mcp_session.call_tool(tu.name, tu.input)
                                text_result = _mcp_result_to_text(mcp_result)
                                is_err = bool(getattr(mcp_result, "isError", False))
                                render_tool_result(console, tu.name, text_result, "mcp", is_error=is_err)
                                tool_results_block.append({
                                    "type": "tool_result",
                                    "tool_use_id": tu.id,
                                    "content": text_result,
                                    **({"is_error": True} if is_err else {}),
                                })
                                turn_log["blocks"].append({
                                    "type": "tool_result",
                                    "name": tu.name,
                                    "is_error": is_err,
                                    "preview": text_result[:300],
                                })
                            else:
                                err = {"error": f"tool {tu.name} not implemented"}
                                tool_results_block.append({
                                    "type": "tool_result",
                                    "tool_use_id": tu.id,
                                    "content": json.dumps(err),
                                    "is_error": True,
                                })
                                turn_log["blocks"].append({
                                    "type": "tool_error",
                                    "name": tu.name,
                                    "error": err,
                                })
                        except Exception as e:
                            err_msg = f"{type(e).__name__}: {e}"
                            render_tool_result(console, tu.name, err_msg, kind, is_error=True)
                            tool_results_block.append({
                                "type": "tool_result",
                                "tool_use_id": tu.id,
                                "content": err_msg,
                                "is_error": True,
                            })
                            turn_log["blocks"].append({
                                "type": "tool_error",
                                "name": tu.name,
                                "error": err_msg,
                            })

                    messages.append({"role": "user", "content": tool_results_block})
                    log["turns"].append(turn_log)
                    continue

                # Unexpected stop reason — break and let the caller inspect.
                log["turns"].append(turn_log)
                break
            else:
                console.print("[red]MAX_TURNS reached without end_turn[/]")

            elapsed = time.time() - t0
            log["finished_at"] = datetime.now(timezone.utc).isoformat()
            log["elapsed_s"] = elapsed
            log["turn_count"] = len(log["turns"])
            # Write log + render footer BEFORE the MCP context exits, because
            # the MCP Python SDK 1.27 leaks a BrokenResourceError during stdio
            # cleanup that we can't fully suppress from inside.
            log_path = write_log(log)
            render_footer(console, log_path, log["turn_count"], log["elapsed_s"])
    return log


def _is_mcp_shutdown_noise(exc: BaseException) -> bool:
    """Known transient errors during MCP stdio cleanup that don't affect the run."""
    from anyio import BrokenResourceError, ClosedResourceError, EndOfStream

    noise = (BrokenResourceError, ClosedResourceError, EndOfStream, asyncio.CancelledError)
    if isinstance(exc, noise):
        return True
    if isinstance(exc, BaseExceptionGroup):
        return all(_is_mcp_shutdown_noise(e) for e in exc.exceptions)
    return False


def run_agent(user_prompt: str, session_id: str, console: Any) -> dict[str, Any] | None:
    """Synchronous wrapper around the async loop.

    Swallows known cleanup noise from the MCP Python SDK so the demo exits
    cleanly even when stdio teardown races the subprocess exit. The log and
    footer have already been written from inside `_run_agent_async` by the
    time any teardown noise fires.
    """
    try:
        return asyncio.run(_run_agent_async(user_prompt, session_id, console))
    except BaseException as e:
        if _is_mcp_shutdown_noise(e):
            return None
        raise


def write_log(log: dict[str, Any]) -> Path:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    path = LOGS_DIR / f"demo_run_{log['session_id']}_{ts}.json"
    path.write_text(json.dumps(log, indent=2, ensure_ascii=False, default=str))
    return path


# ---------- Main ----------
def main() -> int:
    parser = argparse.ArgumentParser(description="Run the MongoDB.local demo agent (skeleton).")
    parser.add_argument("--prompt", help="Inline prompt (overrides --prompt-file and --smoke).")
    parser.add_argument(
        "--prompt-file",
        default=str(_PROJECT_ROOT / "prompts" / "demo_prompt_es.txt"),
        help="Path to the user prompt (default: prompts/demo_prompt_es.txt).",
    )
    parser.add_argument("--smoke", action="store_true", help="Use a built-in skeleton smoke prompt.")
    parser.add_argument(
        "--session",
        default=datetime.now(timezone.utc).strftime("session_%Y%m%dT%H%M%S"),
        help="Session id used for logs and (later) chat memory.",
    )
    args = parser.parse_args()

    if args.smoke:
        prompt = (
            "Saluda en una sola oración. Luego, usa la herramienta voyage_embed para "
            "embeber estos dos textos como queries:\n"
            "  1) 'algo cómodo para trabajar desde casa por menos de 200 dólares'\n"
            "  2) 'auriculares deportivos resistentes al agua'\n"
            "Reporta dim y count de cada uno. Una sola línea de cierre con lo que aprendiste."
        )
    elif args.prompt:
        prompt = args.prompt
    else:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8")

    console = make_console()
    run_agent(prompt, args.session, console)
    # Log file + footer are written from inside _run_agent_async to ensure
    # they survive any MCP stdio teardown noise.
    return 0


if __name__ == "__main__":
    sys.exit(main())
