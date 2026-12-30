"""Generate publication-quality charts from evaluation/validation_check_{2,3}.json."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


def plot_check2_baselines(check2_path: Path, out_path: Path) -> None:
    data = json.loads(check2_path.read_text(encoding="utf-8"))
    benchmarks = data["benchmarks"]

    labels = ["YouNiverse\n(Views)", "YouNiverse\n(Eng)", "India YT\n(Views)", "India YT\n(Eng)"]
    yn_sc = benchmarks["youniverse_v1_1"]["stratified_llm_comparison"]
    in_sc = benchmarks["youtube_india_api"]["stratified_llm_comparison"]

    lgbm_vals = [
        yn_sc["lgbm_cqr_v1_0"]["views"]["log_mae"],
        yn_sc["lgbm_cqr_v1_0"]["engagement"]["log_mae"],
        in_sc["lgbm_cqr_v1_0"]["views"]["log_mae"],
        in_sc["lgbm_cqr_v1_0"]["engagement"]["log_mae"],
    ]
    rec_vals = [
        yn_sc["baseline_a_recent_median"]["views"]["log_mae"],
        yn_sc["baseline_a_recent_median"]["engagement"]["log_mae"],
        in_sc["baseline_a_recent_median"]["views"]["log_mae"],
        in_sc["baseline_a_recent_median"]["engagement"]["log_mae"],
    ]
    llm_vals = [
        yn_sc["baseline_b_llm_guess"]["views"]["log_mae"],
        yn_sc["baseline_b_llm_guess"]["engagement"]["log_mae"],
        in_sc["baseline_b_llm_guess"]["views"]["log_mae"],
        in_sc["baseline_b_llm_guess"]["engagement"]["log_mae"],
    ]

    x = np.arange(len(labels))
    w = 0.25
    fig, ax = plt.subplots(figsize=(7.2, 3.4), dpi=200)
    b1 = ax.bar(x - w, lgbm_vals, w, label="lgbm_cqr_v1.0 (Ours)", color="#1f4e79")
    b2 = ax.bar(x, rec_vals, w, label="Baseline A: Recent Median", color="#6c8ebf")
    b3 = ax.bar(x + w, llm_vals, w, label="Baseline B: Gemini-3-Flash", color="#d79b00")

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(f"{h:.2f}", (bar.get_x() + bar.get_width() / 2, h),
                        ha="center", va="bottom", fontsize=7)

    ax.set_ylabel("Log-MAE (lower is better)", fontsize=9)
    ax.set_title("Check 2: Head-to-Head vs. Recent Median & LLM Baseline (N=100 Stratified)", fontsize=10, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylim(0, max(lgbm_vals + rec_vals + llm_vals) * 1.18)
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def plot_check3_calibration(check3_path: Path, out_path: Path) -> None:
    data = json.loads(check3_path.read_text(encoding="utf-8"))
    vc = data["benchmarks"]["youniverse_v1_1"]["views_calibration"]

    slices = [
        ("Overall", vc["overall"]["picp_coverage"]),
        ("Micro", vc["by_tier"]["micro"]["picp_coverage"]),
        ("Mid-Tier", vc["by_tier"]["mid_tier"]["picp_coverage"]),
        ("Macro", vc["by_tier"]["macro"]["picp_coverage"]),
        ("Mega", vc["by_tier"]["mega"]["picp_coverage"]),
        ("Long-Form", vc["by_format"]["long_form"]["picp_coverage"]),
        ("Shorts", vc["by_format"]["short"]["picp_coverage"]),
        ("Cold (<5)", vc["by_cold_start"]["cold_start_lt5"]["picp_coverage"]),
    ]
    names = [s[0] for s in slices]
    covs = [s[1] * 100.0 for s in slices]
    colors = ["#b85450" if c < 75.0 else "#2e75b6" for c in covs]

    fig, ax = plt.subplots(figsize=(7.2, 3.3), dpi=200)
    bars = ax.bar(names, covs, color=colors, width=0.55)
    ax.axhline(80.0, color="#222222", linestyle="--", linewidth=1.2, label="Target 80% PICP")
    for bar, val in zip(bars, covs):
        ax.annotate(f"{val:.1f}%", (bar.get_x() + bar.get_width() / 2, val + 1.2),
                    ha="center", va="bottom", fontsize=7.5)

    ax.set_ylabel("Empirical Coverage PICP (%)", fontsize=9)
    ax.set_title("Check 3: 80% CQR Interval Coverage by Slice (YouNiverse Views, n=59,275)", fontsize=10, fontweight="bold")
    ax.set_ylim(0, 100)
    ax.tick_params(axis="x", labelsize=8)
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def main() -> None:
    plot_check2_baselines(
        Path("evaluation/validation_check_2.json"),
        Path("docs/report_src/charts/check2_baselines.png"),
    )
    plot_check3_calibration(
        Path("evaluation/validation_check_3.json"),
        Path("docs/report_src/charts/check3_calibration.png"),
    )
    print("Generated check2_baselines.png and check3_calibration.png in docs/report_src/charts/")


if __name__ == "__main__":
    main()
