"""Clear agent memory: chat history + design decisions.

Drops the entire `agent_memory.demo_sessions` and `agent_memory.design_decisions`
collections. Use between rehearsals when you want the agent to start blank.

To clear only ONE session, use scripts/reset_session.py instead.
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
        agent_mem = client["agent_memory"]
        existing = agent_mem.list_collection_names()
        for name in ("demo_sessions", "design_decisions"):
            if name in existing:
                agent_mem.drop_collection(name)
                print(f"  dropped: agent_memory.{name}")
            else:
                print(f"  skip:    agent_memory.{name} (not present)")
        print("memory reset ok.")
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
