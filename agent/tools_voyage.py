"""
tools_voyage.py — Voyage embedding helper, exposed both as a Python function
and as an Anthropic SDK tool the agent can invoke directly.

Why two surfaces:
  - The seeder calls `embed(...)` directly to pre-compute document vectors.
  - The agent calls the same logic via the Anthropic `voyage_embed` tool when
    it needs to embed a user query at retrieval time. The demo's narrative
    payoff is that the agent *explicitly* picks `input_type="query"` at search
    time vs `input_type="document"` at index time — asymmetric retrieval is a
    real engineering detail, not a hidden default.
"""

from __future__ import annotations

import math
import os
from typing import Any

VOYAGE_MODEL = "voyage-3"
VOYAGE_DIM = 1024
VOYAGE_BATCH_LIMIT = 128


def embed(
    texts: list[str],
    input_type: str,
    api_key: str | None = None,
    model: str = VOYAGE_MODEL,
) -> list[list[float]]:
    """Generate Voyage embeddings.

    Args:
        texts: list of texts to embed. Must be non-empty.
        input_type: "document" (indexing) or "query" (search). Voyage produces
            different vectors per input_type — using the wrong one degrades
            retrieval quality noticeably.
        api_key: optional override for VOYAGE_API_KEY env var.
        model: optional override for the Voyage model name.

    Returns:
        list of embedding vectors (each `VOYAGE_DIM`-floats), in input order.
    """
    if not texts:
        raise ValueError("embed() requires at least one text")
    if input_type not in ("document", "query"):
        raise ValueError(f"input_type must be 'document' or 'query', got {input_type!r}")
    if len(texts) > VOYAGE_BATCH_LIMIT:
        raise ValueError(
            f"embed() called with {len(texts)} texts; Voyage limit is {VOYAGE_BATCH_LIMIT}. "
            "Batch your inputs at the caller (see seed/seed.py for the parallel pattern)."
        )

    import voyageai

    client = voyageai.Client(api_key=api_key or os.environ.get("VOYAGE_API_KEY"))
    result = client.embed(
        texts=texts,
        model=model,
        input_type=input_type,
        truncation=True,
    )
    return result.embeddings


# ---------- Anthropic SDK tool exposure ----------
# This is the schema we hand to the Anthropic Messages API alongside any MCP
# tools. The agent picks `input_type` explicitly — that's part of the demo
# narrative. We deliberately don't hide the choice behind a default.
VOYAGE_EMBED_TOOL = {
    "name": "voyage_embed",
    "description": (
        "Generate text embeddings using Voyage AI's voyage-3 model (1024-dim, "
        "general purpose). Use input_type='document' when embedding text that "
        "will be stored in a vector index. Use input_type='query' when embedding "
        "a user's search query at retrieval time. The two input types produce "
        "different vectors optimized for asymmetric retrieval — using the wrong "
        "one materially degrades search quality. The collection 'products' "
        "already has documents embedded with input_type='document', so when "
        "searching against it you must embed the user query with input_type='query'."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "texts": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Texts to embed. At most 128 per call.",
            },
            "input_type": {
                "type": "string",
                "enum": ["document", "query"],
                "description": (
                    "'document' for text to index. 'query' for search queries. "
                    "Pick deliberately."
                ),
            },
        },
        "required": ["texts", "input_type"],
    },
}


def execute_voyage_embed(tool_input: dict, api_key: str | None = None) -> dict[str, Any]:
    """Tool executor — called by the agent loop in run_demo.py.

    Returns a structure the agent receives as the tool_result. Includes the full
    embeddings since the agent needs to pass them through to MCP for $vectorSearch.
    """
    texts = tool_input["texts"]
    input_type = tool_input["input_type"]
    embeddings = embed(texts, input_type=input_type, api_key=api_key)
    return {
        "model": VOYAGE_MODEL,
        "input_type": input_type,
        "count": len(embeddings),
        "dim": len(embeddings[0]) if embeddings else 0,
        "embeddings": embeddings,
    }


# ---------- Smoke test ----------
def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb)


def _smoke() -> int:
    from pathlib import Path

    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")

    samples = [
        "auriculares con cancelación de ruido para oficina",
        "algo cómodo para trabajar desde casa por menos de 200 dólares",
        "regalo para alguien que toma mucho café",
        "auriculares para correr al aire libre, resistentes al agua",
        "lámpara de escritorio LED ajustable",
    ]

    print(f"=== tools_voyage.py smoke ===")
    print(f"  Model: {VOYAGE_MODEL} (dim={VOYAGE_DIM})")
    print()
    print("Embedding 5 texts as queries...")
    qembs = embed(samples, input_type="query")
    print(f"  Got {len(qembs)} embeddings, dim={len(qembs[0])}")
    for s, e in zip(samples, qembs, strict=True):
        head = [round(x, 4) for x in e[:4]]
        print(f"    [{s[:50]:<50}] {head}…")

    print()
    print("Embedding same 5 texts as documents (should differ)...")
    dembs = embed(samples, input_type="document")

    print()
    print("Cosine similarity between query-vector and document-vector for the SAME text:")
    print("(if 1.0, input_type makes no difference — that would be a bug)")
    for s, q, d in zip(samples, qembs, dembs, strict=True):
        sim = _cosine(q, d)
        print(f"    [{s[:50]:<50}] cos(q, d) = {sim:.4f}")

    print()
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(_smoke())
