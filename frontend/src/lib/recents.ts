import type { Plan } from "./api";

export interface Recent {
  planId: string;
  brief: string;
  budget: number;
  views: number;
  at: number;
}

const KEY = "spend-it-right.recents";

/** Plans live on the server; this browser only remembers which ones were yours. */
export function readRecents(): Recent[] {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "[]");
  } catch {
    return [];
  }
}

export function remember(plan: Plan, brief: string): void {
  const entry: Recent = {
    planId: plan.plan_id,
    brief,
    budget: plan.summary.budget_inr,
    views: plan.summary.expected_views.median,
    at: Date.now(),
  };
  // One entry per brief: the latest version is the one worth reopening.
  const rest = readRecents().filter((r) => r.brief !== brief);
  try {
    localStorage.setItem(KEY, JSON.stringify([entry, ...rest].slice(0, 6)));
  } catch {
    /* Private browsing: recents are a convenience only. */
  }
}

export function forget(planId: string): Recent[] {
  const rest = readRecents().filter((r) => r.planId !== planId);
  localStorage.setItem(KEY, JSON.stringify(rest));
  return rest;
}
