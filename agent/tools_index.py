"""
tools_index.py — Native tool that waits until an Atlas Search/Vector Search
index is queryable. Removes the temptation to poll `collection-indexes` from
the agent side, which burns turns and tokens.

Exposed as a regular Anthropic tool. The Python implementation uses pymongo
directly because the MCP server doesn't currently expose a synchronous
"wait-for-ready" primitive.
"""

from __future__ import annotations

import os
import time
from typing import Any


WAIT_FOR_INDEX_READY_TOOL = {
    "name": "wait_for_index_ready",
    "description": (
        "Poll Atlas until a named search index becomes queryable (status READY). "
        "Use this AFTER you create a search index or a vector search index via the "
        "MCP tools `create-collection-search-index` or `create-collection-vector-search-index` — "
        "those calls return immediately but the index build is asynchronous (typically "
        "20-90 seconds on a 10K-doc collection). Calling `$search` or `$vectorSearch` "
        "against a non-ready index returns errors or empty results. This tool blocks "
        "until the index is queryable or the timeout fires. "
        "IMPORTANT: use this tool ONCE per index. Do NOT poll `collection-indexes` "
        "manually in a loop — that wastes tokens and turns. One call here gives you a "
        "deterministic ready signal."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "database": {"type": "string", "description": "Database name."},
            "collection": {"type": "string", "description": "Collection name."},
            "index_name": {"type": "string", "description": "Name of the search/vector index."},
            "timeout_s": {
                "type": "integer",
                "default": 120,
                "description": "Max seconds to wait. Default 120.",
            },
        },
        "required": ["database", "collection", "index_name"],
    },
}


def execute_wait_for_index_ready(
    tool_input: dict[str, Any],
    uri: str | None = None,
) -> dict[str, Any]:
    """Block until the named index is queryable or timeout.

    Returns a dict suitable as the Anthropic tool_result content:
        - status: "ready" | "timeout" | "not_found" | "error"
        - elapsed_s, final_status, status_history (when applicable)
    """
    from pymongo import MongoClient

    db_name = tool_input["database"]
    coll_name = tool_input["collection"]
    index_name = tool_input["index_name"]
    timeout_s = int(tool_input.get("timeout_s", 120))
    poll_interval_s = 3.0

    conn_uri = uri or os.environ.get("MONGODB_URI")
    if not conn_uri:
        return {"status": "error", "error": "MONGODB_URI not set"}

    client = MongoClient(conn_uri)
    try:
        coll = client[db_name][coll_name]
        t0 = time.time()
        status_history: list[str] = []
        while True:
            elapsed = time.time() - t0
            try:
                found = False
                for ix in coll.list_search_indexes():
                    if ix.get("name") != index_name:
                        continue
                    found = True
                    status = ix.get("status", "unknown")
                    if not status_history or status_history[-1] != status:
                        status_history.append(status)
                    queryable = bool(ix.get("queryable"))
                    if queryable:
                        return {
                            "status": "ready",
                            "elapsed_s": round(elapsed, 1),
                            "final_status": status,
                            "status_history": status_history,
                            "index_name": index_name,
                        }
                    break
                if not found:
                    # Index doesn't exist yet — give a short grace period.
                    if elapsed > 15:
                        return {
                            "status": "not_found",
                            "elapsed_s": round(elapsed, 1),
                            "error": f"Index '{index_name}' not found on {db_name}.{coll_name} after {elapsed:.1f}s",
                        }
            except Exception as e:
                if elapsed > timeout_s / 2:
                    return {
                        "status": "error",
                        "elapsed_s": round(elapsed, 1),
                        "error": f"{type(e).__name__}: {e}",
                    }
            if elapsed >= timeout_s:
                return {
                    "status": "timeout",
                    "elapsed_s": round(elapsed, 1),
                    "status_history": status_history,
                    "error": (
                        f"Index '{index_name}' did not become queryable within {timeout_s}s. "
                        f"Last seen status: {status_history[-1] if status_history else 'unknown'}."
                    ),
                }
            time.sleep(poll_interval_s)
    finally:
        client.close()


def _smoke() -> int:
    """Smoke test: create a dummy search index, wait for it, drop it."""
    from pathlib import Path

    from dotenv import load_dotenv
    from pymongo import MongoClient
    from pymongo.operations import SearchIndexModel

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    client = MongoClient(os.environ["MONGODB_URI"])
    coll = client["local2026_demo"]["products"]

    model = SearchIndexModel(
        definition={"mappings": {"dynamic": False, "fields": {"name": {"type": "string"}}}},
        name="smoke_test_index",
    )
    print("Creating smoke_test_index…")
    coll.create_search_index(model=model)
    print("Calling wait_for_index_ready…")
    t0 = time.time()
    result = execute_wait_for_index_ready({
        "database": "local2026_demo",
        "collection": "products",
        "index_name": "smoke_test_index",
        "timeout_s": 180,
    })
    print(f"Elapsed: {time.time() - t0:.1f}s")
    print(f"Result: {result}")
    print("Dropping smoke_test_index…")
    coll.drop_search_index("smoke_test_index")
    client.close()
    return 0 if result.get("status") == "ready" else 1


if __name__ == "__main__":
    import sys

    sys.exit(_smoke())
