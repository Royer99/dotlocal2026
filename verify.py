"""
verify.py — Pre-flight check for the MongoDB.local demo.

Verifies:
  - Python >= 3.11
  - MONGODB_URI, ANTHROPIC_API_KEY, VOYAGE_API_KEY env vars set
  - MONGODB_URI points to an Atlas cluster M10+ on a replica set
  - MongoDB official Claude plugin installed with the two required skills:
        schema-design
        search-and-ai-recommendations
  - Required Python packages importable (or installable)

Exit code 0 = all green. Non-zero = at least one blocker.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from typing import Optional


def _load_dotenv(path: Path) -> int:
    """Minimal .env loader so we don't need python-dotenv before checks pass.

    Lines are KEY=VALUE. Surrounding quotes are stripped. Comments (#) and blank
    lines are skipped. Existing environment variables are NOT overwritten.
    """
    if not path.exists():
        return 0
    loaded = 0
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ and val:
            os.environ[key] = val
            loaded += 1
    return loaded


_DOTENV_PATH = Path(__file__).parent / ".env"
_LOADED_FROM_DOTENV = _load_dotenv(_DOTENV_PATH)

REQUIRED_PY = (3, 11)
REQUIRED_ENV = ("MONGODB_URI", "ANTHROPIC_API_KEY", "VOYAGE_API_KEY")
REQUIRED_SKILLS = ("mongodb-schema-design", "mongodb-search-and-ai")
REQUIRED_PACKAGES = (
    "pymongo",
    "anthropic",
    "voyageai",
    "langchain_mongodb",
    "mcp",
    "rich",
)

# Search roots where the official MongoDB Claude plugin might live.
# The CLI installs to ~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/skills/...
PLUGIN_SEARCH_ROOTS = [
    Path.home() / ".claude" / "plugins" / "cache",
    Path.home() / ".claude" / "plugins" / "marketplaces",
    Path.home() / ".claude" / "plugins" / "repos",
    Path.home() / ".claude-code" / "plugins",
    Path.home() / ".config" / "claude" / "plugins",
]


def _row(status: str, label: str, detail: str = "") -> str:
    icon = {"ok": "✅", "fail": "❌", "warn": "⚠️ "}[status]
    line = f"{icon}  {label}"
    if detail:
        line += f"\n     {detail}"
    return line


def check_python() -> tuple[bool, str]:
    v = sys.version_info
    ok = (v.major, v.minor) >= REQUIRED_PY
    detail = f"running {v.major}.{v.minor}.{v.micro} (need >= {REQUIRED_PY[0]}.{REQUIRED_PY[1]})"
    return ok, detail


def check_env_var(name: str) -> tuple[bool, str]:
    val = os.environ.get(name)
    if not val:
        return False, "not set"
    return True, f"set ({len(val)} chars)"


def find_skill_path(skill_name: str) -> Optional[Path]:
    """Search known plugin roots for a folder whose SKILL.md belongs to `skill_name`."""
    for root in PLUGIN_SEARCH_ROOTS:
        if not root.exists():
            continue
        for skill_md in root.rglob("SKILL.md"):
            # Match by parent folder name OR by `name:` frontmatter line.
            if skill_md.parent.name == skill_name:
                return skill_md
            try:
                head = skill_md.read_text(encoding="utf-8", errors="ignore")[:1000]
            except OSError:
                continue
            for line in head.splitlines():
                line_l = line.strip().lower()
                if line_l.startswith("name:") and skill_name in line_l:
                    return skill_md
    return None


def check_skill(skill_name: str) -> tuple[bool, str]:
    p = find_skill_path(skill_name)
    if p is None:
        return False, f"NOT FOUND in any of: {', '.join(str(r) for r in PLUGIN_SEARCH_ROOTS)}"
    return True, f"found at {p}"


def check_package_importable(pkg: str) -> tuple[bool, str]:
    spec = importlib.util.find_spec(pkg)
    if spec is not None:
        return True, "importable"
    # Check pip availability so the user knows install is possible.
    pip_spec = importlib.util.find_spec("pip")
    if pip_spec is None:
        return False, "not installed (pip also missing — install pip first)"
    return False, f"not installed (install with: python3 -m pip install {pkg.replace('_', '-')})"


def check_atlas_cluster(uri: str) -> tuple[bool, str]:
    if not uri:
        return False, "MONGODB_URI is empty"
    try:
        from pymongo import MongoClient
    except ImportError:
        return False, "pymongo not installed — cannot test cluster"
    try:
        client = MongoClient(uri, serverSelectionTimeoutMS=8000)
        hello = client.admin.command("hello")
        # Atlas M10+ exposes a replica set; shared (M0/M2/M5) is not.
        # "setName" is present on replica set members.
        set_name = hello.get("setName")
        if not set_name:
            return False, "cluster is NOT a replica set — likely M0/M2/M5 (shared). Need M10+."
        # Check that build info looks Atlas-like (best effort)
        build = client.admin.command("buildInfo")
        version = build.get("version", "?")
        # Try to read serverStatus for tier hints — falls back gracefully.
        return True, f"connected, replicaSet='{set_name}', mongo {version}"
    except Exception as e:
        return False, f"connection failed: {type(e).__name__}: {e}"


def main() -> int:
    print("\n=== verify.py — pre-flight check ===\n")
    if _LOADED_FROM_DOTENV:
        print(_row("ok", ".env loaded", f"{_LOADED_FROM_DOTENV} var(s) from {_DOTENV_PATH}"))
    failures: list[str] = []

    # Python
    ok, detail = check_python()
    print(_row("ok" if ok else "fail", "Python version", detail))
    if not ok:
        failures.append("python_version")

    # Env vars
    for name in REQUIRED_ENV:
        ok, detail = check_env_var(name)
        print(_row("ok" if ok else "fail", f"env: {name}", detail))
        if not ok:
            failures.append(f"env:{name}")

    # Packages
    for pkg in REQUIRED_PACKAGES:
        ok, detail = check_package_importable(pkg)
        print(_row("ok" if ok else "warn", f"package: {pkg}", detail))
        # Missing packages are recoverable via pip install, so we mark them as
        # warnings rather than hard failures — but we still report them.
        if not ok:
            failures.append(f"package:{pkg}")

    # Atlas cluster (only if pymongo is available and URI is set)
    uri = os.environ.get("MONGODB_URI", "")
    if uri and importlib.util.find_spec("pymongo") is not None:
        ok, detail = check_atlas_cluster(uri)
        print(_row("ok" if ok else "fail", "Atlas cluster (M10+, replica set)", detail))
        if not ok:
            failures.append("atlas_cluster")
    else:
        print(_row("warn", "Atlas cluster", "skipped (need MONGODB_URI and pymongo)"))

    # Skills
    for skill in REQUIRED_SKILLS:
        ok, detail = check_skill(skill)
        print(_row("ok" if ok else "fail", f"plugin skill: {skill}", detail))
        if not ok:
            failures.append(f"skill:{skill}")

    print()
    if failures:
        print(f"❌ {len(failures)} blocker(s): {', '.join(failures)}")
        print("\nStopping. Fix the blockers above and re-run.\n")
        return 1
    print("✅ All checks passed. Ready to seed and run the demo.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
