import type { Goal } from "./api";

export const GOALS: Record<Goal, [string, string]> = {
  balanced: ["Balanced", "Views and engagement count equally"],
  max_reach: ["Reach", "As many views as possible"],
  max_engagement: ["Engagement", "More likes and comments"],
  trend_focused: ["Trends", "Lean into rising topics"],
};
