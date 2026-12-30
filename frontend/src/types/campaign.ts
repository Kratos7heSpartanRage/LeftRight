export type ObjectiveMode = "balanced" | "max_reach";
export type AnomalySeverity = "low" | "medium" | "high";

export interface IntervalMetric {
  low: number;
  median: number;
  high: number;
}

export interface CreatorAllocation {
  creatorId: string;
  alias: string;
  tier: "nano" | "micro" | "mid_tier" | "macro";
  postsAllocated: number;
  maxPosts: number;
  spendInr: number;
  budgetSharePct: number;
  views: IntervalMetric;
  engagement: IntervalMetric;
  topicSlug: string;
  trendDirection: "rising" | "stable" | "declining";
  trendGrowthPct: number;
  trendMultiplier: number;
  brandFit: number;
  reliability: number;
  anomalySeverity: AnomalySeverity;
  slotMarginalUtility: string[];
  rationale: string;
}

export interface ExcludedCreator {
  creatorId: string;
  alias: string;
  tier: "nano" | "micro" | "mid_tier" | "macro";
  exclusionType: "guardrail" | "economic_tradeoff";
  isAgentDisagreement?: boolean;
  topicSlug: string;
  trendGrowthPct: number;
  brandFit: number;
  reliability: number;
  anomalySeverity: AnomalySeverity;
  reasonCodes: string[];
  detail: string;
  reviewNote: string;
  counterfactual: {
    requiredSpendInr: number;
    displacedSummary: string;
    viewsDelta: number;
    engDelta: number;
    newCpmInr: number;
    newCpeInr: number;
    summary: string;
  };
}

export interface PlanSnapshot {
  id: string;
  label: string;
  budgetInr: number;
  objectiveMode: ObjectiveMode;
  spendInr: number;
  utilizationPct: number;
  creatorsSelected: number;
  totalPosts: number;
  views: IntervalMetric;
  engagement: IntervalMetric;
  cpmInr: number;
  cpeInr: number;
  solveTimeMs: number;
  allocations: CreatorAllocation[];
  exclusions: ExcludedCreator[];
  executiveSummary: string;
}
