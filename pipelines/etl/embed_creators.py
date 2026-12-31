"""Write ``creator_embeddings.parquet``: one MiniLM vector per creator from recent post titles.

Downloads the pinned model on first use. Titles are embedded one by one and averaged, because the
model reads only 128 tokens and joining titles would drop most of them.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

from app.adapters.embedder import MODEL_FILES, MODEL_NAME, MODEL_REVISION, MiniLMEmbedder
from app.core.config import REPO_ROOT

TITLES_PER_CREATOR = 25


def download_model(model_dir: Path) -> None:
    model_dir.mkdir(parents=True, exist_ok=True)
    for name, (remote, sha256) in MODEL_FILES.items():
        target = model_dir / name
        if target.exists():
            continue
        url = f"https://huggingface.co/{MODEL_NAME}/resolve/{MODEL_REVISION}/{remote}"
        data = httpx.get(url, follow_redirects=True, timeout=300).raise_for_status().content
        if hashlib.sha256(data).hexdigest() != sha256:
            raise SystemExit(f"{remote} does not match its pinned checksum")
        target.write_bytes(data)


def embed(creators: pd.DataFrame, posts: pd.DataFrame, model: MiniLMEmbedder) -> pd.DataFrame:
    posts = posts[posts["title"].fillna("").str.strip() != ""].copy()
    posts["published_at"] = pd.to_datetime(posts["published_at"], utc=True)
    posts = posts.sort_values("published_at", ascending=False)
    posts = posts.groupby("creator_id").head(TITLES_PER_CREATOR)
    vectors = pd.DataFrame(model.encode(posts["title"].tolist()), index=posts["creator_id"])
    means = vectors.groupby(level=0).mean()
    means = means.div(np.linalg.norm(means, axis=1), axis=0)
    # Derived from YouTube data, so it carries the same 30-day limit.
    expires = creators.set_index("creator_id")["expires_at"].reindex(means.index)
    return pd.DataFrame(
        {
            "creator_id": means.index,
            "model_name": MODEL_NAME,
            "embedding": means.to_numpy().tolist(),
            "expires_at": expires.to_numpy(),
        }
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data" / "processed")
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    download_model(args.data_dir / "minilm")
    out = embed(
        pd.read_parquet(args.data_dir / "youtube_in_creators.parquet"),
        pd.read_parquet(args.data_dir / "youtube_in_posts.parquet"),
        MiniLMEmbedder(args.data_dir / "minilm", args.threads),
    )
    out.to_parquet(args.data_dir / "creator_embeddings.parquet", index=False)
    print(f"Saved {len(out)} creator embeddings.")


if __name__ == "__main__":
    main()
