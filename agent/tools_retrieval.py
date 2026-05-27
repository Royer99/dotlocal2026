"""
tools_retrieval.py — One high-level tool that runs the comparative retrieval
benchmark for the demo. Keeps the agent from having to inline 1024-float
vectors in 6 separate $vectorSearch tool calls (~60K output tokens). The
agent instead emits a pipeline TEMPLATE with the literal string
'QUERY_VECTOR_PLACEHOLDER' where the embedding goes; this Python executor
substitutes the actual embedding per query and runs both pipelines.
"""

from __future__ import annotations

import copy
import json
import os
from typing import Any


QUERY_VECTOR_PLACEHOLDER = "QUERY_VECTOR_PLACEHOLDER"

RETRIEVAL_BENCHMARK_TOOL = {
    "name": "run_retrieval_benchmark",
    "description": (
        "Run the comparative retrieval benchmark for this demo. Takes 3 query "
        "texts and TWO pipeline templates (your hybrid design + a naive vector-only "
        "baseline). This tool: (1) embeds each query with Voyage voyage-3 using "
        "input_type='query'; (2) substitutes the embedding into each template "
        f"wherever the literal string '{QUERY_VECTOR_PLACEHOLDER}' appears; "
        "(3) runs both pipelines against `database.collection` via pymongo. "
        "Returns paired top-K results.\n\n"
        "Why use this instead of N separate `aggregate` tool calls: each $vectorSearch "
        "must inline a 1024-float queryVector (~1.75K tokens of output). Six separate "
        "calls would cost ~60K output tokens and 10+ minutes of LLM emission. This tool "
        "lets you emit ONE small template (~500 tokens) and have the Python side do "
        "the substitution and execution. The demo narrative is preserved because the "
        "returned panel still shows the actual queries, pipelines used, and ranked "
        "results from MongoDB.\n\n"
        "Template requirements:\n"
        f"- Use the literal string '{QUERY_VECTOR_PLACEHOLDER}' anywhere the embedding "
        "  should appear (typically the value of `queryVector` in `$vectorSearch`).\n"
        "- The substitution is a string replace on the JSON serialization, so the "
        "  placeholder must appear as a JSON string literal (not as a key).\n"
        "- Per-query filter overrides: pass `filters_by_query` as an array of objects; "
        "  each gets merged into the FIRST `$vectorSearch.filter` clause of the hybrid "
        "  template for that query (use this to apply different categories/price caps "
        "  per query).\n"
        "- The naive template is the same for all queries (no per-query overrides)."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "database": {"type": "string"},
            "collection": {"type": "string"},
            "queries": {
                "type": "array",
                "items": {"type": "string"},
                "description": "3 query texts. Use the demo's required queries.",
            },
            "hybrid_pipeline_template": {
                "type": "array",
                "description": (
                    "Your hybrid design as an aggregation pipeline JSON array. "
                    f"Use '{QUERY_VECTOR_PLACEHOLDER}' for the embedding."
                ),
                "items": {"type": "object"},
            },
            "naive_pipeline_template": {
                "type": "array",
                "description": "Naive $vectorSearch-only pipeline. Same placeholder rule.",
                "items": {"type": "object"},
            },
            "filters_by_query": {
                "type": "array",
                "description": (
                    "Optional. Per-query filter objects (length must equal queries). "
                    "Each is merged into the FIRST $vectorSearch.filter clause of the "
                    "hybrid template for that query."
                ),
                "items": {"type": "object"},
            },
            "top_k": {"type": "integer", "default": 5},
        },
        "required": ["database", "collection", "queries", "hybrid_pipeline_template", "naive_pipeline_template"],
    },
}


def _substitute_placeholder(pipeline: list[dict], embedding: list[float]) -> list[dict]:
    """Replace the JSON-string placeholder with the actual embedding array."""
    s = json.dumps(pipeline)
    s = s.replace(f'"{QUERY_VECTOR_PLACEHOLDER}"', json.dumps(embedding))
    return json.loads(s)


def _apply_per_query_filter(
    pipeline: list[dict],
    qfilter: dict[str, Any] | None,
) -> list[dict]:
    """Merge per-query filter into the first $vectorSearch.filter clause."""
    if not qfilter:
        return pipeline
    pipeline = copy.deepcopy(pipeline)
    for stage in pipeline:
        if "$vectorSearch" in stage:
            existing = stage["$vectorSearch"].setdefault("filter", {})
            # Merge dicts; per-query keys win.
            for k, v in qfilter.items():
                existing[k] = v
            return pipeline
    return pipeline


def _clean_doc(d: dict[str, Any]) -> dict[str, Any]:
    """Strip the 1024-float embedding before returning to the agent."""
    out = {}
    for k, v in d.items():
        if k == "embedding":
            continue
        if k == "_id":
            out[k] = str(v)
        else:
            out[k] = v
    return out


def execute_retrieval_benchmark(tool_input: dict[str, Any]) -> dict[str, Any]:
    """Embed queries with Voyage, substitute into templates, run, return paired results."""
    from pymongo import MongoClient

    from tools_voyage import embed  # local helper

    db_name = tool_input["database"]
    coll_name = tool_input["collection"]
    queries = tool_input["queries"]
    hybrid_template = tool_input["hybrid_pipeline_template"]
    naive_template = tool_input["naive_pipeline_template"]
    filters_by_query = tool_input.get("filters_by_query") or [None] * len(queries)
    top_k = int(tool_input.get("top_k", 5))

    if len(filters_by_query) < len(queries):
        filters_by_query = list(filters_by_query) + [None] * (len(queries) - len(filters_by_query))

    embeddings = embed(queries, input_type="query")

    client = MongoClient(os.environ["MONGODB_URI"])
    try:
        coll = client[db_name][coll_name]
        results: list[dict[str, Any]] = []
        for q, emb, qf in zip(queries, embeddings, filters_by_query, strict=False):
            h_pipeline = _apply_per_query_filter(
                _substitute_placeholder(hybrid_template, emb),
                qf,
            )
            n_pipeline = _substitute_placeholder(naive_template, emb)
            hybrid_docs = [_clean_doc(d) for d in coll.aggregate(h_pipeline)][:top_k]
            naive_docs = [_clean_doc(d) for d in coll.aggregate(n_pipeline)][:top_k]
            results.append({
                "query": q,
                "applied_filter": qf,
                "hybrid": hybrid_docs,
                "naive": naive_docs,
            })
        return {
            "status": "ok",
            "queries_run": len(queries),
            "voyage_input_type_used": "query",
            "top_k": top_k,
            "results": results,
        }
    except Exception as e:
        return {
            "status": "error",
            "error": f"{type(e).__name__}: {e}",
            "queries_run": 0,
        }
    finally:
        client.close()
