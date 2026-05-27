"""Drop the agent's search/vector indexes on products. Preserves embeddings.

Used by `make reset` to put the cluster back to "the seeder just finished" state
so a fresh rehearsal can run end-to-end. Re-creating the 10k Voyage embeddings
would take 3-5 minutes and burn API credit; we never want to do that between
rehearsals.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient


def main() -> int:
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    uri = os.environ.get("MONGODB_URI")
    if not uri:
        print("ERROR: MONGODB_URI not set", file=sys.stderr)
        return 1

    client = MongoClient(uri)
    try:
        products = client["local2026_demo"]["products"]
        dropped: list[str] = []
        for ix in list(products.list_search_indexes()):
            name = ix["name"]
            products.drop_search_index(name)
            dropped.append(name)
        # Also drop the design_decisions collection — fresh state for each rehearsal.
        agent_mem = client["agent_memory"]
        if "design_decisions" in agent_mem.list_collection_names():
            agent_mem.drop_collection("design_decisions")
            dropped.append("agent_memory.design_decisions (collection)")
        if dropped:
            for d in dropped:
                print(f"  dropped: {d}")
        else:
            print("  nothing to drop (already clean)")
        print("reset ok — embeddings on `products.embedding` preserved.")
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
