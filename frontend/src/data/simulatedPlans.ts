import type { CreatorAllocation, ExcludedCreator, PlanSnapshot } from "../types/campaign";

/**
 * Simulated Verification Dataset mirroring docs/MATHEMATICAL_SPECS.md §5
 * and docs/API_CONTRACTS.md §2. Explicitly fictional, pseudonymized creator
 * records used strictly until Member 1's anonymized Parquets and Member 2's
 * live FastAPI backend are connected.
 */

export const SIMULATED_DEFAULT_BRIEF =
  "Launching a sunscreen for college students in India — help me plan creators.";

const SHARED_EXCLUSIONS: ExcludedCreator[] = [
  {
    creatorId: "cr_in_006",
    alias: "Viral Beauty Macro (Flag)",
    tier: "macro",
    exclusionType: "guardrail",
    isAgentDisagreement: true,
    topicSlug: "invisible_gel_sunscreen",
    trendGrowthPct: 29.0,
    brandFit: 0.84,
    reliability: 0.42,
    anomalySeverity: "high",
    reasonCodes: ["HIGH_ANOMALY_FLAG", "RELIABILITY_BELOW_MIN"],
    detail:
      "Agent disagreement settled by hard guardrail: Trend Scout (+29.0%) and Brand Fit (0.84) are strong, but Campaign Auditor flagged reliability 0.42 (< 0.75 min) with unusual comment-to-like ratio (0.18% vs 1.90% macro median) and view dispersion (CV 2.45).",
    reviewNote:
      "Derived solely from public post counts; does not constitute proof of inauthentic activity. Manual review recommended prior to contracting.",
    counterfactual: {
      requiredSpendInr: 265000,
      displacedSummary: "CR-03 (2nd post) and CR-09 (2 posts)",
      viewsDelta: 118000,
      engDelta: -14600,
      newCpmInr: 562.4,
      newCpeInr: 9.81,
      summary:
        "Overriding the reliability guardrail adds +118K modeled median views, but exposes 26.5% of budget to unverified dispersion patterns and lowers risk-adjusted engagement efficiency.",
    },
  },
  {
    creatorId: "cr_in_007",
    alias: "Campus Comedy Macro",
    tier: "macro",
    exclusionType: "economic_tradeoff",
    topicSlug: "campus_lifestyle",
    trendGrowthPct: 11.0,
    brandFit: 0.74,
    reliability: 0.88,
    anomalySeverity: "low",
    reasonCodes: ["LOWER_MARGINAL_UTILITY_PER_INR"],
    detail:
      "Eligible under all guardrails, but slot-1 balanced utility per ₹1L (0.0783) ranked below selected skincare educators.",
    reviewNote: "Available immediately under Reach-First objective or manual Force Include.",
    counterfactual: {
      requiredSpendInr: 220000,
      displacedSummary: "CR-04, CR-11, and CR-02's 2nd post",
      viewsDelta: 174200,
      engDelta: -8432,
      newCpmInr: 535.5,
      newCpeInr: 9.23,
      summary:
        "Forcing CR-07 into the ₹10,00,000 plan adds +174,200 median views (lowering CPM to ₹535.50) but sacrifices −8,432 engagements (raising CPE to ₹9.23) by displacing CR-04, CR-11, and CR-02's 2nd post.",
    },
  },
  {
    creatorId: "cr_in_008",
    alias: "Luxury Fashion Vlogs",
    tier: "macro",
    exclusionType: "guardrail",
    topicSlug: "airport_fashion",
    trendGrowthPct: 4.0,
    brandFit: 0.62,
    reliability: 0.86,
    anomalySeverity: "low",
    reasonCodes: ["BRAND_FIT_BELOW_MIN"],
    detail: "Brand fit 0.62 falls below active minimum threshold (0.70) for sunscreen launch.",
    reviewNote: "Primary audience skews toward luxury handbags & travel rather than student skincare.",
    counterfactual: {
      requiredSpendInr: 280000,
      displacedSummary: "CR-02 and CR-04 (2 posts)",
      viewsDelta: 89000,
      engDelta: -21400,
      newCpmInr: 571.0,
      newCpeInr: 10.48,
      summary:
        "Lower topical alignment increases estimated CPE sharply compared with vetted skincare creators.",
    },
  },
  {
    creatorId: "cr_in_010",
    alias: "PC Hardware Benchmarks",
    tier: "macro",
    exclusionType: "guardrail",
    topicSlug: "gpu_benchmarks",
    trendGrowthPct: 2.0,
    brandFit: 0.28,
    reliability: 0.91,
    anomalySeverity: "low",
    reasonCodes: ["BRAND_FIT_BELOW_MIN"],
    detail: "Off-topic creator (brand fit 0.28 < 0.70 minimum).",
    reviewNote: "Reliable channel metrics, filtered strictly on topical relevance.",
    counterfactual: {
      requiredSpendInr: 240000,
      displacedSummary: "CR-03 and CR-11",
      viewsDelta: 102000,
      engDelta: -28500,
      newCpmInr: 566.2,
      newCpeInr: 11.34,
      summary: "High raw follower reach does not translate to relevant skincare audience engagement.",
    },
  },
  {
    creatorId: "cr_in_012",
    alias: "New Grooming Vlogs",
    tier: "micro",
    exclusionType: "guardrail",
    topicSlug: "mens_grooming_spf",
    trendGrowthPct: 16.0,
    brandFit: 0.76,
    reliability: 0.68,
    anomalySeverity: "medium",
    reasonCodes: ["RELIABILITY_BELOW_MIN"],
    detail: "Thin history (3 posts) pushed reliability to 0.68 (< 0.75 active floor).",
    reviewNote: "Wider uncertainty interval; revisit after additional mature posts accrue.",
    counterfactual: {
      requiredSpendInr: 58000,
      displacedSummary: "CR-11 (1 post)",
      viewsDelta: 12000,
      engDelta: -1100,
      newCpmInr: 588.1,
      newCpeInr: 8.64,
      summary: "Minor portfolio impact, excluded conservatively due to limited post history.",
    },
  },
];

const S1_ALLOCATIONS: CreatorAllocation[] = [
  {
    creatorId: "cr_in_005",
    alias: "Dermatology Educator",
    tier: "mid_tier",
    postsAllocated: 2,
    maxPosts: 3,
    spendInr: 313500,
    budgetSharePct: 31.35,
    views: { low: 369800, median: 473000, high: 593400 },
    engagement: { low: 22704, median: 31304, high: 41280 },
    topicSlug: "spf_pa_testing",
    trendDirection: "rising",
    trendGrowthPct: 26.0,
    trendMultiplier: 1.229,
    brandFit: 0.96,
    reliability: 0.97,
    anomalySeverity: "low",
    slotMarginalUtility: [
      "Slot 1: 0.1438 utility / ₹1L — highest efficiency in pool",
      "Slot 2: 0.1035 utility / ₹1L — bundle discount (-10%) offsets diminishing return (0.72×)",
      "Slot 3 skipped: 0.0584 utility / ₹1L and would breach the 35% single-creator cap",
    ],
    rationale:
      "Selected for 2 posts (₹3,13,500) on highest brand fit (0.96), reliability (0.97), and rising 'spf_pa_testing' demand (+26.0%, M=1.229).",
  },
  {
    creatorId: "cr_in_003",
    alias: "Budget Beauty Check",
    tier: "mid_tier",
    postsAllocated: 2,
    maxPosts: 3,
    spendInr: 205200,
    budgetSharePct: 20.52,
    views: { low: 268400, median: 356000, high: 465200 },
    engagement: { low: 17120, median: 23940, high: 32410 },
    topicSlug: "college_skincare",
    trendDirection: "rising",
    trendGrowthPct: 19.0,
    trendMultiplier: 1.162,
    brandFit: 0.91,
    reliability: 0.92,
    anomalySeverity: "low",
    slotMarginalUtility: [
      "Slot 1: 0.1292 utility / ₹1L",
      "Slot 2: 0.0941 utility / ₹1L",
      "Slot 3 skipped: below CR-01 & CR-04 slot-1 marginal utility",
    ],
    rationale: "Core campus skincare reach with consistent engagement and low dispersion.",
  },
  {
    creatorId: "cr_in_002",
    alias: "Minimalist Glow Lab",
    tier: "micro",
    postsAllocated: 2,
    maxPosts: 3,
    spendInr: 148200,
    budgetSharePct: 14.82,
    views: { low: 198600, median: 265400, high: 348900 },
    engagement: { low: 14210, median: 19820, high: 26780 },
    topicSlug: "skincare_routine_india",
    trendDirection: "rising",
    trendGrowthPct: 22.0,
    trendMultiplier: 1.191,
    brandFit: 0.93,
    reliability: 0.94,
    anomalySeverity: "low",
    slotMarginalUtility: [
      "Slot 1: 0.1361 utility / ₹1L",
      "Slot 2: 0.0994 utility / ₹1L",
      "Slot 3 skipped: 0.0569 utility / ₹1L",
    ],
    rationale: "High engagement-per-view micro specialist aligned with humid-weather gel SPF.",
  },
  {
    creatorId: "cr_in_009",
    alias: "Outdoor Fitness Runner",
    tier: "micro",
    postsAllocated: 2,
    maxPosts: 3,
    spendInr: 131100,
    budgetSharePct: 13.11,
    views: { low: 171200, median: 226800, high: 299500 },
    engagement: { low: 10940, median: 15280, high: 20750 },
    topicSlug: "sweatproof_sunscreen",
    trendDirection: "rising",
    trendGrowthPct: 17.5,
    trendMultiplier: 1.148,
    brandFit: 0.85,
    reliability: 0.91,
    anomalySeverity: "low",
    slotMarginalUtility: [
      "Slot 1: 0.1211 utility / ₹1L",
      "Slot 2: 0.0882 utility / ₹1L",
      "Slot 3 skipped: 0.0493 utility / ₹1L",
    ],
    rationale: "Expands audience into outdoor athletes seeking sweat-resistant UV protection.",
  },
  {
    creatorId: "cr_in_001",
    alias: "Campus Skincare Diary",
    tier: "micro",
    postsAllocated: 2,
    maxPosts: 3,
    spendInr: 95000,
    budgetSharePct: 9.5,
    views: { low: 131040, median: 174360, high: 229220 },
    engagement: { low: 9214, median: 12968, high: 17810 },
    topicSlug: "invisible_gel_sunscreen",
    trendDirection: "rising",
    trendGrowthPct: 24.0,
    trendMultiplier: 1.209,
    brandFit: 0.89,
    reliability: 0.9,
    anomalySeverity: "low",
    slotMarginalUtility: [
      "Slot 1: 0.1264 utility / ₹1L",
      "Slot 2: 0.0915 utility / ₹1L",
      "Slot 3 skipped: constrained by budget remainder",
    ],
    rationale: "Rides rising 'invisible_gel_sunscreen' (+24.0%) directly among college audiences.",
  },
  {
    creatorId: "cr_in_004",
    alias: "Hostel Grooming Notes",
    tier: "nano",
    postsAllocated: 2,
    maxPosts: 3,
    spendInr: 62700,
    budgetSharePct: 6.27,
    views: { low: 82400, median: 112600, high: 149500 },
    engagement: { low: 5980, median: 8510, high: 11840 },
    topicSlug: "mens_grooming_spf",
    trendDirection: "rising",
    trendGrowthPct: 16.0,
    trendMultiplier: 1.132,
    brandFit: 0.84,
    reliability: 0.89,
    anomalySeverity: "low",
    slotMarginalUtility: [
      "Slot 1: 0.1180 utility / ₹1L",
      "Slot 2: 0.0861 utility / ₹1L",
      "Slot 3 skipped: marginal utility below remaining cutoff",
    ],
    rationale: "Cost-efficient nano creator capturing emerging men's hostel skincare demand.",
  },
  {
    creatorId: "cr_in_011",
    alias: "Dorm Room Skincare",
    tier: "nano",
    postsAllocated: 1,
    maxPosts: 3,
    spendInr: 42150,
    budgetSharePct: 4.22,
    views: { low: 52600, median: 81400, high: 122000 },
    engagement: { low: 3120, median: 4710, high: 7050 },
    topicSlug: "student_skincare_budget",
    trendDirection: "stable",
    trendGrowthPct: 6.5,
    trendMultiplier: 1.045,
    brandFit: 0.82,
    reliability: 0.84,
    anomalySeverity: "low",
    slotMarginalUtility: [
      "Slot 1: 0.0972 utility / ₹1L — cleanly fills remaining ₹42,150 budget",
      "Slot 2 skipped: exceeds ₹10,00,000 budget cap",
    ],
    rationale: "High-fit nano addition utilizing residual budget to push utilization to 99.78%.",
  },
];

const S2_ALLOCATIONS: CreatorAllocation[] = S1_ALLOCATIONS.filter(
  (c) => c.creatorId !== "cr_in_011"
).map((c) => {
  const keepTwo = c.creatorId === "cr_in_005" || c.creatorId === "cr_in_001";
  const posts = keepTwo ? 2 : 1;
  if (posts === c.postsAllocated) return c;
  return {
    ...c,
    postsAllocated: 1,
    spendInr: Math.round(c.spendInr / 1.9),
    budgetSharePct: Number(((c.spendInr / 1.9 / 600000) * 100).toFixed(2)),
    views: {
      low: Math.round(c.views.low * 0.58),
      median: Math.round(c.views.median * 0.58),
      high: Math.round(c.views.high * 0.58),
    },
    engagement: {
      low: Math.round(c.engagement.low * 0.58),
      median: Math.round(c.engagement.median * 0.58),
      high: Math.round(c.engagement.high * 0.58),
    },
    rationale: `Trimmed from 2 posts to 1 post under ₹6L budget cut to preserve top slot-1 efficiency across 6 vetted creators.`,
  };
});

export const PLAN_S1_BALANCED_10L: PlanSnapshot = {
  id: "pln_01JG4Y2A8C91K",
  label: "Plan v1 — ₹10L Balanced (50/50)",
  budgetInr: 1000000,
  objectiveMode: "balanced",
  spendInr: 997850,
  utilizationPct: 99.78,
  creatorsSelected: 7,
  totalPosts: 13,
  views: { low: 1274040, median: 1689560, high: 2207720 },
  engagement: { low: 83288, median: 116532, high: 157920 },
  cpmInr: 590.6,
  cpeInr: 8.56,
  solveTimeMs: 11.4,
  allocations: S1_ALLOCATIONS,
  exclusions: SHARED_EXCLUSIONS,
  executiveSummary:
    "Allocated ₹9,97,850 (99.78% of budget) across 7 vetted creators and 13 posts, projecting 1.27M–2.21M views (1.69M median) and 83.3K–157.9K engagements (116.5K median). 4 creator(s) were filtered by reliability, brand-fit, or safety guardrails.",
};

export const PLAN_S2_BALANCED_6L: PlanSnapshot = {
  id: "pln_01JG4Y9B1D22M",
  label: "Plan v2 — ₹6L Adapted (50/50)",
  budgetInr: 600000,
  objectiveMode: "balanced",
  spendInr: 597750,
  utilizationPct: 99.63,
  creatorsSelected: 6,
  totalPosts: 8,
  views: { low: 820000, median: 1080000, high: 1410000 },
  engagement: { low: 54000, median: 75620, high: 102600 },
  cpmInr: 553.47,
  cpeInr: 7.9,
  solveTimeMs: 9.8,
  allocations: S2_ALLOCATIONS,
  exclusions: SHARED_EXCLUSIONS,
  executiveSummary:
    "40% budget cut (−₹4,00,100) retains 63.9% of median views and 64.9% of median engagement by trimming lower-marginal 2nd posts and dropping CR-11, improving CPM to ₹553.47 and CPE to ₹7.90.",
};

export const PLAN_S3_REACH_10L: PlanSnapshot = {
  id: "pln_01JG4Z4C3E77R",
  label: "Plan v3 — ₹10L Reach-First (85/15)",
  budgetInr: 1000000,
  objectiveMode: "max_reach",
  spendInr: 989300,
  utilizationPct: 98.93,
  creatorsSelected: 7,
  totalPosts: 10,
  views: { low: 1460000, median: 1960560, high: 2570000 },
  engagement: { low: 78100, median: 109800, high: 149300 },
  cpmInr: 504.59,
  cpeInr: 9.01,
  solveTimeMs: 12.1,
  allocations: [
    ...S1_ALLOCATIONS.slice(0, 5).map((c) => ({ ...c, postsAllocated: 1 })),
    {
      creatorId: "cr_in_007",
      alias: "Campus Comedy Macro",
      tier: "macro",
      postsAllocated: 1,
      maxPosts: 3,
      spendInr: 220000,
      budgetSharePct: 22.0,
      views: { low: 318000, median: 445000, high: 590000 },
      engagement: { low: 15200, median: 22695, high: 31900 },
      topicSlug: "campus_lifestyle",
      trendDirection: "rising",
      trendGrowthPct: 11.0,
      trendMultiplier: 1.084,
      brandFit: 0.74,
      reliability: 0.88,
      anomalySeverity: "low",
      slotMarginalUtility: [
        "Slot 1: pulled into plan once reach weight rises from 50% to 85%",
      ],
      rationale: "Selected under Reach-First objective for +271K median views vs. Balanced S1.",
    },
    S1_ALLOCATIONS[6],
  ],
  exclusions: SHARED_EXCLUSIONS.filter((e) => e.creatorId !== "cr_in_007"),
  executiveSummary:
    "Shifting to Reach-First (85/15) pulls in eligible macro creator CR-07 (Campus Comedy Macro), lifting projected median views by +271K (to 1.96M, CPM ₹504.59) while trading off −6.7K engagements.",
};

export const TOP_FOLLOWED_BASELINE = {
  budgetInr: 1000000,
  spendInr: 992000,
  utilizationPct: 99.2,
  creatorsSelected: 4,
  totalPosts: 4,
  viewsMedian: 1360000,
  engMedian: 59600,
  cpmInr: 730.49,
  cpeInr: 16.64,
  pickedIds: ["cr_in_008", "cr_in_006", "cr_in_010", "cr_in_007"],
  viewsGainPct: 24.4,
  engGainPct: 95.5,
  cpeDropPct: 48.6,
};

export function formatInr(amount: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(amount);
}

export function formatCompact(value: number): string {
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(2)}M`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(1)}K`;
  return String(Math.round(value));
}
