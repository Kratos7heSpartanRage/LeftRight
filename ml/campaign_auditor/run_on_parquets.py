"""One-command CLI to audit Member 1's pseudonymized Parquets once placed in data/processed/.

Usage:
    python -m ml.campaign_auditor.run_on_parquets \
        --creators data/processed/youtube_in_creators.parquet \
        --posts data/processed/youtube_in_posts.parquet \
        --brief "Premium invisible gel sunscreen for college students in India" \
        --out evaluation/auditor_summary.json
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import pandas as pd

from .auditor import CampaignAuditor
from .brand_fit import DEFAULT_MINILM_MODEL
from .isolation_forest import build_creator_features_from_parquets


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Campaign Auditor on pseudonymized Parquets.")
    parser.add_argument("--creators", default="data/processed/youtube_in_creators.parquet")
    parser.add_argument("--posts", default="data/processed/youtube_in_posts.parquet")
    parser.add_argument(
        "--embeddings",
        default="data/processed/creator_embeddings.parquet",
        help="Optional pre-computed offline MiniLM embeddings Parquet.",
    )
    parser.add_argument(
        "--cutoff",
        default="2026-06-01T00:00:00Z",
        help="Strict temporal cutoff for fitting IsolationForest baseline (zero leakage).",
    )
    parser.add_argument(
        "--brief",
        default=(
            "We are launching a premium invisible gel sunscreen with SPF 50 PA++++ for "
            "college students in India. Focus on skincare, UV protection, "
            "and lightweight daily routines."
        ),
    )
    parser.add_argument(
        "--keywords",
        default="sunscreen,spf,uv protection,skincare,gel sunscreen,dermatology,beauty",
    )
    parser.add_argument("--out", default="evaluation/campaign_auditor_summary.json")
    args = parser.parse_args()

    creators_path = Path(args.creators)
    posts_path = Path(args.posts)
    if not creators_path.exists() or not posts_path.exists():
        raise SystemExit(
            f"Missing Parquet files:\n  - {creators_path} (exists={creators_path.exists()})\n"
            f"  - {posts_path} (exists={posts_path.exists()})\n"
            "Drop Member 1's pseudonymized Parquets into data/processed/ and re-run."
        )

    cutoff_ts = pd.Timestamp(args.cutoff)
    train_items = build_creator_features_from_parquets(
        creators_path, posts_path, cutoff_at=cutoff_ts
    )
    items = build_creator_features_from_parquets(creators_path, posts_path)

    emb_path = Path(args.embeddings)
    fit_method = "tfidf_lexical_fallback"
    if emb_path.exists():
        emb_df = pd.read_parquet(emb_path)
        emb_map = {
            str(r["creator_id"]): [float(x) for x in r["embedding"]]
            for r in emb_df.to_dict(orient="records")
        }
        for item in items:
            if item.creator_id in emb_map:
                item.embedding = emb_map[item.creator_id]
        fit_method = f"minilm_cosine ({DEFAULT_MINILM_MODEL})"

    auditor = CampaignAuditor().fit(train_items)
    keywords = [k.strip() for k in args.keywords.split(",") if k.strip()]
    response = auditor.assess_batch(
        brief_text=args.brief,
        creators=items,
        product_keywords=keywords,
    )

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(response.model_dump(), indent=2), encoding="utf-8")

    sev_counts = Counter(a.anomaly_severity for a in response.assessments)
    safety_fails = sum(1 for a in response.assessments if not a.safety_pass)
    print(
        f"Audited {len(response.assessments)} pseudonymized creators ({fit_method}) -> {out_path}"
    )
    print(f"  Baseline fit creators (<{args.cutoff}): {len(train_items)}")
    print(f"  Anomaly severity distribution: {dict(sev_counts)}")
    print(f"  Brand-safety flags: {safety_fails}")


if __name__ == "__main__":
    main()
