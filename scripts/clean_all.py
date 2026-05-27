"""DANGER: drop the entire demo and memory databases.

This deletes the 10,000 products with embeddings — re-running `make seed`
would take 3-5 minutes and burn Voyage credit. Only use when you want to
start completely from scratch.

Requires the env var ALLOW_CLEAN_ALL=yes to actually run.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient


def main() -> int:
    if os.environ.get("ALLOW_CLEAN_ALL") != "yes":
        print(
            "REFUSING TO RUN — set ALLOW_CLEAN_ALL=yes to confirm.\n"
            "This drops:\n"
            "  - local2026_demo.products (10,000 docs with embeddings)\n"
            "  - local2026_demo.products_smoke\n"
            "  - agent_memory.demo_sessions\n"
            "  - agent_memory.design_decisions\n"
            "Re-seeding takes 3-5 minutes and uses Voyage API credits.",
            file=sys.stderr,
        )
        return 1

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    uri = os.environ.get("MONGODB_URI")
    if not uri:
        print("ERROR: MONGODB_URI not set", file=sys.stderr)
        return 1

    client = MongoClient(uri)
    try:
        client.drop_database("local2026_demo")
        client.drop_database("agent_memory")
        print("dropped: local2026_demo, agent_memory")
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
