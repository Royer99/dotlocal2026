"""
seed.py — Populate the retail catalog used by the MongoDB.local demo.

Generates ~10,000 products with realistic Spanish descriptions and pre-computed
Voyage `voyage-3` embeddings (1024 dim, input_type="document"). Idempotent: if
the target collection already has the full count with embeddings, exits early.

CLI:
    python seed/seed.py                     # full 10,000 run, skip if already done
    python seed/seed.py --smoke             # 100 docs to products_smoke (separate)
    python seed/seed.py --count 500         # custom count to products
    python seed/seed.py --force             # wipe products + re-seed + re-embed
    python seed/seed.py --no-embed          # skip Voyage step (no embeddings)

Stops only on real failures (bad URI, no Voyage credit). Otherwise reports and
moves on, so a smoke test gives you signal in under a minute.
"""

from __future__ import annotations

import argparse
import math
import os
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Load .env from project root so the script works regardless of cwd.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT / "seed"))

from dotenv import load_dotenv

load_dotenv(_PROJECT_ROOT / ".env")

from data_pools import (
    BRANDS,
    CATEGORIES,
    CATEGORY_FEATURES,
    GENERIC_CLOSERS,
    GENERIC_OPENINGS,
    NAME_ADJECTIVES,
    USE_CASES,
)

# ---------- Config ----------
DB_NAME = "local2026_demo"
COLLECTION_NAME = "products"
SMOKE_COLLECTION_NAME = "products_smoke"
DEFAULT_COUNT = 10_000
SEED = 42

VOYAGE_MODEL = "voyage-3"
VOYAGE_DIM = 1024
VOYAGE_BATCH_SIZE = 128
VOYAGE_PARALLEL_WORKERS = 4


# ---------- Description generator ----------
def _generate_description(category: str, rng: random.Random) -> str:
    """Compose 80-150 words of Spanish prose from category-aware fragments.

    Picks sections from different pools and joins them. Each product gets a
    different combination, which gives vector search enough signal to be a
    fair competitor.
    """
    parts: list[str] = []

    if rng.random() < 0.85:
        parts.append(rng.choice(GENERIC_OPENINGS))

    feats = list(CATEGORY_FEATURES.get(category, []))
    rng.shuffle(feats)
    take_feats = 2 if rng.random() < 0.4 else 3
    parts.extend(feats[:take_feats])

    # Use-case themes per category. Off-theme weights are 0 so a pet hygiene
    # product never gets framed as work-from-home gear. "everyday" is the safe
    # fallback that fits anywhere.
    theme_weights_by_category = {
        "Oficina":              {"wfh": 6, "everyday": 2},
        "Computación":          {"wfh": 6, "everyday": 2},
        "Iluminación":          {"wfh": 4, "everyday": 3},
        "Hogar":                {"wfh": 3, "everyday": 4},
        "Hogar inteligente":    {"wfh": 3, "everyday": 4, "gift": 1},
        "Audio":                {"sport": 4, "wfh": 2, "everyday": 3, "gift": 1},
        "Deportes y outdoor":   {"sport": 6, "everyday": 2},
        "Cocina":               {"coffee": 6, "gift": 2, "everyday": 2},
        "Belleza":              {"gift": 5, "everyday": 3},
        "Niños y bebés":        {"gift": 5, "everyday": 3},
        "Mascotas":             {"gift": 3, "everyday": 5},
        "Cuidado personal":     {"gift": 3, "everyday": 4, "sport": 1},
        "Gaming":               {"everyday": 4, "wfh": 2},
        "Moda":                 {"everyday": 4, "gift": 3},
        "Libros y papelería":   {"gift": 4, "everyday": 4, "wfh": 1},
    }
    weights = theme_weights_by_category.get(category, {"everyday": 1})
    theme = rng.choices(list(weights.keys()), weights=list(weights.values()), k=1)[0]
    if rng.random() < 0.75:
        parts.append(rng.choice(USE_CASES[theme]))

    # Second use-case sometimes — but only from themes valid for this category.
    if rng.random() < 0.35 and len(weights) > 1:
        other_themes = [t for t in weights if t != theme]
        if other_themes:
            second = rng.choices(
                other_themes,
                weights=[weights[t] for t in other_themes],
                k=1,
            )[0]
            parts.append(rng.choice(USE_CASES[second]))

    if rng.random() < 0.7:
        parts.append(rng.choice(GENERIC_CLOSERS))

    # Shuffle the middle section so opening tends to stay first, closer last,
    # but interior order varies — this makes the prose less template-y.
    if len(parts) > 3:
        head, middle, tail = parts[0], parts[1:-1], parts[-1]
        rng.shuffle(middle)
        parts = [head, *middle, tail]

    desc = " ".join(parts)

    # Clamp to ~80-150 words by truncating to whole sentences if too long.
    words = desc.split()
    if len(words) > 150:
        desc = " ".join(words[:140])
        # Backtrack to the previous sentence-terminator if possible.
        for term in [".", "!", "?"]:
            idx = desc.rfind(term)
            if idx > 0 and idx > len(desc) * 0.5:
                desc = desc[: idx + 1]
                break
    return desc


def _generate_name(category: str, subcategory: str, brand: str, rng: random.Random) -> str:
    """Short product name. Brand · subcategory · optional qualifier."""
    parts = [brand, subcategory.lower()]
    if rng.random() < 0.5:
        parts.append(rng.choice(NAME_ADJECTIVES))
    # Add a model suffix on some products.
    if rng.random() < 0.35:
        suffix = rng.choice(["Mk2", "v2", "Studio", "Edition", "Pro", "Core", "X1", "S3"])
        parts.append(suffix)
    return " ".join(parts).title()


def _lognormal_price(rng: random.Random) -> float:
    """Log-normal distribution clamped to [10, 2000]."""
    # mean log ~ 4.0, sigma ~ 0.8 → mode ~ $30, tail to ~$1500
    raw = math.exp(rng.gauss(4.0, 0.8))
    return round(min(max(raw, 10.0), 2000.0), 2)


def _release_date(rng: random.Random) -> datetime:
    """Skewed toward recent: 40% in last year, 30% in year 2, 30% in year 3."""
    now = datetime.now(timezone.utc)
    bucket = rng.random()
    if bucket < 0.40:
        days = rng.randint(0, 365)
    elif bucket < 0.70:
        days = rng.randint(365, 730)
    else:
        days = rng.randint(730, 1095)
    return now - timedelta(days=days)


def _generate_product(rng: random.Random) -> dict[str, Any]:
    category = rng.choice(list(CATEGORIES.keys()))
    subcategory = rng.choice(CATEGORIES[category])
    brand = rng.choice(BRANDS)
    return {
        "name": _generate_name(category, subcategory, brand, rng),
        "description": _generate_description(category, rng),
        "category": category,
        "subcategory": subcategory,
        "brand": brand,
        "price": _lognormal_price(rng),
        "released_at": _release_date(rng),
        "inventory": rng.randint(0, 500),
    }


# ---------- Voyage embedding ----------
def _embed_batch(client: Any, texts: list[str], retries: int = 5) -> list[list[float]]:
    """Embed one batch with bounded exponential backoff on transient errors."""
    delay = 1.0
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            result = client.embed(
                texts=texts,
                model=VOYAGE_MODEL,
                input_type="document",
                truncation=True,
            )
            return result.embeddings
        except Exception as e:
            last_err = e
            # Voyage rate limits surface as transient HTTP errors; back off.
            time.sleep(delay)
            delay *= 2
    raise RuntimeError(f"Embedding batch failed after {retries} retries: {last_err}")


def _embed_all(texts: list[str], voyage_api_key: str) -> list[list[float]]:
    """Embed `texts` in parallel batches. Returns embeddings in the same order."""
    import voyageai

    client = voyageai.Client(api_key=voyage_api_key)
    batches: list[tuple[int, list[str]]] = []
    for start in range(0, len(texts), VOYAGE_BATCH_SIZE):
        batches.append((start, texts[start : start + VOYAGE_BATCH_SIZE]))

    embeddings: list[list[float] | None] = [None] * len(texts)
    from tqdm import tqdm

    with ThreadPoolExecutor(max_workers=VOYAGE_PARALLEL_WORKERS) as pool:
        futures = {
            pool.submit(_embed_batch, client, batch): start for start, batch in batches
        }
        for fut in tqdm(as_completed(futures), total=len(futures), desc="Voyage embeddings", unit="batch"):
            start = futures[fut]
            batch_embs = fut.result()
            for i, emb in enumerate(batch_embs):
                embeddings[start + i] = emb

    # Sanity: ensure no Nones and right dimensionality.
    for i, e in enumerate(embeddings):
        if e is None:
            raise RuntimeError(f"Embedding missing at index {i}")
        if len(e) != VOYAGE_DIM:
            raise RuntimeError(f"Unexpected dim {len(e)} at index {i}, expected {VOYAGE_DIM}")
    return embeddings  # type: ignore[return-value]


# ---------- MongoDB write ----------
def _ensure_indexes(coll: Any) -> None:
    """Create the structural indexes that always exist. NOT the vector/search ones."""
    coll.create_index("category")
    coll.create_index("brand")
    coll.create_index([("price", 1)])
    coll.create_index([("released_at", -1)])


def _existing_count_with_embeddings(coll: Any) -> int:
    return coll.count_documents({"embedding": {"$exists": True, "$ne": None}})


# ---------- Main ----------
def main() -> int:
    parser = argparse.ArgumentParser(description="Seed retail catalog for MongoDB.local demo.")
    parser.add_argument("--count", type=int, default=DEFAULT_COUNT, help="Number of products to generate.")
    parser.add_argument("--smoke", action="store_true", help="Smoke mode: 100 docs to products_smoke.")
    parser.add_argument("--force", action="store_true", help="Drop existing collection and re-seed from scratch.")
    parser.add_argument("--no-embed", action="store_true", help="Skip Voyage embeddings (faster smoke testing).")
    args = parser.parse_args()

    if args.smoke:
        args.count = 100
        target_collection = SMOKE_COLLECTION_NAME
    else:
        target_collection = COLLECTION_NAME

    uri = os.environ.get("MONGODB_URI")
    voyage_key = os.environ.get("VOYAGE_API_KEY")
    if not uri:
        print("ERROR: MONGODB_URI not set.", file=sys.stderr)
        return 1
    if not voyage_key and not args.no_embed:
        print("ERROR: VOYAGE_API_KEY not set (use --no-embed to skip).", file=sys.stderr)
        return 1

    from pymongo import MongoClient

    client = MongoClient(uri)
    coll = client[DB_NAME][target_collection]

    # Idempotency check.
    if not args.force:
        existing = _existing_count_with_embeddings(coll)
        if existing >= args.count:
            print(f"✓ Collection already has {existing} docs with embeddings. Skip. Use --force to re-seed.")
            client.close()
            return 0
        if existing > 0:
            print(f"⚠ Collection has {existing} partial docs. Use --force to wipe and start clean.")
            client.close()
            return 1

    if args.force:
        print(f"--force: dropping collection {DB_NAME}.{target_collection}")
        coll.drop()

    # Generate.
    rng = random.Random(SEED)
    print(f"Generating {args.count} products (seed={SEED})…")
    t0 = time.time()
    products = [_generate_product(rng) for _ in range(args.count)]
    print(f"  generated in {time.time() - t0:.1f}s")

    # Embed.
    if not args.no_embed:
        print(f"Embedding with Voyage {VOYAGE_MODEL} (batch={VOYAGE_BATCH_SIZE}, workers={VOYAGE_PARALLEL_WORKERS})…")
        t0 = time.time()
        descriptions = [p["description"] for p in products]
        embeddings = _embed_all(descriptions, voyage_key)
        for p, emb in zip(products, embeddings, strict=True):
            p["embedding"] = emb
        print(f"  embedded {len(products)} docs in {time.time() - t0:.1f}s")
    else:
        print("--no-embed: skipping Voyage step.")

    # Write.
    print(f"Writing to {DB_NAME}.{target_collection}…")
    t0 = time.time()
    # Bulk insert in chunks to avoid huge BSON payloads.
    CHUNK = 500
    for i in range(0, len(products), CHUNK):
        coll.insert_many(products[i : i + CHUNK], ordered=False)
    print(f"  inserted in {time.time() - t0:.1f}s")

    _ensure_indexes(coll)
    print("  base indexes ready: category, brand, price, released_at")

    # Final report.
    total = coll.count_documents({})
    with_embed = _existing_count_with_embeddings(coll)
    print()
    print(f"=== Seed done ===")
    print(f"  DB: {DB_NAME}")
    print(f"  Collection: {target_collection}")
    print(f"  Total docs: {total}")
    print(f"  Docs with embeddings: {with_embed}")
    print(f"  Categories: {len(CATEGORIES)}, brands: {len(BRANDS)}")
    client.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
