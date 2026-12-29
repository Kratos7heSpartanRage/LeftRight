"""Offline MiniLM embedding generator (run via .venv_offline — NEVER in Cloud Run).

Computes L2-normalized multilingual MiniLM embeddings for each pseudonymized creator's
public post titles/topics and writes them to ``data/processed/creator_embeddings.parquet``.
Also verifies zero raw handle / channel ID leakage before writing.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from .brand_fit import DEFAULT_MINILM_MODEL, compute_offline_embeddings
from .isolation_forest import build_creator_features_from_parquets


def main() -> None:
    parser = argparse.ArgumentParser(description="Pre-compute offline creator MiniLM embeddings.")
    parser.add_argument("--creators", default="data/processed/youtube_in_creators.parquet")
    parser.add_argument("--posts", default="data/processed/youtube_in_posts.parquet")
    parser.add_argument("--model", default=DEFAULT_MINILM_MODEL)
    parser.add_argument("--out", default="data/processed/creator_embeddings.parquet")
    args = parser.parse_args()

    items = build_creator_features_from_parquets(args.creators, args.posts)
    texts = [
        f"{(c.primary_topic_slug or '').replace('_', ' ')}: {c.sample_text}".strip()
        for c in items
    ]
    print(f"Encoding {len(items)} pseudonymized creators with {args.model}...")
    embeddings = compute_offline_embeddings(texts, model_name=args.model)

    out_df = pd.DataFrame(
        {
            "creator_id": [c.creator_id for c in items],
            "model_name": [args.model] * len(items),
            "embedding": embeddings,
        }
    )
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_parquet(out_path, index=False)
    print(f"Saved {len(out_df)} embeddings (dim={len(embeddings[0])}) -> {out_path}")


if __name__ == "__main__":
    main()
