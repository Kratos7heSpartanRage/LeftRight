"""Build the strictly <= 5-page Technical PDF Report from evaluation/*.json artifacts."""

from __future__ import annotations

import json
from pathlib import Path

import pypdfium2 as pdfium
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = ROOT / "evaluation"
OUT_PDF = ROOT / "docs" / "report_src" / "Spend_It_Right_Technical_Report.pdf"


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _table(data: list[list[str]], col_widths: list[float] | None = None) -> Table:
    styles = getSampleStyleSheet()
    hdr_st = ParagraphStyle("TH", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=7.5, leading=9.5, textColor=colors.white)
    cell_st = ParagraphStyle("TD", parent=styles["Normal"], fontName="Helvetica", fontSize=7.5, leading=9.5, textColor=colors.HexColor("#111111"))
    wrapped = [
        [Paragraph(str(cell), hdr_st if r_idx == 0 else cell_st) for cell in row]
        for r_idx, row in enumerate(data)
    ]
    t = Table(wrapped, colWidths=col_widths, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e79")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("LEADING", (0, 0), (-1, -1), 9.5),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cccccc")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f8fc")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return t


def build_pdf(out_pdf: Path = OUT_PDF) -> int:
    c1 = _load_json(EVAL_DIR / "validation_check_1.json")
    c2 = _load_json(EVAL_DIR / "validation_check_2.json")
    c3 = _load_json(EVAL_DIR / "validation_check_3.json")
    c4_in = _load_json(EVAL_DIR / "check4_india_sanity.json")
    aud_path = EVAL_DIR / "campaign_auditor_summary.json"
    aud = _load_json(aud_path) if aud_path.exists() else None
    c4_m2_path = EVAL_DIR / "validation_check_4.json"
    c4_m2 = _load_json(c4_m2_path)

    styles = getSampleStyleSheet()
    title_st = ParagraphStyle("T", parent=styles["Title"], fontSize=14, leading=16, spaceAfter=4, textColor=colors.HexColor("#1f4e79"))
    sub_st = ParagraphStyle("Sub", parent=styles["Normal"], fontSize=8.5, leading=10.5, spaceAfter=6, textColor=colors.HexColor("#444444"))
    h1_st = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=10.5, leading=13, spaceBefore=5, spaceAfter=3, textColor=colors.HexColor("#1f4e79"))
    h2_st = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=9.2, leading=11.5, spaceBefore=4, spaceAfter=2, textColor=colors.HexColor("#2e75b6"))
    body_st = ParagraphStyle("B", parent=styles["Normal"], fontSize=8.3, leading=10.8, spaceAfter=3.5)
    box_st = ParagraphStyle(
        "Box",
        parent=body_st,
        backColor=colors.HexColor("#fff8e7"),
        borderColor=colors.HexColor("#d79b00"),
        borderWidth=0.6,
        borderPadding=5,
        spaceBefore=10,
        spaceAfter=10,
    )

    doc = SimpleDocTemplate(
        str(out_pdf),
        pagesize=LETTER,
        leftMargin=0.55 * inch,
        rightMargin=0.55 * inch,
        topMargin=0.50 * inch,
        bottomMargin=0.45 * inch,
    )

    story = []

    # ======================== PAGE 1 ========================
    story.append(Paragraph("LeftRight: AI-Native Influencer Campaign Planning", title_st))
    story.append(Paragraph("EnCode 2027 (IIT Guwahati x Live2.ai) | Technical Report (5 Pages)", sub_st))

    story.append(Paragraph("1. Problem, Architecture & Numerical Firewall", h1_st))
    story.append(
        Paragraph(
            "Brand managers rarely start with structured creator filters; they start with an underspecified business goal "
            "(e.g., <i>'Launching a sunscreen for college students in India with Rs 10,00,000'</i>) and need an auditable, "
            "risk-adjusted spending plan that adapts live when constraints change (e.g., cutting budget to Rs 6,00,000). "
            "<b>LeftRight</b> uses a FastAPI modular monolith coordinating three specialized agents behind a "
            "<b>one-way numerical firewall</b>: LLMs parse plain-language intent and narrate deterministic solver evidence, "
            "but <b>never invent metrics, prices, or forecasts</b>. Every number originates from trained models, public data, "
            "or explicit manager inputs.",
            body_st,
        )
    )

    story.append(Paragraph("2. Legal Data Provenance & Pseudonymization", h1_st))
    prov_rows = [
        ["Source", "Scope & Window", "License / Terms", "Role in System"],
        ["YouNiverse v1.1 (EPFL)", "1,200 EN creators; 167,168 weekly rows; 250,000 posts (2006-2019)", "CC BY 4.0", "Primary leakage-free ML & Checks 1-4"],
        ["YouTube Data API v3", "250 Indian creators; 17,110 posts across 5 verticals (to Dec 2026)", "YT API ToS (30d TTL)", "Live Indian consumer demo corpus"],
        ["Wikimedia Pageviews", "Daily human pageviews (agent=user), Jul 2015-present", "CC0 1.0", "Trend Scout live weekly attention"],
        ["Google Trends (geo=IN)", "22 Indian consumer topics, 53 weekly points each (Dec 2025-Dec 2026)", "Attributed UI export", "India-localized search demand"],
    ]
    story.append(_table(prov_rows, [1.45 * inch, 2.35 * inch, 1.30 * inch, 2.20 * inch]))
    story.append(Spacer(1, 4))
    story.append(
        Paragraph(
            "<b>Privacy & Leakage Controls:</b> All creator/video IDs are hashed with salted <b>HMAC-SHA256</b> into "
            "pseudonymous IDs (<i>cr_in_001</i>, <i>cr_yn_0001</i>); zero raw handles appear in code, APIs, or this report. "
            "YouTube API records carry a 30-day <i>expires_at</i> TTL. Temporal leakage is prevented via: (1) strict "
            "<i>week_start &lt; published_at</i> joins (<i>merge_asof(..., allow_exact_matches=False)</i>) on YouNiverse, "
            "(2) <i>shift(1)</i> pre-post rolling lags, (3) a 21-day post maturity filter, and (4) excluding current "
            "<i>subscriberCount</i> on YouTube API temporal splits.",
            body_st,
        )
    )
    story.append(PageBreak())

    # ======================== PAGE 2 ========================
    story.append(Paragraph("3. Influencer Intel (lgbm_cqr_v1.0) & Validation Checks 1-3", h1_st))
    story.append(
        Paragraph(
            "Influencer Intel trains <b>LightGBM</b> quantile regressors (alpha = 0.10, 0.50, 0.90) on <i>log1p(views)</i> "
            "and <i>log1p(engagement)</i>, wrapped in <b>MAPIE Conformalized Quantile Regression (CQR)</b> on a strict "
            "temporal calibration split to emit calibrated 80% intervals [P10, P50, P90]. Invariants enforce "
            "<i>0 &lt;= low &lt;= med &lt;= high</i> and <i>pred_eng_med &lt;= pred_views_med</i>, with TreeSHAP "
            "(<i>pred_contrib=True</i>) surfacing the top-3 drivers per creator.",
            body_st,
        )
    )

    yn1 = c1["benchmarks"]["youniverse_v1_1"]
    in1 = c1["benchmarks"]["youtube_india_api"]
    c1_rows = [
        ["Check 1 Benchmark", "Train / Test", "Views Log-MAE", "Views Spearman", "Eng Log-MAE", "Eng Spearman"],
        ["YouNiverse v1.1 (cutoff 2018-10-01)", f"{yn1['train_rows']:,} / {yn1['test_rows']:,}", f"{yn1['views_metrics']['log_mae']:.4f}", f"{yn1['views_metrics']['spearman_r']:.4f}", f"{yn1['engagement_metrics']['log_mae']:.4f}", f"{yn1['engagement_metrics']['spearman_r']:.4f}"],
        ["YouTube India API (80/20, no subs)*", f"{in1['train_rows']:,} / {in1['test_rows']:,}", f"{in1['views_metrics']['log_mae']:.4f}", f"{in1['views_metrics']['spearman_r']:.4f}", f"{in1['engagement_metrics']['log_mae']:.4f}", f"{in1['engagement_metrics']['spearman_r']:.4f}"],
    ]
    story.append(_table(c1_rows, [2.15 * inch, 1.15 * inch, 0.95 * inch, 1.00 * inch, 0.95 * inch, 1.10 * inch]))
    story.append(Paragraph("<i>*Disclosure: YouTube API v3 only exposes current subscriberCount; subs_at_publish is omitted on India YT splits.</i>", sub_st))

    yn2_full = c2["benchmarks"]["youniverse_v1_1"]["full_test_comparison"]
    in2_full = c2["benchmarks"]["youtube_india_api"]["full_test_comparison"]
    story.append(
        Paragraph(
            f"<b>Check 2 (Two Baselines):</b> On full temporal splits, <i>lgbm_cqr_v1.0</i> beats the creator's own "
            f"recent rolling median on YouNiverse Views Log-MAE (<b>{yn2_full['lgbm_cqr_v1_0']['views']['log_mae']:.4f}</b> vs "
            f"{yn2_full['baseline_a_recent_median']['views']['log_mae']:.4f}) & Eng (<b>{yn2_full['lgbm_cqr_v1_0']['engagement']['log_mae']:.4f}</b> vs "
            f"{yn2_full['baseline_a_recent_median']['engagement']['log_mae']:.4f}), and on India YT Views "
            f"(<b>{in2_full['lgbm_cqr_v1_0']['views']['log_mae']:.4f}</b> vs {in2_full['baseline_a_recent_median']['views']['log_mae']:.4f}). "
            f"Against <i>gemini-3-flash-preview</i> on identical pre-post metadata (N=100 stratified, seed=42), "
            f"<i>lgbm_cqr_v1.0</i> outperforms both baselines on India YT and YouNiverse Engagement, while RecentMed/LLM "
            f"slightly edge it on YouNiverse Views in the 100-post sample (Fig. 1).",
            body_st,
        )
    )

    c2_img = ROOT / "docs" / "report_src" / "charts" / "check2_baselines.png"
    c3_img = ROOT / "docs" / "report_src" / "charts" / "check3_calibration.png"
    if c2_img.exists():
        story.append(Image(str(c2_img), width=6.8 * inch, height=2.3 * inch))

    yn3 = c3["benchmarks"]["youniverse_v1_1"]
    in3 = c3["benchmarks"]["youtube_india_api"]
    story.append(
        Paragraph(
            f"<b>Check 3 (80% Calibration & Honest Failure Slices):</b> Empirical PICP reaches "
            f"<b>{yn3['views_calibration']['overall']['picp_coverage']*100:.2f}%</b> (views) / "
            f"<b>{yn3['engagement_calibration']['overall']['picp_coverage']*100:.2f}%</b> (eng) on YouNiverse, and "
            f"<b>{in3['views_calibration']['overall']['picp_coverage']*100:.2f}%</b> / "
            f"<b>{in3['engagement_calibration']['overall']['picp_coverage']*100:.2f}%</b> on India YT. "
            f"<b>Where it fails (Fig. 2):</b> Cold-start posts (&lt;5 prior posts, n=82) drop to "
            f"<b>{yn3['views_calibration']['by_cold_start']['cold_start_lt5']['picp_coverage']*100:.1f}%</b> coverage "
            f"(the site shows the full range, not a separate warning), and Shorts (n=1,536) dip to "
            f"<b>{yn3['views_calibration']['by_format']['short']['picp_coverage']*100:.1f}%</b>.",
            body_st,
        )
    )
    if c3_img.exists():
        story.append(Image(str(c3_img), width=6.8 * inch, height=2.2 * inch))
    story.append(PageBreak())

    # ======================== PAGE 3 ========================
    story.append(Paragraph("4. Trend Scout & Campaign Auditor", h1_st))
    story.append(Paragraph("4.1 Trend Scout (Damped Holt + Bootstrap PI)", h2_st))
    story.append(
        Paragraph(
            "Trend Scout blends weekly attention from attributed Google Trends (<i>geo=IN</i>, weight 50%), YouTube topic "
            "velocity (30%) and Wikimedia Pageviews (20%) into one index, re-weighted over the sources each topic has. "
            "Google Trends covers 22 of 49 topics; the others rely on the remaining sources. A "
            "<b>Damped Holt</b> exponential smoothing model forecasts 4-week growth with a 1,000-draw residual "
            "bootstrap 80% prediction interval, mapped to a bounded multiplier <i>M_trend in [0.75, 1.35]</i>. "
            "Topics lacking sufficient history gracefully fall back to <i>TREND_COLD_START</i> (multiplier=1.00, confidence=0.15).",
            body_st,
        )
    )

    story.append(Paragraph("4.2 Campaign Auditor (Non-Accusatory Risk & Brand Fit)", h2_st))
    aud_text = (
        "Campaign Auditor combines an unsupervised <b>Isolation Forest</b> over peer-tier engagement ratios "
        "(comment-to-like z-score, view-spike CV) with offline <b>MiniLM</b> semantic cosine similarity against "
        "the campaign brief and a keyword/content safety gate. All outputs are strictly <b>non-accusatory</b>: "
        "elevated anomaly indicators flag creators for human review rather than accusing them of fraud."
    )
    if aud:
        sev = aud["severity_distribution"]
        dis = aud["real_disagreement_candidates"][1] if len(aud["real_disagreement_candidates"]) > 1 else aud["real_disagreement_candidates"][0]
        aud_text += (
            f" On the <b>{aud['creators_audited']}</b> audited Indian YouTube creators "
            f"(<i>{aud['auditor_version']}</i>), severity splits into <b>{sev['low']} low / {sev['medium']} medium / "
            f"{sev['high']} high</b> ({aud['high_anomaly_rate_pct']:.1f}% flagged for review), with "
            f"<i>beauty_skincare</i> achieving the highest median brand-fit cosine similarity "
            f"(<b>{aud['brand_fit_median_by_topic']['beauty_skincare']:.4f}</b> vs "
            f"{aud['brand_fit_median_by_topic']['comedy_entertainment']:.4f} for comedy)."
        )
    story.append(Paragraph(aud_text, body_st))

    story.append(Paragraph("4.3 Settling Agent Disagreements Behind One Answer", h2_st))
    ex_dis = (
        f"e.g., {aud['real_disagreement_candidates'][1]['creator_id']} (fit {aud['real_disagreement_candidates'][1]['brand_fit_score']:.2f}, reliability {aud['real_disagreement_candidates'][1]['reliability_score']:.2f})"
        if aud and len(aud.get("real_disagreement_candidates", [])) > 1
        else "Intel: High views | Trend: M=1.23 | Auditor: reliability 0.42"
    )
    dis_rows = [
        ["Scenario", "Agent Signals", "Deterministic Resolution"],
        ["High reach + Rising trend + High anomaly", f"Strong reach/fit vs high anomaly ({ex_dis})", "Safety/reliability guardrails take strict precedence; excluded unless manager sets override_guardrails=true"],
        ["High brand fit + Declining trend", "Auditor: fit 0.92 | Trend: M=0.82", "Allowed in pool; MILP naturally down-weights via M_trend without hard exclusion"],
        ["Cold-start creator (<5 posts)", "Intel: wide CQR interval (63.4% PICP slice)", "Down-weighted via risk-aversion lambda; the plan shows the full low-high range"],
    ]
    story.append(_table(dis_rows, [1.80 * inch, 2.50 * inch, 3.00 * inch]))
    story.append(PageBreak())

    # ======================== PAGE 4 ========================
    story.append(Paragraph("5. HiGHS MILP Optimization & Grounded Explainability", h1_st))
    story.append(Paragraph("5.1 Exact Integer Allocation & Budget Adaptation", h2_st))
    story.append(
        Paragraph(
            "LeftRight formulates creator selection as a binary post-slot <b>Mixed-Integer Linear Program (MILP)</b> "
            "solved with <i>scipy.optimize.milp</i> (HiGHS). On a pool of 1,353 Indian creators the solve took a median "
            "84 ms (36-459 ms; 8 briefs, 2 budgets, one laptop). Decision variables <i>z_{i,k}</i> buy the <i>k</i>-th post "
            "(<i>k = 1,2,3</i>) from creator <i>i</i>. Each further post is assumed to add less (1.00, 0.72, 0.48 of the first) "
            "and to cost less (1.00, 0.90, 0.85), so three posts cost 2.75x one. These factors are our assumptions, not "
            "estimates from data. Two-phase Utopia normalization balances expected reach "
            "and engagement while penalizing downside CQR interval width via risk aversion <i>lambda</i>. "
            "Eight constraint families enforce total budget, single-creator diversification caps (e.g., 35%), "
            "min/max creator counts, rising-topic budget share, and manager force-include/exclude overrides.",
            body_st,
        )
    )
    story.append(
        Paragraph(
            "<b>Infeasibility & Live Pushback:</b> When constraints conflict, Phase-1 Elastic Relaxation identifies the "
            "smallest change that would make the plan feasible (median 46 ms on the same pool) and offers tested one-click fixes. When a manager cuts budget (e.g., "
            "Rs 10,00,000 -&gt; Rs 6,00,000) or asks <i>'Why not this creator?'</i>, the backend solves an exact "
            "counterfactual swap MILP quantifying views gained vs. engagements sacrificed and displaced creators.",
            body_st,
        )
    )

    story.append(Paragraph("5.2 Deterministic Evidence Trace & Grounded Narrator", h2_st))
    story.append(
        Paragraph(
            "Every allocation and exclusion emits a deterministic Evidence Trace (utility per Rs 1L, CQR range, "
            "TreeSHAP drivers, Trend multiplier, Auditor z-scores). The Grounded Narrator summarizes this JSON "
            "using an LLM constrained by a <b>regex numeric verifier</b>: any ungrounded number triggers automatic "
            "fallback to deterministic templates, guaranteeing zero hallucinated metrics.",
            body_st,
        )
    )
    story.append(PageBreak())

    # ======================== PAGE 5 ========================
    story.append(Paragraph("6. Validation Check 4, Scientific Scope & Limits", h1_st))
    counts = c4_m2["dataset_counts"]
    regimes = {"A": "A: follower-based", "B": "B: agency premium", "C": "C: past-view-based"}
    all_cells = c4_m2["sensitivity_all_cells"]["scenarios"]

    def lift(scenario: dict, rival: str, digits: int = 0) -> str:
        v = scenario["comparisons"][f"milp_lgbm_cqr_vs_{rival}"]["views"]
        return f"{v['pooled_lift_pct']:+.{digits}f}% [{v['pooled_ci95_low']:+.{digits}f}, {v['pooled_ci95_high']:+.{digits}f}]"

    def excludes_zero(rival: str) -> int:
        views = [s["comparisons"][f"milp_lgbm_cqr_vs_{rival}"]["views"] for s in all_cells]
        return sum(v["pooled_ci95_low"] > 0 for v in views)

    story.append(
        Paragraph(
            "<b>Check 4 (our plan vs. the most-followed creators, same budget and simulated prices).</b> The main test uses "
            f"YouNiverse: {counts['creators']} creators, {counts['posts']:,} posts, 4 cutoffs x 7 categories = "
            f"{counts['cells']} campaigns, each scored on the real views of the creators' next posts over "
            f"{c4_m2['window_days']} days. The model was trained only on posts from before the first cutoff. Brackets are 95% "
            f"intervals from {c4_m2['bootstrap_resamples']:,} paired resamples.",
            body_st,
        )
    )
    c4_rows = [["Budget", "Price rule", "Views vs. most-followed, 1 post each", "Campaigns won", "Views vs. most-followed, up to 3 posts", "Views vs. same optimizer on recent median"]]
    for s in all_cells:
        won = s["comparisons"]["milp_lgbm_cqr_vs_top_followed_1_post"]["views"]["win_rate"]
        c4_rows.append(
            [
                "Rs 10,00,000" if s["budget_inr"] == 1_000_000 else "Rs 6,00,000",
                regimes[s["regime"]],
                lift(s, "top_followed_1_post"),
                f"{won * 100:.0f}%",
                lift(s, "top_followed_3_posts"),
                lift(s, "milp_recent_median", 1),
            ]
        )
    story.append(_table(c4_rows, [0.85 * inch, 1.25 * inch, 1.45 * inch, 0.85 * inch, 1.45 * inch, 1.45 * inch]))
    story.append(Spacer(1, 5))
    by_views = [s for s in all_cells if s["regime"] == "C"]
    extra = [s["totals"]["top_followed_3_posts"]["spend_inr"] / s["totals"]["milp_lgbm_cqr"]["spend_inr"] - 1 for s in by_views]
    story.append(
        Paragraph(
            "<b>How we read it: promising but not proven.</b> Across all campaigns together, the plan got more views than buying one post from each "
            f"most-followed creator in all {len(all_cells)} settings, but the interval excludes zero in only "
            f"{excludes_zero('top_followed_1_post')}. When prices follow past views, the most-followed creators with up to three "
            f"posts got <b>more</b> views than our plan, partly because they spent {min(extra) * 100:.0f}-{max(extra) * 100:.0f}% "
            "more of the same budget. Most of the gain comes from how the budget is spread, not from our trained model: replacing our trained model with each creator's "
            f"recent median changes views by only a few percent, and the interval excludes zero in {excludes_zero('milp_recent_median')} "
            f"of {len(all_cells)} settings. The table scores every campaign, with the minimum number of creators relaxed to one. "
            "Under the default minimum, campaigns with no feasible plan are skipped, which flatters our results.",
            body_st,
        )
    )
    b10, b6 = c4_in["budgets"]["inr_1000000"], c4_in["budgets"]["inr_600000"]
    story.append(
        Paragraph(
            f"<b>Small Indian check.</b> On {c4_in['eligible_creators']} Indian creators and one cutoff (12 Oct 2026), a simplified "
            "optimizer without the Auditor, Trend Scout or risk penalty, and with its own repeat-post and bundle factors, got "
            f"{b10['views_lift_pct']:+,.0f}% views at Rs 10,00,000 and {b6['views_lift_pct']:+,.0f}% at Rs 6,00,000. Each figure "
            f"compares {b10['milp_lgbm_cqr']['posts_realized']} posts with {b10['baseline_top_followed']['posts_realized']}, so one "
            "viral or weak post can decide it. We treat these as a sign that the pipeline works on Indian data, not as an expected gain.",
            body_st,
        )
    )

    story.append(
        Paragraph(
            "<b>Mandatory Non-Causal Scope Disclaimer:</b> Validation Check 4 is an <b>observational historical backtest</b> "
            "measuring whether MILP allocates a simulated budget to creators whose subsequent organic posts achieved "
            "higher views and engagement per rupee than a most-followed baseline. Because sponsored integrations differ "
            "from organic posts (ad disclosures, brand creative, paid whitelisting, and conversion outcomes are unobserved), "
            "this validates <b>historical allocation efficiency, not causal advertising ROI or sales lift</b>.",
            box_st,
        )
    )
    story.append(
        Paragraph(
            "<b>Additional Limits & Disclosures:</b> (1) Creator rate cards and campaign briefs are simulated "
            "(<i>pricing_is_simulated=true</i>). (2) Active-creator filtering (&gt;=5 prior, &gt;=3 future posts) is "
            "applied to every strategy but uses future information. (3) YouNiverse view counts were collected in late 2019, so "
            "earlier-post features include views gained after the cutoff. (4) Each campaign covers one category, so Check 4 does "
            "not test brand fit or trends. (5) Campaigns share creators, so the intervals are probably too narrow. (6) No creators were "
            "contacted; all metrics derive from public APIs and CC BY 4.0 / CC0 datasets.",
            body_st,
        )
    )
    story.append(Paragraph("7. References", h1_st))
    story.append(
        Paragraph(
            "[1] Ribeiro, M. H., &amp; West, R. (2021). <i>YouNiverse: Large-Scale Channel and Video Metadata from English YouTube</i> (v1.1, Zenodo 4650046, CC BY 4.0).<br/>"
            "[2] Romano, Y., Patterson, E., &amp; Candes, E. (2019). <i>Conformalized Quantile Regression</i> (NeurIPS; MAPIE implementation).<br/>"
            "[3] Ke, G., et al. (2017). <i>LightGBM: A Highly Efficient Gradient Boosting Decision Tree</i> (NeurIPS).<br/>"
            "[4] Wikimedia Foundation (Analytics Pageviews API, CC0 1.0) &amp; Google Trends (geo=IN attributed CSV exports).",
            body_st,
        )
    )

    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    doc.build(story)

    pdf = pdfium.PdfDocument(str(out_pdf))
    n_pages = len(pdf)
    text_all = "\n".join(pdf[i].get_textpage().get_text_range() for i in range(n_pages))
    pdf.close()

    if n_pages > 5:
        raise RuntimeError(f"PDF exceeded 5-page limit: {n_pages} pages")
    if "@" in text_all:
        raise RuntimeError("Potential raw @handle detected in generated PDF")
    print(f"Built {out_pdf} | pages={n_pages} (strict <=5 verified, zero @handles)")
    return n_pages


if __name__ == "__main__":
    build_pdf()
