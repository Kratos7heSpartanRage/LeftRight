import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  HelpCircle,
  Scale,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  X,
} from "lucide-react";
import { useState } from "react";
import {
  PLAN_S1_BALANCED_10L,
  PLAN_S2_BALANCED_6L,
  PLAN_S3_REACH_10L,
  SIMULATED_DEFAULT_BRIEF,
  TOP_FOLLOWED_BASELINE,
  formatCompact,
  formatInr,
} from "./data/simulatedPlans";
import type { ExcludedCreator, ObjectiveMode, PlanSnapshot } from "./types/campaign";

type Stage = "brief" | "clarify" | "plan";

export default function App() {
  const [stage, setStage] = useState<Stage>("brief");
  const [brief, setBrief] = useState(SIMULATED_DEFAULT_BRIEF);
  const [budgetInr, setBudgetInr] = useState<1000000 | 600000>(1000000);
  const [objective, setObjective] = useState<ObjectiveMode>("balanced");
  const [expandedCreator, setExpandedCreator] = useState<string | null>("cr_in_005");
  const [showBaseline, setShowBaseline] = useState(false);
  const [pushbackCreator, setPushbackCreator] = useState<ExcludedCreator | null>(null);
  const [overrideWarningId, setOverrideWarningId] = useState<string | null>(null);

  const activePlan: PlanSnapshot =
    budgetInr === 600000
      ? PLAN_S2_BALANCED_6L
      : objective === "max_reach"
        ? PLAN_S3_REACH_10L
        : PLAN_S1_BALANCED_10L;

  const isAdaptedFromS1 = budgetInr === 600000;
  const maxViewHigh = Math.max(...activePlan.allocations.map((a) => a.views.high), 1);

  const handleAnalyzeBrief = () => {
    const mentionsBudget = /₹|rs\.?|inr|lakh|lac|crore|\b6l\b|\b10l\b/i.test(brief);
    setStage(mentionsBudget ? "plan" : "clarify");
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* Top Bar */}
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-sm font-semibold leading-tight">Spend It Right</h1>
              <p className="text-[11px] text-slate-500">
                EnCode 2027 · AI-Native Influencer Campaign Planner
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="rounded-full border border-amber-300 bg-amber-50 px-2.5 py-1 text-[11px] font-medium text-amber-800">
              Simulated Verification Mode (12-Creator Benchmark)
            </span>
            {stage !== "brief" && (
              <button
                onClick={() => {
                  setStage("brief");
                  setPushbackCreator(null);
                  setOverrideWarningId(null);
                }}
                className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
              >
                New Brief
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-5 py-8">
        {/* STEP 1: Unclear Goal Entry */}
        {stage === "brief" && (
          <section className="mx-auto max-w-2xl py-8">
            <div className="mb-6 text-center">
              <span className="mb-3 inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
                <ShieldCheck className="h-3.5 w-3.5" />
                One-Way Numerical Firewall Active
              </span>
              <h2 className="text-3xl font-bold tracking-tight text-slate-900">
                Describe your launch goal.
              </h2>
              <p className="mt-2 text-sm text-slate-600">
                No filters or spreadsheets. Three coordinated agents converge into one optimal,
                auditable spending plan — and ask only what is actually missing.
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <label className="mb-2 block text-xs font-medium text-slate-600">
                Plain-language campaign brief
              </label>
              <textarea
                value={brief}
                onChange={(e) => setBrief(e.target.value)}
                rows={4}
                className="w-full resize-none rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-sm text-slate-900 outline-none focus:border-indigo-500 focus:bg-white focus:ring-2 focus:ring-indigo-100"
                placeholder="e.g., Launching a sunscreen for college students in India..."
              />
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                <span className="text-xs text-slate-500">
                  Prices are explicitly simulated across Indian 2026 rate regimes.
                </span>
                <button
                  onClick={handleAnalyzeBrief}
                  className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700"
                >
                  Plan My Campaign
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          </section>
        )}

        {/* STEP 2: Selective Clarification (Only Blocking Question) */}
        {stage === "clarify" && (
          <section className="mx-auto max-w-2xl py-6">
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="mb-4 flex items-center gap-2 text-xs font-medium text-indigo-700">
                <Sparkles className="h-4 w-4" />
                Parsed Intent & Safe Defaults Applied
              </div>
              <div className="flex flex-wrap gap-2">
                {[
                  "Category: beauty_skincare",
                  "Audience: 18–24 college students (IN)",
                  "Platform: YouTube (default)",
                  "Duration: 4 weeks (default)",
                  "Objective: Balanced 50/50",
                  "Suspicious-Engagement Guardrail: ON",
                ].map((chip) => (
                  <span
                    key={chip}
                    className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700"
                  >
                    {chip}
                  </span>
                ))}
              </div>

              <div className="mt-6 rounded-xl border border-indigo-100 bg-indigo-50/70 p-4">
                <p className="text-sm font-semibold text-slate-900">
                  One quick blocking question before running the optimizer:
                </p>
                <p className="mt-1 text-sm text-slate-700">What is your total campaign budget?</p>
                <div className="mt-3.5 flex flex-wrap gap-3">
                  <button
                    onClick={() => {
                      setBudgetInr(1000000);
                      setObjective("balanced");
                      setStage("plan");
                    }}
                    className="rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
                  >
                    ₹10,00,000 (Recommended)
                  </button>
                  <button
                    onClick={() => {
                      setBudgetInr(600000);
                      setObjective("balanced");
                      setStage("plan");
                    }}
                    className="rounded-xl border border-indigo-300 bg-white px-5 py-2.5 text-sm font-semibold text-indigo-700 hover:bg-indigo-50"
                  >
                    ₹6,00,000
                  </button>
                </div>
              </div>
            </div>
          </section>
        )}

        {/* STEP 3: Three-Agent Convergence & Optimal Plan Canvas */}
        {stage === "plan" && (
          <div className="space-y-6">
            {/* Interactive What-If Controls */}
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex flex-wrap items-center gap-3">
                <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Live Budget
                </span>
                <div className="inline-flex rounded-xl border border-slate-200 bg-slate-50 p-1">
                  <button
                    onClick={() => setBudgetInr(1000000)}
                    className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                      budgetInr === 1000000
                        ? "bg-white text-indigo-700 shadow-sm"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    ₹10,00,000
                  </button>
                  <button
                    onClick={() => {
                      setBudgetInr(600000);
                      setObjective("balanced");
                    }}
                    className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                      budgetInr === 600000
                        ? "bg-white text-indigo-700 shadow-sm"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    ₹6,00,000 (Cut −40%)
                  </button>
                </div>

                {budgetInr === 1000000 && (
                  <div className="inline-flex rounded-xl border border-slate-200 bg-slate-50 p-1">
                    <button
                      onClick={() => setObjective("balanced")}
                      className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                        objective === "balanced"
                          ? "bg-white text-slate-900 shadow-sm"
                          : "text-slate-600"
                      }`}
                    >
                      Balanced (50/50)
                    </button>
                    <button
                      onClick={() => setObjective("max_reach")}
                      className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                        objective === "max_reach"
                          ? "bg-white text-slate-900 shadow-sm"
                          : "text-slate-600"
                      }`}
                    >
                      Reach-First (85/15)
                    </button>
                  </div>
                )}
              </div>

              <button
                onClick={() => setShowBaseline((v) => !v)}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold ${
                  showBaseline
                    ? "border-emerald-300 bg-emerald-50 text-emerald-800"
                    : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                <Scale className="h-3.5 w-3.5" />
                {showBaseline ? "Hide Baseline Comparison" : "Compare vs. Most-Followed"}
              </button>
            </div>

            {/* Three-Agent Convergence Strip */}
            <div className="grid gap-3 md:grid-cols-3">
              <div className="rounded-xl border border-slate-200 bg-white p-3.5">
                <div className="flex items-center gap-2 text-xs font-semibold text-indigo-700">
                  <TrendingUp className="h-4 w-4" />
                  Trend Scout (Damped Holt)
                </div>
                <p className="mt-1 text-xs text-slate-600">
                  <span className="font-semibold text-slate-900">spf_pa_testing (+26.0%)</span> and{" "}
                  <span className="font-semibold text-slate-900">
                    invisible_gel_sunscreen (+24.0%)
                  </span>{" "}
                  rising with 80% bootstrap PIs.
                </p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-3.5">
                <div className="flex items-center gap-2 text-xs font-semibold text-emerald-700">
                  <BarChart3 className="h-4 w-4" />
                  Influencer Intel (80% CQR)
                </div>
                <p className="mt-1 text-xs text-slate-600">
                  Predicts calibrated <span className="font-semibold">Low–Med–High</span> view &
                  engagement intervals with downside risk adjustment (λ=0.35).
                </p>
              </div>
              <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3.5">
                <div className="flex items-center gap-2 text-xs font-semibold text-amber-800">
                  <ShieldAlert className="h-4 w-4" />
                  Campaign Auditor (Disagreement Settled)
                </div>
                <p className="mt-1 text-xs text-amber-900">
                  Flagged <span className="font-semibold">CR-06</span> despite +29% trend momentum;
                  hard reliability guardrail overrides predicted reach.
                </p>
              </div>
            </div>

            {/* Grounded Executive Narrative & KPI Strip */}
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-bold text-slate-900">{activePlan.label}</span>
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-medium text-emerald-700">
                    <CheckCircle2 className="h-3 w-3" />
                    HiGHS Optimal ({activePlan.solveTimeMs} ms)
                  </span>
                </div>
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-slate-600">
                  Simulated Pricing · Numerical Firewall Verified
                </span>
              </div>

              <p className="mb-5 rounded-xl bg-slate-50 px-4 py-3 text-sm leading-relaxed text-slate-700">
                {activePlan.executiveSummary}
              </p>

              <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
                <KpiCard
                  label="Allocated Spend"
                  value={formatInr(activePlan.spendInr)}
                  sub={`${activePlan.utilizationPct}% utilized`}
                />
                <KpiCard
                  label="Creators / Posts"
                  value={`${activePlan.creatorsSelected} / ${activePlan.totalPosts}`}
                  sub="Diversified portfolio"
                />
                <KpiCard
                  label="Expected Views (Med)"
                  value={formatCompact(activePlan.views.median)}
                  sub={`${formatCompact(activePlan.views.low)}–${formatCompact(activePlan.views.high)}`}
                />
                <KpiCard
                  label="Expected Eng (Med)"
                  value={formatCompact(activePlan.engagement.median)}
                  sub={`${formatCompact(activePlan.engagement.low)}–${formatCompact(activePlan.engagement.high)}`}
                />
                <KpiCard
                  label="Efficiency (CPM / CPE)"
                  value={`₹${activePlan.cpmInr.toFixed(0)} / ₹${activePlan.cpeInr.toFixed(2)}`}
                  sub={
                    isAdaptedFromS1
                      ? "Δ vs ₹10L: −₹4,00,100 spend"
                      : `Budget cap ${formatInr(activePlan.budgetInr)}`
                  }
                />
              </div>

              {/* Baseline Comparison Banner */}
              {showBaseline && (
                <div className="mt-5 grid gap-3 rounded-xl border border-emerald-200 bg-emerald-50/60 p-4 md:grid-cols-3">
                  <div>
                    <p className="text-[11px] font-semibold uppercase text-emerald-800">
                      vs. Most-Followed Baseline (₹10L)
                    </p>
                    <p className="mt-1 text-xs text-emerald-900">
                      Naive top-followed buys CR-08, CR-06, CR-10, CR-07 (4 creators, ₹9,92,000):{" "}
                      {formatCompact(TOP_FOLLOWED_BASELINE.viewsMedian)} views,{" "}
                      {formatCompact(TOP_FOLLOWED_BASELINE.engMedian)} eng, CPE ₹
                      {TOP_FOLLOWED_BASELINE.cpeInr.toFixed(2)}.
                    </p>
                  </div>
                  <div className="flex items-center gap-4 md:col-span-2 md:justify-end">
                    <DeltaStat label="Median Views" value={`+${TOP_FOLLOWED_BASELINE.viewsGainPct}%`} />
                    <DeltaStat label="Engagement" value={`+${TOP_FOLLOWED_BASELINE.engGainPct}%`} />
                    <DeltaStat label="Cost / Eng" value={`−${TOP_FOLLOWED_BASELINE.cpeDropPct}%`} />
                  </div>
                </div>
              )}
            </div>

            {/* Selected Creators Allocation List */}
            <div className="space-y-3">
              <h3 className="text-sm font-semibold text-slate-900">
                Recommended Allocations ({activePlan.allocations.length} creators)
              </h3>
              {activePlan.allocations.map((c) => {
                const isOpen = expandedCreator === c.creatorId;
                const lowPct = (c.views.low / maxViewHigh) * 100;
                const widthPct = Math.max(((c.views.high - c.views.low) / maxViewHigh) * 100, 4);
                const medPct = (c.views.median / maxViewHigh) * 100;

                return (
                  <div
                    key={c.creatorId}
                    className="rounded-xl border border-slate-200 bg-white shadow-xs transition hover:border-slate-300"
                  >
                    <button
                      onClick={() => setExpandedCreator(isOpen ? null : c.creatorId)}
                      className="flex w-full flex-wrap items-center justify-between gap-4 px-4 py-3.5 text-left"
                    >
                      <div className="min-w-[210px]">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-semibold text-indigo-700">
                            {c.creatorId.toUpperCase()}
                          </span>
                          <span className="text-sm font-semibold text-slate-900">{c.alias}</span>
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium uppercase text-slate-600">
                            {c.tier.replace("_", " ")}
                          </span>
                        </div>
                        <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                          <span className="text-emerald-700">
                            {c.topicSlug} ({c.trendGrowthPct > 0 ? "+" : ""}
                            {c.trendGrowthPct}%)
                          </span>
                          <span>· Fit {c.brandFit.toFixed(2)}</span>
                          <span>· Reliability {c.reliability.toFixed(2)}</span>
                        </div>
                      </div>

                      <div className="hidden w-48 lg:block">
                        <div className="mb-1 flex justify-between text-[10px] text-slate-500">
                          <span>{formatCompact(c.views.low)}</span>
                          <span className="font-semibold text-slate-700">
                            {formatCompact(c.views.median)} med
                          </span>
                          <span>{formatCompact(c.views.high)}</span>
                        </div>
                        <div className="relative h-2 rounded-full bg-slate-100">
                          <div
                            className="absolute top-0 h-2 rounded-full bg-indigo-200"
                            style={{ left: `${lowPct}%`, width: `${widthPct}%` }}
                          />
                          <div
                            className="absolute -top-0.5 h-3 w-1 rounded-full bg-indigo-600"
                            style={{ left: `${medPct}%` }}
                          />
                        </div>
                      </div>

                      <div className="flex items-center gap-4 text-right">
                        <div>
                          <div className="text-sm font-bold text-slate-900">
                            {formatInr(c.spendInr)}
                          </div>
                          <div className="text-[11px] text-slate-500">
                            {c.postsAllocated} post{c.postsAllocated > 1 ? "s" : ""} ·{" "}
                            {c.budgetSharePct}% (sim.)
                          </div>
                        </div>
                        {isOpen ? (
                          <ChevronUp className="h-4 w-4 text-slate-400" />
                        ) : (
                          <ChevronDown className="h-4 w-4 text-slate-400" />
                        )}
                      </div>
                    </button>

                    {isOpen && (
                      <div className="border-t border-slate-100 bg-slate-50/70 px-4 py-3 text-xs text-slate-700">
                        <p className="font-medium text-slate-900">{c.rationale}</p>
                        <ul className="mt-2 space-y-1 text-slate-600">
                          {c.slotMarginalUtility.map((line) => (
                            <li key={line}>• {line}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            {/* Guardrail Exclusion & Pushback Panel */}
            <div className="space-y-3">
              <h3 className="text-sm font-semibold text-slate-900">
                Filtered & Excluded Creators ({activePlan.exclusions.length}) — Click to Push Back
              </h3>
              <div className="grid gap-3 md:grid-cols-2">
                {activePlan.exclusions.map((ex) => (
                  <div
                    key={ex.creatorId}
                    className={`rounded-xl border p-4 ${
                      ex.isAgentDisagreement
                        ? "border-amber-300 bg-amber-50/70"
                        : "border-slate-200 bg-white"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs font-semibold text-slate-700">
                            {ex.creatorId.toUpperCase()}
                          </span>
                          <span className="text-sm font-semibold text-slate-900">{ex.alias}</span>
                          {ex.isAgentDisagreement && (
                            <span className="inline-flex items-center gap-1 rounded-full bg-amber-200/80 px-2 py-0.5 text-[10px] font-semibold text-amber-900">
                              <AlertTriangle className="h-3 w-3" />
                              Agent Disagreement
                            </span>
                          )}
                        </div>
                        <p className="mt-1.5 text-xs text-slate-700">{ex.detail}</p>
                      </div>
                      <button
                        onClick={() => setPushbackCreator(ex)}
                        className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-50"
                      >
                        <HelpCircle className="h-3.5 w-3.5" />
                        Why not?
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </main>

      {/* Pushback / Counterfactual Drawer */}
      {pushbackCreator && (
        <div className="fixed inset-0 z-30 flex justify-end bg-slate-900/30 backdrop-blur-[1px]">
          <div className="flex h-full w-full max-w-md flex-col bg-white p-6 shadow-2xl">
            <div className="flex items-start justify-between border-b border-slate-200 pb-4">
              <div>
                <p className="font-mono text-xs font-semibold text-indigo-700">
                  {pushbackCreator.creatorId.toUpperCase()} · COUNTERFACTUAL SWAP
                </p>
                <h4 className="mt-0.5 text-lg font-bold text-slate-900">
                  {pushbackCreator.alias}
                </h4>
              </div>
              <button
                onClick={() => setPushbackCreator(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="mt-5 flex-1 space-y-4 overflow-y-auto text-sm">
              <div className="rounded-xl bg-slate-50 p-4">
                <p className="text-xs font-semibold uppercase text-slate-500">
                  Why excluded in current plan
                </p>
                <p className="mt-1 text-slate-800">{pushbackCreator.detail}</p>
                <p className="mt-2 text-xs text-slate-500">{pushbackCreator.reviewNote}</p>
              </div>

              <div className="rounded-xl border border-indigo-200 bg-indigo-50/50 p-4">
                <p className="text-xs font-semibold uppercase text-indigo-800">
                  Exact Counterfactual If Forced In
                </p>
                <p className="mt-1.5 text-slate-800">{pushbackCreator.counterfactual.summary}</p>
                <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
                  <div className="rounded-lg bg-white p-2.5">
                    <div className="text-slate-500">Views Delta</div>
                    <div className="font-bold text-emerald-700">
                      +{formatCompact(pushbackCreator.counterfactual.viewsDelta)}
                    </div>
                  </div>
                  <div className="rounded-lg bg-white p-2.5">
                    <div className="text-slate-500">Engagement Delta</div>
                    <div className="font-bold text-rose-700">
                      {formatCompact(pushbackCreator.counterfactual.engDelta)}
                    </div>
                  </div>
                  <div className="rounded-lg bg-white p-2.5">
                    <div className="text-slate-500">New CPM / CPE</div>
                    <div className="font-bold text-slate-900">
                      ₹{pushbackCreator.counterfactual.newCpmInr.toFixed(1)} / ₹
                      {pushbackCreator.counterfactual.newCpeInr.toFixed(2)}
                    </div>
                  </div>
                  <div className="rounded-lg bg-white p-2.5">
                    <div className="text-slate-500">Required Spend</div>
                    <div className="font-bold text-slate-900">
                      {formatInr(pushbackCreator.counterfactual.requiredSpendInr)}
                    </div>
                  </div>
                </div>
              </div>

              {overrideWarningId === pushbackCreator.creatorId && (
                <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                  Override preview noted: in live mode this submits{" "}
                  <code className="font-mono">force_include_creator_ids</code> (and{" "}
                  <code className="font-mono">override_guardrails: true</code> if filtered) to{" "}
                  <code className="font-mono">POST /api/v1/plans/:id/revise</code>.
                </div>
              )}
            </div>

            <div className="mt-4 flex gap-3 border-t border-slate-200 pt-4">
              <button
                onClick={() => setOverrideWarningId(pushbackCreator.creatorId)}
                className={`flex-1 rounded-xl px-4 py-2.5 text-sm font-semibold text-white ${
                  pushbackCreator.exclusionType === "guardrail"
                    ? "bg-amber-600 hover:bg-amber-700"
                    : "bg-indigo-600 hover:bg-indigo-700"
                }`}
              >
                {pushbackCreator.exclusionType === "guardrail"
                  ? "Force Include (Override Guardrail)"
                  : "Force Include in Plan"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function KpiCard({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
      <div className="text-[11px] font-medium text-slate-500">{label}</div>
      <div className="mt-1 text-lg font-bold tracking-tight text-slate-900">{value}</div>
      <div className="mt-0.5 text-[11px] text-slate-500">{sub}</div>
    </div>
  );
}

function DeltaStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="text-right">
      <div className="text-[10px] font-medium uppercase text-emerald-800">{label}</div>
      <div className="text-lg font-bold text-emerald-700">{value}</div>
    </div>
  );
}
