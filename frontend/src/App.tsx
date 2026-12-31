import { ArrowRight, Plus, Redo2, Undo2, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Blocks } from "./components/Blocks";
import { BudgetCurve } from "./components/BudgetCurve";
import { Creators, RangeBar } from "./components/Creators";
import { Checks } from "./components/Checks";
import { DecisionMap } from "./components/DecisionMap";
import { Dock } from "./components/Dock";
import { Example } from "./components/Example";
import { Field } from "./components/Field";
import { NotPicked, WhyNot } from "./components/NotPicked";
import { Versus } from "./components/Versus";
import { calm, useTween } from "./hooks/useTween";
import {
  ApiError,
  getCampaign,
  getCurve,
  getPlan,
  getReady,
  parseBrief,
  revise,
  streamPlan,
  type Campaign,
  type Curve,
  type Exclusion,
  type Goal,
  type Patch,
  type Plan,
  type Problem,
  type StageEvent,
} from "./lib/api";
import { alias, count, plural, rupees, sentence, shortRupees, words } from "./lib/format";
import { forget, readRecents, remember } from "./lib/recents";

const EXAMPLES: [string, string][] = [
  ["Sunscreen, ₹10 lakh", "Launching a premium sunscreen for college students in India. Budget ₹10 lakh."],
  ["Earbuds, ₹8 lakh", "Promote budget wireless earbuds to students. We have ₹8 lakh."],
  ["Web series, ₹12 lakh", "A new comedy web series, and we want as many views as possible for ₹12 lakh."],
  ["Protein powder", "Protein powder for people who work out at home"],
];
const GOALS: Record<Goal, [string, string]> = {
  balanced: ["Balanced", "Views and engagement count equally"],
  max_reach: ["Reach", "As many views as possible"],
  max_engagement: ["Engagement", "More likes and comments"],
  trend_focused: ["Trends", "Lean into rising topics"],
};
/** How many dots to draw until the real size of the pool is known. */
const DOTS = 780;
const GEO: Record<string, string> = { IN: "India", GLOBAL: "Anywhere" };

type Stages = Partial<Record<StageEvent["stage"], StageEvent>>;
type View = "home" | "working" | "plan";

const asProblem = (e: unknown): Problem =>
  e instanceof ApiError
    ? e.problem
    : { status: 0, error_code: "UNEXPECTED", detail: "Something went wrong. Try again." };

/** Merge changes the way the server does: lists add up, single values replace. */
const merge = (a: Patch, b: Patch): Patch => ({
  ...a,
  ...b,
  force_include_creator_ids: [...(a.force_include_creator_ids ?? []), ...(b.force_include_creator_ids ?? [])],
  force_exclude_creator_ids: [...(a.force_exclude_creator_ids ?? []), ...(b.force_exclude_creator_ids ?? [])],
});

const planIdFromUrl = () => location.hash.match(/^#\/plan\/([\w-]+)$/)?.[1];

export default function App() {
  const [view, setView] = useState<View>(planIdFromUrl() ? "working" : "home");
  const [brief, setBrief] = useState("");
  const [campaign, setCampaign] = useState<Campaign | null>(null);
  const [stages, setStages] = useState<Stages>({});
  const [versions, setVersions] = useState<Plan[]>([]);
  const [index, setIndex] = useState(0);
  const [problem, setProblem] = useState<{ p: Problem; retry?: (patch: Patch) => void } | null>(null);
  const [pool, setPool] = useState<{ n: number; simulated: boolean } | null>(null);
  const [arriving, setArriving] = useState(false);
  const run = useRef(0);

  useEffect(() => {
    getReady()
      .then((r) => setPool({ n: +r.creators, simulated: r.intel_adapter === "mock" }))
      .catch(() => {});
  }, []);

  const open = useCallback(async (id: string) => {
    const mine = ++run.current;
    setProblem(null);
    setStages({});
    setView("working");
    try {
      const plan = await getPlan(id);
      const c = await getCampaign(plan.campaign_id);
      if (mine !== run.current) return;
      setCampaign(c);
      setBrief(c.raw_brief);
      setVersions([plan]);
      setArriving(false);
      setIndex(0);
      setView("plan");
    } catch (e) {
      if (mine !== run.current) return;
      setProblem({ p: asProblem(e) });
      setView("home");
      history.replaceState(null, "", " ");
    }
  }, []);

  const home = useCallback(() => {
    run.current++;
    if (location.hash) history.pushState(null, "", location.pathname);
    setView("home");
    setCampaign(null);
    setProblem(null);
    scrollTo(0, 0);
  }, []);

  useEffect(() => {
    const sync = () => {
      const id = planIdFromUrl();
      if (id) void open(id);
      else home();
    };
    if (planIdFromUrl()) sync();
    addEventListener("popstate", sync);
    return () => removeEventListener("popstate", sync);
  }, [open, home]);

  const generate = async (c: Campaign, override?: Patch) => {
    const mine = ++run.current;
    setProblem(null);
    setStages({});
    setView("working");
    try {
      const id = await streamPlan(c.campaign_id, override, (e) => {
        if (mine === run.current) setStages((s) => ({ ...s, [e.stage]: e }));
      });
      const [plan] = await Promise.all([
        getPlan(id),
        // Let the chosen dots finish growing; the plan is loading meanwhile.
        new Promise((r) => setTimeout(r, calm() ? 0 : 1100)),
      ]);
      if (mine !== run.current) return;
      remember(plan, c.raw_brief);
      history.pushState(null, "", `#/plan/${plan.plan_id}`);
      scrollTo(0, 0);
      setVersions([plan]);
      setArriving(true);
      setIndex(0);
      setView("plan");
    } catch (e) {
      if (mine !== run.current) return;
      setProblem({ p: asProblem(e), retry: (patch) => void generate(c, merge(override ?? {}, patch)) });
      setView("home");
    }
  };

  const submit = async (text: string, answers?: { budget_inr?: number; product_category?: string }) => {
    const mine = ++run.current;
    setProblem(null);
    try {
      const c = await parseBrief(text, answers as Parameters<typeof parseBrief>[1]);
      if (mine !== run.current) return;
      setCampaign(c);
      if (c.status === "ready_to_optimize") await generate(c);
    } catch (e) {
      if (mine === run.current) setProblem({ p: asProblem(e) });
    }
  };

  const addVersion = (plan: Plan) => {
    setVersions((v) => [...v.slice(0, index + 1), plan]);
    setIndex(index + 1);
    remember(plan, campaign!.raw_brief);
    history.replaceState(null, "", `#/plan/${plan.plan_id}`);
  };
  const goTo = (i: number) => {
    setIndex(i);
    history.replaceState(null, "", `#/plan/${versions[i].plan_id}`);
  };

  if (view === "plan" && campaign && versions[index])
    return (
      <PlanView
        campaign={campaign}
        versions={versions}
        index={index}
        arriving={arriving}
        pool={pool?.n}
        onVersion={goTo}
        onNew={addVersion}
        onHome={() => (setBrief(""), home())}
      />
    );
  const working = view === "working";
  return (
    <>
      <div className="field stage">
        {/* One canvas for both screens, so the ₹ itself becomes the creators being checked. */}
        <Field
          mode={working ? "working" : "home"}
          total={pool?.n || DOTS}
          eligible={stages.guardrails?.eligible}
          chosen={stages.optimizer?.creators}
        />
        {working ? (
          <Working brief={brief} stages={stages} onCancel={home} />
        ) : (
          <Home
            brief={brief}
            setBrief={(b) => (setBrief(b), setCampaign(null), setProblem(null))}
            campaign={campaign}
            problem={problem}
            pool={pool}
            onSubmit={submit}
            onOpen={(id) => (history.pushState(null, "", `#/plan/${id}`), void open(id))}
          />
        )}
      </div>
      {!working && (
        <>
          <Example />
          <Checks />
          <footer className="band about closing">
            <div>
              <h2>What this can't tell you</h2>
              <ul>
                <li>What a creator will actually charge. Prices here are simulated.</li>
                <li>How many people will buy. It forecasts views and engagement, not sales.</li>
                <li>An exact number. View counts swing a lot, so you always see the range.</li>
              </ul>
            </div>
            <button
              className="main"
              onClick={() => {
                scrollTo({ top: 0, behavior: calm() ? "auto" : "smooth" });
                document.getElementById("brief")?.focus({ preventScroll: true });
              }}
            >
              Describe your launch
              <ArrowRight size={20} aria-hidden="true" />
            </button>
          </footer>
        </>
      )}
    </>
  );
}

function Trouble({ p, retry, onClose }: { p: Problem; retry?: (patch: Patch) => void; onClose?: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => box.current?.focus(), [p]);
  const options = retry ? (p.recovery_patches ?? []) : [];
  return (
    <div className="trouble" role="alert" tabIndex={-1} ref={box}>
      <p>{p.detail}</p>
      {onClose && (
        <button className="x" aria-label="Dismiss" onClick={onClose}>
          <X size={18} aria-hidden="true" />
        </button>
      )}
      {options.length > 0 && (
        <>
          <p className="muted">Each of these has been checked and would work:</p>
          <div className="picks">
            {options.map((o) => (
              <button key={o.label} onClick={() => retry!(o.patch)}>
                {o.label.replace("creator(s)", "creators").replace(/₹([\d,]+)/, (_, n) => rupees(+n.replaceAll(",", "")))}
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

interface HomeProps {
  brief: string;
  setBrief: (b: string) => void;
  campaign: Campaign | null;
  problem: { p: Problem; retry?: (patch: Patch) => void } | null;
  pool: { n: number; simulated: boolean } | null;
  onSubmit: (brief: string, answers?: { budget_inr?: number; product_category?: string }) => Promise<void>;
  onOpen: (id: string) => void;
}

function Home({ brief, setBrief, campaign, problem, pool, onSubmit, onOpen }: HomeProps) {
  const [recents, setRecents] = useState(readRecents);
  const [busy, setBusy] = useState(false);
  const [answers, setAnswers] = useState<{ budget_inr?: number; product_category?: string }>({});
  const input = useRef<HTMLTextAreaElement>(null);
  const questions = campaign?.status === "needs_clarification" ? campaign.follow_up_questions : [];

  const go = async (next = answers) => {
    if (!brief.trim()) return input.current?.focus();
    setBusy(true);
    await onSubmit(brief.trim(), next);
    setBusy(false);
  };
  const answer = (field: string, value: string | number) => {
    const next = { ...answers, [field]: value };
    setAnswers(next);
    if (questions.every((q) => q.field in next)) void go(next);
  };

  return (
    <main className="home">
      <div className="ask-side">
        <p className="mark">Spend It Right</p>
        <h1>Know which creators deserve your budget</h1>
        <p className="lead">Describe your launch. You get one plan: who to pay, how much, and why.</p>
        <form
          className="brief"
          onSubmit={(e) => {
            e.preventDefault();
            void go();
          }}
        >
          <label htmlFor="brief" className="sr">
            Your launch, in your own words
          </label>
          <textarea
            id="brief"
            ref={input}
            autoFocus
            rows={3}
            maxLength={2000}
            value={brief}
            placeholder="A sunscreen for college students. We have ₹10 lakh."
            onChange={(e) => (setBrief(e.target.value), setAnswers({}))}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                void go();
              }
            }}
          />
          {questions.map((q) => (
            <fieldset key={q.field} className="question">
              <legend>{q.question}</legend>
              <div className="picks">
                {q.options.map((o) => (
                  <button
                    key={o}
                    type="button"
                    aria-pressed={answers[q.field] === o}
                    onClick={() => answer(q.field, o)}
                  >
                    {typeof o === "number" ? rupees(o) : sentence(o)}
                  </button>
                ))}
                {q.field === "budget_inr" && <OtherBudget onPick={(n) => answer("budget_inr", n)} />}
              </div>
            </fieldset>
          ))}
          {questions.length === 0 && (
            <button className="main" disabled={busy}>
              {busy ? "Reading your brief…" : "Make my plan"}
              <ArrowRight size={20} aria-hidden="true" />
            </button>
          )}
        </form>
        {problem && <Trouble {...problem} />}
        {!brief && (
          <div className="examples">
            <span>Try</span>
            {EXAMPLES.map(([label, text]) => (
              <button key={label} onClick={() => (setBrief(text), input.current?.focus())}>
                {label}
              </button>
            ))}
          </div>
        )}
        {recents.length > 0 && !brief && (
          <section className="recents">
            <h2>Pick up where you left off</h2>
            <ul>
              {recents.map((r) => (
                <li key={r.planId}>
                  <button onClick={() => onOpen(r.planId)}>
                    <b>{r.brief}</b>
                    <small>
                      {shortRupees(r.budget)} for about {count(r.views)} views
                    </small>
                  </button>
                  <button className="x" aria-label={`Remove “${r.brief}” from this list`} onClick={() => setRecents(forget(r.planId))}>
                    <X size={18} aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
      {pool && (
        <p className="foot">
          <b>Every dot is one of {plural(pool.n, "creator")}.</b> Only a few should get your money.
          {pool.simulated && " Demo mode: these creators are invented."}
        </p>
      )}
    </main>
  );
}

function OtherBudget({ onPick }: { onPick: (n: number) => void }) {
  const [lakh, setLakh] = useState("");
  const value = Math.round(+lakh * 1e5);
  const ok = value >= 50_000 && value <= 5e7;
  return (
    <span className="other">
      ₹
      <input
        id="other-budget"
        inputMode="decimal"
        aria-label="Another budget, in lakh"
        placeholder="Other"
        value={lakh}
        onChange={(e) => setLakh(e.target.value.replace(/[^\d.]/g, ""))}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            if (ok) onPick(value);
          }
        }}
      />
      lakh
      <button type="button" disabled={!ok} onClick={() => onPick(value)}>
        Use
      </button>
    </span>
  );
}

function Working({ brief, stages, onCancel }: { brief: string; stages: Stages; onCancel: () => void }) {
  const { pool, influencer_intel: intel, trend_scout: trend, campaign_auditor: audit, guardrails, optimizer } = stages;
  const rising = trend?.rising?.[0];
  const steps: [string, string | null, number?][] = [
    ["Forecasting views", intel ? `${plural(intel.creators ?? 0, "creator")} forecast${intel.degraded ? " from saved results" : ""}` : null, intel?.ms],
    [
      "Reading topic trends",
      trend
        ? rising
          ? `${plural(trend.topics!, "topic")} read, ${words(rising.topic_slug)} rising fastest`
          : `${plural(trend.topics!, "topic")} read, none rising sharply`
        : null,
      trend?.ms,
    ],
    ["Checking fit and reliability", audit ? (guardrails ? `${guardrails.eligible} are right for this launch` : "Checked everyone") : null, audit?.ms],
    ["Fitting the budget", optimizer ? `${plural(optimizer.creators!, "creator")}, ${plural(optimizer.posts!, "post")}` : null, optimizer?.ms],
  ];
  return (
    <main className="working" aria-busy="true">
      <div className="column">
        <h1>{pool?.creators ? `Choosing from ${plural(pool.creators, "creator")}` : "Opening your plan"}</h1>
        {brief && <p className="lead">{brief}</p>}
        {pool && (
          <ol className="steps" aria-live="polite">
            {steps.map(([label, done, ms]) => (
              <li key={label} data-done={done !== null}>
                {done ?? label}
                {done && ms !== undefined && <small>{(ms / 1000).toFixed(1)} s</small>}
              </li>
            ))}
          </ol>
        )}
        <button className="quiet" onClick={onCancel}>
          Go back
        </button>
      </div>
    </main>
  );
}

interface PlanProps {
  campaign: Campaign;
  versions: Plan[];
  index: number;
  /** True when this plan was just made, so its story is worth playing. */
  arriving: boolean;
  pool?: number;
  onVersion: (i: number) => void;
  onNew: (p: Plan) => void;
  onHome: () => void;
}

function PlanView({ campaign, versions, index, arriving, pool, onVersion, onNew, onHome }: PlanProps) {
  const plan = versions[index];
  const s = plan.summary;
  const [preview, setPreview] = useState<{ budget: number; views: number } | null>(null);
  const [curves, setCurves] = useState<Record<string, Curve>>({});
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<{ p: Problem; retry?: (patch: Patch) => void } | null>(null);
  const [active, setActive] = useState<string | null>(null);
  const [openRow, setOpenRow] = useState<string | null>(null);
  const goal = plan.objective_mode ?? campaign.campaign_spec.objective?.mode;
  const [asking, setAsking] = useState<Exclusion | null>(null);
  const [said, setSaid] = useState("");
  const [copied, setCopied] = useState(false);
  const request = useRef<AbortController>(undefined);

  const blocks = useMemo(
    () =>
      plan.allocations.map((a) => ({
        id: a.creator_id,
        name: alias(a.display_alias),
        spend: a.allocated_spend_inr,
        posts: a.posts_allocated,
      })),
    [plan],
  );
  const pointed = plan.allocations.find((a) => a.creator_id === active);

  // Once the headline scrolls away, the bar carries the two numbers that matter.
  const headline = useRef<HTMLHeadingElement>(null);
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const io = new IntersectionObserver(([e]) => setScrolled(!e.isIntersecting), { rootMargin: "-64px 0px 0px" });
    io.observe(headline.current!);
    return () => io.disconnect();
  }, []);

  // A budget change moves along the same curve; anything else needs a new one.
  const [curveOf, setCurveOf] = useState<Record<string, string>>({});
  const curveId = curveOf[plan.plan_id] ?? plan.plan_id;
  const curve = curves[curveId] ?? null;
  useEffect(() => {
    if (curve) return;
    let live = true;
    getCurve(curveId)
      .then((c) => live && setCurves((m) => ({ ...m, [curveId]: c })))
      .catch(() => {}); // The goal buttons and text box still work without it.
    return () => {
      live = false;
    };
  }, [curveId, curve]);

  const change = async (body: { patch?: Patch; revision_prompt?: string }, done?: () => void) => {
    request.current?.abort();
    const mine = (request.current = new AbortController());
    setBusy(true);
    setProblem(null);
    setSaid("");
    try {
      const next = await revise(plan.plan_id, body, mine.signal);
      const keys = Object.entries(body.patch ?? {}).filter(([, v]) => (Array.isArray(v) ? v.length : v != null));
      const budgetOnly = !body.revision_prompt && keys.length === 1 && keys[0][0] === "budget_inr";
      if (budgetOnly) setCurveOf((m) => ({ ...m, [next.plan_id]: curveId }));
      onNew(next);
      setSaid((body.revision_prompt ? understoodAs(next) : "") + describe(next, plan));
      done?.();
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") return;
      setProblem({
        p: asProblem(e),
        // Keep what was asked for: the fix goes on top of it.
        retry: (fix) =>
          void change({ ...body, patch: merge(body.patch ?? {}, fix) }, done),
      });
    } finally {
      if (request.current === mine) {
        setBusy(false);
        setPreview(null);
      }
    }
  };

  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => setProblem(null), [plan]);
  useEffect(() => {
    const keys = (e: KeyboardEvent) => {
      const typing = (e.target as HTMLElement).matches?.("input:not([type=range]), textarea");
      if (typing || !(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== "z") return;
      const to = index + (e.shiftKey ? 1 : -1);
      if (versions[to]) {
        e.preventDefault();
        onVersion(to);
        setSaid("");
      }
    };
    addEventListener("keydown", keys);
    return () => removeEventListener("keydown", keys);
  }, [index, versions, onVersion]);

  const budget = useTween(preview?.budget ?? s.budget_inr, preview ? 0 : 500);
  const views = useTween(preview?.views ?? s.expected_views.median, preview ? 0 : 700);
  const step = (by: number) => (onVersion(index + by), setSaid(""));
  const fresh = new Set(plan.delta_vs_parent?.creators_added ?? []);
  const flags = plan.provenance_flags;

  const pick = (id: string) => {
    setOpenRow(id);
    document.getElementById(`c-${id}`)?.scrollIntoView({ behavior: calm() ? "auto" : "smooth", block: "center" });
  };
  const spec = campaign.campaign_spec;
  const minFit = spec.constraints?.min_brand_fit ?? 0.7;
  const minSteady = spec.constraints?.min_reliability ?? 0.75;
  const less = Math.max(Math.round((s.budget_inr * 0.6) / 1e5), 1);
  const biggest = plan.allocations[0] && alias(plan.allocations[0].display_alias);
  const ideas = [
    s.budget_inr > 2e5 && `Cut it to ₹${less} lakh`,
    goal === "max_reach" ? "Focus on engagement" : "Focus on reach",
    s.creators_selected > 4 && `Use at most ${s.creators_selected - 1} creators`,
    biggest?.includes("#") && `Drop ${biggest}`,
  ].filter(Boolean) as string[];
  const understood = [
    spec.product_category && sentence(spec.product_category),
    spec.target_audience?.persona !== "general_consumers" && spec.target_audience?.persona && sentence(spec.target_audience.persona),
    GEO[spec.target_audience?.geo_country ?? ""],
    plural(spec.campaign_duration_weeks ?? 4, "week"),
  ].filter(Boolean) as string[];

  return (
    <div className="plan">
      <header className="top">
        <button className="mark" onClick={onHome}>
          Spend It Right
        </button>
        <p className="glance" data-on={scrolled} aria-hidden="true">
          <b>{rupees(Math.round(budget / 1000) * 1000)}</b> for about {count(views)} views
        </p>
        <div className="history" role="group" aria-label="Versions of this plan">
          {versions.length > 1 && (
            <>
              <button aria-label="Undo" title="Undo (Ctrl+Z)" disabled={index === 0} onClick={() => step(-1)}>
                <Undo2 size={19} aria-hidden="true" />
              </button>
              <button
                aria-label="Redo"
                title="Redo (Ctrl+Shift+Z)"
                disabled={index === versions.length - 1}
                onClick={() => step(1)}
              >
                <Redo2 size={19} aria-hidden="true" />
              </button>
            </>
          )}
          {versions.length > 1 &&
            versions.map((v, i) => (
              <button
                key={v.plan_id}
                aria-pressed={i === index}
                onClick={() => (onVersion(i), setSaid(""))}
                title={`Version ${i + 1}: ${rupees(v.summary.budget_inr)}, about ${count(v.summary.expected_views.median)} views`}
              >
                {i + 1}
              </button>
            ))}
        </div>
        <button className="new" onClick={onHome}>
          <Plus size={18} aria-hidden="true" />
          New plan
        </button>
      </header>

      <main data-busy={busy}>
        <section className="field band headline">
          <div className="hero">
            <div className="verdict">
              <p className="brief-line">{campaign.raw_brief}</p>
              <h1 ref={headline}>
                <span>{rupees(Math.round(budget / 1000) * 1000)} could bring about</span> {count(views)} views
              </h1>
              <div className="likely">
                <RangeBar range={s.expected_views} max={s.expected_views.high} colour="var(--mint)" />
                <p>
                  <span>{count(s.expected_views.low)} at the low end</span>
                  <span>{count(s.expected_views.high)} at the high end</span>
                </p>
              </div>
              <p className="lead">
                {preview
                  ? "Let go to rebuild the plan at this budget."
                  : `${plural(s.creators_selected, "creator")}, ${plural(s.total_posts, "post")}, over ${plural(campaign.campaign_spec.campaign_duration_weeks ?? 4, "week")}.`}
              </p>
            </div>
            <DecisionMap
              plan={plan}
              minFit={minFit}
              minSteady={minSteady}
              pool={pool}
              play={arriving && versions.length === 1}
              active={active}
              onHover={setActive}
              onPick={pick}
              onAsk={setAsking}
            />
          </div>
          <h2>Where every rupee goes</h2>
          <Blocks items={blocks} unspent={s.unspent_inr} active={active} onHover={setActive} onPick={pick} />
          <p className="pointed">
            {pointed ? (
              <>
                <b>{alias(pointed.display_alias)}</b> gets {rupees(pointed.allocated_spend_inr)} for{" "}
                {plural(pointed.posts_allocated, "post")}, about {count(pointed.predicted_views.median)} views
              </>
            ) : (
              "Each block is one creator's share, drawn to scale. Select one to see why."
            )}
          </p>
        </section>

        <section className="band shape">
          <div>
            <h2>Try another budget</h2>
            <BudgetCurve
              key={curveId}
              curve={curve}
              budget={s.budget_inr}
              views={s.expected_views.median}
              busy={busy}
              onPreview={setPreview}
              onCommit={(b) => void change({ patch: { budget_inr: b } })}
            />
          </div>
          <div>
            <h2>What matters most?</h2>
            <div className="goals" role="group" aria-label="Goal">
              {(Object.keys(GOALS) as Goal[]).map((g) => (
                <button
                  key={g}
                  aria-pressed={goal === g}
                  onClick={() => goal !== g && void change({ patch: { objective_mode: g } })}
                >
                  <b>{GOALS[g][0]}</b>
                  <small>{GOALS[g][1]}</small>
                </button>
              ))}
            </div>
          </div>
        </section>

        <section className="band">
          <div className="title-row">
            <h2>Who gets the money</h2>
            <div>
              <button
                className="quiet"
                onClick={() =>
                  void navigator.clipboard.writeText(location.href).then(() => {
                    setCopied(true);
                    setTimeout(() => setCopied(false), 1800);
                  })
                }
              >
                {copied ? "Link copied" : "Copy link"}
              </button>
              <button className="quiet" onClick={() => download(plan)}>
                Download as CSV
              </button>
            </div>
          </div>
          <Creators
            allocations={plan.allocations}
            open={openRow}
            active={active}
            fresh={fresh}
            onHover={setActive}
            onToggle={(id) => setOpenRow(openRow === id ? null : id)}
            onDrop={(id) => void change({ patch: { force_exclude_creator_ids: [id] } })}
          />
        </section>

        <Versus plan={plan} />

        <section className="band">
          <h2>Who didn't make it</h2>
          <p className="muted">
            {plural(plan.exclusions.length, "creator")} were considered and left out. Ask about anyone, or add them back.
          </p>
          <NotPicked
            plan={plan}
            onAsk={setAsking}
          />
        </section>

        <footer className="band about">
          <div>
            <h2>What I understood</h2>
            <p>{understood.join(", ")}.</p>
            <ul>
              {campaign.inferred_defaults
                .filter((d) => d.field !== "platforms")
                .map((d) => (
                  <li key={d.field}>{d.reason}</li>
                ))}
            </ul>
          </div>
          <div>
            <h2>What to keep in mind</h2>
            <ul>
              <li>Prices are simulated from follower counts. Real quotes will differ.</li>
              <li>View forecasts come from ordinary posts, not paid ones, and don't predict sales.</li>
              <li>
                {flags.creators_are_simulated
                  ? "These creators are invented for the demo."
                  : "Creators are real YouTube channels, shown without their names."}
              </li>
              {flags.trends_simulated && <li>Topic trends are simulated.</li>}
              {(flags.degraded_agents ?? []).length > 0 && (
                <li>Part of the analysis was unavailable, so this plan uses saved or cautious estimates.</li>
              )}
              {(flags.relaxed_defaults ?? []).includes("min_rising_topic_budget_share") && (
                <li>Too few suitable creators cover rising topics, so the plan doesn't insist on them.</li>
              )}
            </ul>
          </div>
        </footer>
      </main>
      <Dock
        busy={busy}
        said={said}
        trouble={problem && <Trouble {...problem} onClose={() => setProblem(null)} />}
        ideas={ideas}
        onSay={(text, done) => void change({ revision_prompt: text }, done)}
        onUndo={index > 0 ? () => step(-1) : undefined}
        onDismiss={() => setSaid("")}
      />
      {asking && (
        <WhyNot
          key={asking.creator_id}
          plan={plan}
          minFit={minFit}
          minSteady={minSteady}
          creator={asking}
          onClose={() => setAsking(null)}
          onInclude={(override) => {
            setAsking(null);
            void change({ patch: { force_include_creator_ids: [asking.creator_id], override_guardrails: override } });
          }}
        />
      )}
    </div>
  );
}

/** Say back what a typed request was taken to mean, so nothing is dropped silently. */
function understoodAs(plan: Plan): string {
  const c = plan.changes;
  if (!c) return "";
  const parts = [
    c.budget_inr && `a ${rupees(c.budget_inr)} budget`,
    c.objective_mode && `${GOALS[c.objective_mode][0].toLowerCase()} first`,
    c.min_creators && c.min_creators === c.max_creators
      ? `exactly ${plural(c.min_creators, "creator")}`
      : [
          c.min_creators && `at least ${plural(c.min_creators, "creator")}`,
          c.max_creators && `at most ${plural(c.max_creators, "creator")}`,
        ]
          .filter(Boolean)
          .join(", "),
    c.force_include_creator_ids?.length && `${plural(c.force_include_creator_ids.length, "creator")} added`,
    c.force_exclude_creator_ids?.length && `${plural(c.force_exclude_creator_ids.length, "creator")} removed`,
  ].filter(Boolean);
  return `I heard: ${parts.join(", ")}. `;
}

function describe(next: Plan, old: Plan): string {
  const d = next.delta_vs_parent;
  if (!d) return "";
  const names = new Map([...old.allocations, ...next.allocations].map((a) => [a.creator_id, alias(a.display_alias)]));
  const list = (ids: string[]) =>
    ids.length > 2 ? plural(ids.length, "creator") : ids.map((i) => names.get(i) ?? i).join(" and ");
  const parts = [
    d.creators_added.length && `${list(d.creators_added)} joined`,
    d.creators_dropped.length && `${list(d.creators_dropped)} left`,
  ].filter(Boolean);
  const change = d.views_median_delta;
  const effect =
    Math.abs(change) < 1 ? "The view forecast is unchanged." : `That's about ${count(Math.abs(change))} ${change > 0 ? "more" : "fewer"} views than before.`;
  return `${parts.length ? `${parts.join(", ")}. ` : ""}${effect}`;
}

function download(plan: Plan) {
  const cell = (v: string | number) => `"${String(v).replaceAll('"', '""')}"`;
  const rows = [
    ["Creator", "Size", "Posts", "Spend (INR, simulated)", "Views: low", "Views: middle", "Views: high", "Reason"],
    ...plan.allocations.map((a) => [
      alias(a.display_alias),
      words(a.tier),
      a.posts_allocated,
      a.allocated_spend_inr,
      Math.round(a.predicted_views.low),
      Math.round(a.predicted_views.median),
      Math.round(a.predicted_views.high),
      a.deterministic_rationale,
    ]),
  ];
  // The byte-order mark makes Excel read the rupee sign correctly.
  const blob = new Blob(["\ufeff" + rows.map((r) => r.map(cell).join(",")).join("\r\n")], { type: "text/csv" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `plan-${shortRupees(plan.summary.budget_inr).slice(1)}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
