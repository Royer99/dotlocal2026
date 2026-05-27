"""Clear memory + design decisions for ONE session id.

Use before re-running with the same session id when you want a clean start
without nuking history from other rehearsals.

Usage:
    python scripts/reset_session.py <session_id>
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python scripts/reset_session.py <session_id>", file=sys.stderr)
        return 2
    session_id = sys.argv[1]

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    uri = os.environ.get("MONGODB_URI")
    if not uri:
        print("ERROR: MONGODB_URI not set", file=sys.stderr)
        return 1

    client = MongoClient(uri)
    try:
        agent_mem = client["agent_memory"]
        n_msgs = agent_mem["demo_sessions"].delete_many({"SessionId": session_id}).deleted_count
        n_dec = 0
        if "design_decisions" in agent_mem.list_collection_names():
            n_dec = agent_mem["design_decisions"].delete_many({"session_id": session_id}).deleted_count
        print(f"  session '{session_id}': {n_msgs} chat messages + {n_dec} decisions cleared")
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
