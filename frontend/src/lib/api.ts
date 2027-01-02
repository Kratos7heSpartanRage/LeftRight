import type { components } from "../api/generated/schema";

type S = components["schemas"];
export type Campaign = S["CampaignResponse"];
export type Plan = S["PlanResponse"];
export type Allocation = S["Allocation"];
export type Exclusion = S["Exclusion"];
export type Patch = Partial<S["PlanPatch"]>;
export type Goal = NonNullable<S["PlanPatch"]["objective_mode"]>;
export type Explain = S["ExplainResponse"];
export type Counterfactual = S["Counterfactual"];
export type Baseline = S["BaselineCompareResponse"];
export type Curve = S["BudgetCurveResponse"];
export type Range = S["Interval"];

export interface RecoveryOption {
  label: string;
  patch: Patch;
}

export interface Problem {
  status: number;
  error_code: string;
  detail: string;
  recovery_patches?: RecoveryOption[];
}

export interface StageEvent {
  stage: "pool" | "trend_scout" | "influencer_intel" | "campaign_auditor" | "guardrails" | "optimizer";
  ms: number;
  creators?: number;
  topics?: number;
  rising?: { topic_slug: string; growth_pct: number }[];
  eligible?: number;
  pool?: number;
  posts?: number;
  degraded?: boolean;
}

export class ApiError extends Error {
  constructor(readonly problem: Problem) {
    super(problem.detail);
  }
}

const ROOT = (import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
const API = `${ROOT}/api/v1`;

async function send(url: string, init?: RequestInit): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(url, init);
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError({
      status: 0,
      error_code: "OFFLINE",
      detail: "We couldn't reach LeftRight right now. Please try again in a moment.",
    });
  }
  if (res.ok) return res;
  const fallback = { status: res.status, error_code: "HTTP_ERROR", detail: "Something went wrong. Try again." };
  throw new ApiError({ ...fallback, ...(await res.json().catch(() => ({}))) });
}

const get = async <T>(path: string, signal?: AbortSignal): Promise<T> =>
  (await send(API + path, { signal })).json();

const post = (path: string, body: unknown, signal?: AbortSignal) =>
  send(API + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });

type Ready = { creators: string; intel_adapter: string };
let ready: Promise<Ready> | undefined;
/** Asked once: the opening scene and the landing page share the answer. A failure is asked again. */
export const getReady = (): Promise<Ready> =>
  (ready ??= send(`${ROOT}/ready`)
    .then((r) => r.json() as Promise<Ready>)
    .catch((e: unknown) => {
      ready = undefined;
      throw e;
    }));

export const parseBrief = async (
  brief: string,
  clarifications?: S["Clarifications"],
): Promise<Campaign> => (await post("/campaigns/parse", { brief, clarifications })).json();

export const getCampaign = (id: string) => get<Campaign>(`/campaigns/${id}`);
export const getPlan = (id: string) => get<Plan>(`/plans/${id}`);
export const getCurve = (id: string) => get<Curve>(`/plans/${id}/budget-curve`);
export const explain = (plan: string, creator: string) =>
  get<Explain>(`/plans/${plan}/explain/${creator}`);

export const revise = async (
  id: string,
  change: { patch?: Patch; revision_prompt?: string },
  signal?: AbortSignal,
): Promise<Plan> => (await post(`/plans/${id}/revise`, change, signal)).json();

export const compare = async (id: string): Promise<Baseline> =>
  (await post("/evaluations/baseline-compare", { plan_id: id })).json();

/** Generate a plan, reporting each backend stage as it finishes. */
export async function streamPlan(
  campaignId: string,
  override: Patch | undefined,
  onStage: (e: StageEvent) => void,
): Promise<string> {
  const res = await post(`/campaigns/${campaignId}/plans/stream`, {
    override_constraints: override ?? null,
  });
  const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop()!;
    for (const block of blocks) {
      const [head, body] = block.split("\ndata: ");
      const data = JSON.parse(body);
      if (head === "event: stage") onStage(data);
      else if (head === "event: problem") throw new ApiError(data);
      else if (head === "event: done") return data.plan_id;
    }
  }
  throw new ApiError({
    status: 0,
    error_code: "STREAM_ENDED",
    detail: "The connection dropped before your plan was ready. Try again.",
  });
}

export const asProblem = (e: unknown): Problem =>
  e instanceof ApiError
    ? e.problem
    : { status: 0, error_code: "UNEXPECTED", detail: "Something went wrong. Try again." };

/** Merge changes the way the server does: lists add up, single values replace. */
export const merge = (a: Patch, b: Patch): Patch => ({
  ...a,
  ...b,
  force_include_creator_ids: [...(a.force_include_creator_ids ?? []), ...(b.force_include_creator_ids ?? [])],
  force_exclude_creator_ids: [...(a.force_exclude_creator_ids ?? []), ...(b.force_exclude_creator_ids ?? [])],
});
