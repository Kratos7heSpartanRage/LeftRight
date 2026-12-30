"""Validation Check 2: Compare lgbm_cqr_v1.0 against TWO required baselines.

1. Baseline A: Creator's own recent rolling median (strictly pre-post).
2. Baseline B: Language Model guessing from identical pre-post metadata
   (evaluated on a stratified reproducible slice with N and seed documented).
"""

from __future__ import annotations

import argparse
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable

import httpx
import joblib
import numpy as np
import pandas as pd
from dotenv import load_dotenv

from ml.influencer_intel.bundle import CQRModelBundle
from ml.influencer_intel.train_baseline import (
    enforce_prediction_invariants,
    evaluate_predictions,
    make_temporal_split,
)
from ml.influencer_intel.train_cqr import (
    encode_features,
    predict_cqr_intervals_raw,
)

DEFAULT_LLM_MODEL = "gemini-2.5-flash"


def predict_recent_median_baseline(
    test_df: pd.DataFrame,
    fallback_views: float,
    fallback_eng: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Predict using creator's strictly pre-post rolling median (fallback for cold-start)."""
    v_med = (
        pd.to_numeric(test_df["rolling_views_med_5"], errors="coerce")
        .fillna(pd.to_numeric(test_df["rolling_views_med_20"], errors="coerce"))
        .fillna(fallback_views)
        .clip(lower=0.0)
        .to_numpy()
    )
    e_med = (
        pd.to_numeric(test_df["rolling_eng_med_5"], errors="coerce")
        .fillna(pd.to_numeric(test_df["rolling_eng_med_20"], errors="coerce"))
        .fillna(fallback_eng)
        .clip(lower=0.0)
        .to_numpy()
    )
    e_med = np.minimum(e_med, v_med)
    return np.log1p(v_med), np.log1p(e_med)


def build_prepost_prompt_items(
    slice_df: pd.DataFrame,
    include_subs: bool,
) -> list[dict[str, Any]]:
    """Serialize strictly pre-post metadata for the LLM guessing baseline."""
    items: list[dict[str, Any]] = []
    for idx, row in enumerate(slice_df.itertuples(index=False)):
        item: dict[str, Any] = {
            "post_idx": idx,
            "topic_slug": str(getattr(row, "topic_slug", "general")),
            "content_format": str(getattr(row, "content_format", "long_form")),
            "duration_sec": int(getattr(row, "duration_sec", 0)),
            "title": str(getattr(row, "title", ""))[:120],
            "prior_posts_count": int(getattr(row, "prior_posts_count", 0)),
            "recent_5_median_views": (
                round(float(row.rolling_views_med_5), 1)
                if pd.notna(row.rolling_views_med_5)
                else None
            ),
            "recent_5_median_engagement": (
                round(float(row.rolling_eng_med_5), 1)
                if pd.notna(row.rolling_eng_med_5)
                else None
            ),
            "days_since_prev_post": (
                round(float(row.days_since_prev_post), 1)
                if pd.notna(row.days_since_prev_post)
                else None
            ),
        }
        if include_subs:
            item["subs_at_publish"] = (
                int(row.subs_at_publish) if pd.notna(row.subs_at_publish) else None
            )
            item["delta_subs_4w"] = (
                int(row.delta_subs_4w) if pd.notna(row.delta_subs_4w) else None
            )
        items.append(item)
    return items


def call_gemini_batch(
    items: list[dict[str, Any]],
    api_key: str,
    model_name: str = DEFAULT_LLM_MODEL,
    timeout: float = 60.0,
) -> dict[int, tuple[float, float]]:
    """Query Gemini REST API in structured JSON mode for pre-post view/engagement guesses."""
    prompt = (
        "You are an influencer marketing analyst. For each upcoming YouTube post below, "
        "predict its expected views (`pred_views`) and engagement (`pred_eng`, likes+comments) "
        "using ONLY the pre-post metadata provided. Return strict JSON matching: "
        '{"predictions": [{"post_idx": int, "pred_views": number, "pred_eng": number}]}.\n\n'
        f"Posts:\n{json.dumps(items, ensure_ascii=False)}"
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
        },
    }
    resp = httpx.post(url, params={"key": api_key}, json=payload, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    parsed = json.loads(text)
    preds_list = parsed.get("predictions", parsed) if isinstance(parsed, dict) else parsed
    out: dict[int, tuple[float, float]] = {}
    for entry in preds_list:
        p_idx = int(entry["post_idx"])
        pv = max(0.0, float(entry.get("pred_views", 0.0)))
        pe = min(pv, max(0.0, float(entry.get("pred_eng", 0.0))))
        out[p_idx] = (pv, pe)
    return out


def stratified_test_sample(
    test_df: pd.DataFrame,
    n_sample: int = 120,
    seed: int = 42,
) -> pd.DataFrame:
    """Take a reproducible stratified sample across content_format & prior_posts bucket."""
    if len(test_df) <= n_sample:
        return test_df.reset_index(drop=True)
    df = test_df.copy()
    df["_strata"] = (
        df["content_format"].astype(str)
        + "_"
        + np.where(df["prior_posts_count"] < 5, "cold", "est")
    )
    sampled = (
        df.groupby("_strata", group_keys=False)
        .apply(lambda g: g.sample(n=max(1, int(round(n_sample * len(g) / len(df)))), random_state=seed))
        .reset_index(drop=True)
    )
    if len(sampled) > n_sample:
        sampled = sampled.sample(n=n_sample, random_state=seed).reset_index(drop=True)
    return sampled.drop(columns=["_strata"], errors="ignore")


def run_check2_for_dataset(
    df: pd.DataFrame,
    bundle: CQRModelBundle,
    cutoff_iso: str | None,
    include_subs: bool,
    llm_caller: Callable[[list[dict[str, Any]]], dict[int, tuple[float, float]]] | None,
    llm_model_name: str,
    llm_sample_n: int = 120,
    llm_batch_size: int = 20,
    seed: int = 42,
) -> dict[str, Any]:
    """Run Check 2 head-to-head comparison on full test split + LLM stratified slice."""
    split = make_temporal_split(df, cutoff_iso=cutoff_iso)
    test_df = split.test.copy()
    fallback_views = float(np.expm1(split.train["log1p_views"].median()))
    fallback_eng = float(np.expm1(split.train["log1p_eng"].median()))

    raw_cols = [c for c in bundle.feature_columns if c != "topic_code"]
    X_test, _, _ = encode_features(test_df, raw_cols, encoder=bundle.topic_encoder, fit=False)
    _, v_med, _ = predict_cqr_intervals_raw(bundle.views_model, X_test)
    _, e_med, _ = predict_cqr_intervals_raw(bundle.eng_model, X_test)
    lgbm_v_log, lgbm_e_log = enforce_prediction_invariants(np.log1p(v_med), np.log1p(e_med))

    rec_v_log, rec_e_log = predict_recent_median_baseline(test_df, fallback_views, fallback_eng)

    y_v_log = test_df["log1p_views"].to_numpy()
    y_e_log = test_df["log1p_eng"].to_numpy()

    cold_mask = (test_df["prior_posts_count"] < 5).to_numpy()
    est_mask = ~cold_mask

    full_comparison = {
        "n_test": int(len(test_df)),
        "lgbm_cqr_v1_0": {
            "views": evaluate_predictions(y_v_log, lgbm_v_log),
            "engagement": evaluate_predictions(y_e_log, lgbm_e_log),
        },
        "baseline_a_recent_median": {
            "views": evaluate_predictions(y_v_log, rec_v_log),
            "engagement": evaluate_predictions(y_e_log, rec_e_log),
        },
        "slice_cold_start_lt5": {
            "n": int(cold_mask.sum()),
            "lgbm_views_log_mae": evaluate_predictions(y_v_log[cold_mask], lgbm_v_log[cold_mask])["log_mae"] if cold_mask.any() else None,
            "recent_med_views_log_mae": evaluate_predictions(y_v_log[cold_mask], rec_v_log[cold_mask])["log_mae"] if cold_mask.any() else None,
        },
        "slice_established_gte5": {
            "n": int(est_mask.sum()),
            "lgbm_views_log_mae": evaluate_predictions(y_v_log[est_mask], lgbm_v_log[est_mask])["log_mae"] if est_mask.any() else None,
            "recent_med_views_log_mae": evaluate_predictions(y_v_log[est_mask], rec_v_log[est_mask])["log_mae"] if est_mask.any() else None,
        },
    }

    llm_comparison: dict[str, Any] = {"skipped": True}
    if llm_caller is not None:
        slice_df = stratified_test_sample(test_df, n_sample=llm_sample_n, seed=seed)
        X_s, _, _ = encode_features(slice_df, raw_cols, encoder=bundle.topic_encoder, fit=False)
        _, sv_med, _ = predict_cqr_intervals_raw(bundle.views_model, X_s)
        _, se_med, _ = predict_cqr_intervals_raw(bundle.eng_model, X_s)
        s_lgbm_v, s_lgbm_e = enforce_prediction_invariants(np.log1p(sv_med), np.log1p(se_med))
        s_rec_v, s_rec_e = predict_recent_median_baseline(slice_df, fallback_views, fallback_eng)

        items = build_prepost_prompt_items(slice_df, include_subs=include_subs)
        llm_preds: dict[int, tuple[float, float]] = {}
        for start in range(0, len(items), llm_batch_size):
            batch = items[start : start + llm_batch_size]
            llm_preds.update(llm_caller(batch))
            if start + llm_batch_size < len(items):
                time.sleep(0.5)

        llm_v_raw = np.array([llm_preds.get(i, (fallback_views, fallback_eng))[0] for i in range(len(slice_df))])
        llm_e_raw = np.array([llm_preds.get(i, (fallback_views, fallback_eng))[1] for i in range(len(slice_df))])
        s_llm_v, s_llm_e = enforce_prediction_invariants(np.log1p(llm_v_raw), np.log1p(llm_e_raw))

        sy_v = slice_df["log1p_views"].to_numpy()
        sy_e = slice_df["log1p_eng"].to_numpy()

        llm_comparison = {
            "skipped": False,
            "llm_model": llm_model_name,
            "n_sample": int(len(slice_df)),
            "seed": seed,
            "lgbm_cqr_v1_0": {
                "views": evaluate_predictions(sy_v, s_lgbm_v),
                "engagement": evaluate_predictions(sy_e, s_lgbm_e),
            },
            "baseline_a_recent_median": {
                "views": evaluate_predictions(sy_v, s_rec_v),
                "engagement": evaluate_predictions(sy_e, s_rec_e),
            },
            "baseline_b_llm_guess": {
                "views": evaluate_predictions(sy_v, s_llm_v),
                "engagement": evaluate_predictions(sy_e, s_llm_e),
            },
        }

    return {
        "cutoff_utc": split.cutoff_iso,
        "full_test_comparison": full_comparison,
        "stratified_llm_comparison": llm_comparison,
    }


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Run Validation Check 2 (Recent Median + LLM Baselines).")
    parser.add_argument("--data-dir", type=Path, default=Path("data/processed"))
    parser.add_argument("--artifact-dir", type=Path, default=Path("ml/influencer_intel/artifacts"))
    parser.add_argument("--eval-out", type=Path, default=Path("evaluation/validation_check_2.json"))
    parser.add_argument("--youniverse-cutoff", type=str, default="2018-10-01T00:00:00+00:00")
    parser.add_argument("--llm-model", type=str, default=DEFAULT_LLM_MODEL)
    parser.add_argument("--llm-sample-n", type=int, default=120)
    args = parser.parse_args()

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_ai_studio_api_key_here":
        raise RuntimeError("Set GEMINI_API_KEY in .env to run Check 2 LLM baseline.")

    def _caller(batch: list[dict[str, Any]]) -> dict[int, tuple[float, float]]:
        return call_gemini_batch(batch, api_key=api_key, model_name=args.llm_model)

    out: dict[str, Any] = {
        "check": "validation_check_2_two_baselines",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "benchmarks": {},
    }

    for ds_name, feat_file, art_file, cutoff, inc_subs in [
        ("youniverse_v1_1", "youniverse_features.parquet", "youniverse_lgbm_cqr_v1.0.joblib", args.youniverse_cutoff, True),
        ("youtube_india_api", "youtube_in_features.parquet", "youtube_in_lgbm_cqr_v1.0.joblib", None, False),
    ]:
        fpath = args.data_dir / feat_file
        apath = args.artifact_dir / art_file
        if fpath.exists() and apath.exists():
            df = pd.read_parquet(fpath)
            bundle: CQRModelBundle = joblib.load(apath)
            out["benchmarks"][ds_name] = run_check2_for_dataset(
                df=df,
                bundle=bundle,
                cutoff_iso=cutoff,
                include_subs=inc_subs,
                llm_caller=_caller,
                llm_model_name=args.llm_model,
                llm_sample_n=args.llm_sample_n,
            )

    args.eval_out.parent.mkdir(parents=True, exist_ok=True)
    args.eval_out.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Saved Check 2 results -> {args.eval_out}")
    for name, b in out["benchmarks"].items():
        sc = b["stratified_llm_comparison"]
        print(
            f"[{name}] (N={sc['n_sample']}) Views Log-MAE: "
            f"LGBM={sc['lgbm_cqr_v1_0']['views']['log_mae']:.4f} | "
            f"RecentMed={sc['baseline_a_recent_median']['views']['log_mae']:.4f} | "
            f"LLM={sc['baseline_b_llm_guess']['views']['log_mae']:.4f}"
        )


if __name__ == "__main__":
    main()
