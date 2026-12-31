import { ArrowLeft, ArrowRight, Plus, Redo2, Undo2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { calm, useTween } from "../hooks/useTween";
import { asProblem, getCurve, merge, revise, type Campaign, type Curve, type Patch, type Plan, type Problem } from "../lib/api";
import { alias, count, plural, rupees, sentence, shortRupees, words } from "../lib/format";
import { GOALS } from "../lib/goals";
import { KINDS } from "../lib/kinds";
import { Controls, type Strictness } from "./Controls";
import { Creators, RangeBar } from "./Creators";
import { DecisionMap, failsAt } from "./DecisionMap";
import { Dock } from "./Dock";
import { Inspector } from "./Inspector";
import { Logo } from "./Logo";
import { NotPicked } from "./NotPicked";
import { Trouble } from "./Trouble";
import { Versus, versus } from "./Versus";

const GEO: Record<string, string> = { IN: "India", GLOBAL: "Anywhere" };
/** One question per view, so nobody meets the whole analysis at once. */
const VIEWS = { plan: "The plan", why: "Why these creators", change: "Change the plan" };
type View = keyof typeof VIEWS;
const TABS = { left: "Left out", versus: "Compare", notes: "Notes" };
type Tab = keyof typeof TABS;
/** Fingers scroll the page over the map, so there the sliders do this job. */
const canDrag = matchMedia("(hover: hover) and (pointer: fine)").matches;

interface PlanProps {
  campaign: Campaign;
  versions: Plan[];
  index: number;
  /** True when this plan was just made, so its story is worth playing. */
  arriving: boolean;
  pool?: number;
  onVersion: (i: number) => void;
  onNew: (p: Plan) => void;
  /** One step back: to the brief, still filled in. */
  onBack: () => void;
  /** Make the plan again for the followers of another kind of creator. */
  onKind: (kind: string) => void;
  onHome: () => void;
}

/** The plan: first the answer, then why, then what to change. */
export function Workspace({ campaign, versions, index, arriving, pool, onVersion, onNew, onBack, onKind, onHome }: PlanProps) {
  const plan = versions[index];
  const s = plan.summary;
  const [preview, setPreview] = useState<{ budget: number; views: number } | null>(null);
  const [curves, setCurves] = useState<Record<string, Curve>>({});
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<{ p: Problem; retry?: (patch: Patch) => void } | null>(null);
  const [active, setActive] = useState<string | null>(null);
  const [look, setLook] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("left");
  const [strict, setStrict] = useState<Strictness | null>(null);
  const [view, setView] = useState<View>("plan");
  // The map tells its story once, the first time a new plan is explained.
  const [story, setStory] = useState(arriving && versions.length === 1);
  // Until someone opens another part, the button that leads there draws the eye.
  const [explored, setExplored] = useState(!arriving);
  const panel = useRef<HTMLDivElement>(null);
  const goal = plan.objective_mode ?? campaign.campaign_spec.objective?.mode;
  const [said, setSaid] = useState("");
  const [copied, setCopied] = useState(false);
  const request = useRef<AbortController>(undefined);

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
        setStrict(null);
      }
    }
  };

  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => setProblem(null), [plan]);
  useEffect(() => {
    if (!said) return;
    const timer = setTimeout(() => setSaid(""), 12000); // Undo stays available in the top bar.
    return () => clearTimeout(timer);
  }, [said]);
  useEffect(() => {
    const keys = (e: KeyboardEvent) => {
      if (e.key === "Escape") setLook(null);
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

  const go = (to: View) => {
    if (view === "why") setStory(false);
    setView(to);
    setExplored(true);
    setLook(null);
    setActive(null);
    setStrict(null);
    panel.current?.scrollTo(0, 0);
    scrollTo(0, 0);
  };
  // Work out the comparison while the map is being read, so its tab opens at once.
  useEffect(() => {
    if (view === "why") versus(plan.plan_id).catch(() => {});
  }, [view, plan.plan_id]);
  const considered = plan.allocations.length + plan.exclusions.length;
  const suitable = plan.allocations.length + plan.exclusions.filter((e) => failsAt(e.reason_codes) > 3).length;

  const see = (id: string | null) => {
    setLook(id);
    setActive(null);
    panel.current?.scrollTo(0, 0);
    // On small screens the panel is further down the page.
    if (id && innerWidth < 1180) panel.current?.scrollIntoView({ behavior: calm() ? "auto" : "smooth", block: "start" });
  };
  const drop = (id: string) => void change({ patch: { force_exclude_creator_ids: [id] } }, () => setLook(null));
  const add = (id: string, override: boolean) =>
    void change({ patch: { force_include_creator_ids: [id], override_guardrails: override } }, () => setLook(null));
  const spec = campaign.campaign_spec;
  const limits = plan.limits ?? spec.constraints;
  const minFit = limits?.min_brand_fit ?? 0.7;
  const minSteady = limits?.min_reliability ?? 0.75;
  const less = Math.max(Math.round((s.budget_inr * 0.6) / 1e5), 1);
  const biggest = plan.allocations[0] && alias(plan.allocations[0].display_alias);
  const ideas = [
    s.budget_inr > 2e5 && `Cut it to ₹${less} lakh`,
    goal === "max_reach" ? "Focus on engagement" : "Focus on reach",
    s.creators_selected > 4 && `Use at most ${s.creators_selected - 1} creators`,
    biggest?.includes("#") && `Drop ${biggest}`,
  ].filter(Boolean) as string[];
  // Set when the product is not one we know, so the kind of creator was our choice.
  const guessed = campaign.inferred_defaults.find((d) => d.field === "product_category");
  const understood = [
    spec.product_category && sentence(spec.product_category),
    spec.target_audience?.persona !== "general_consumers" && spec.target_audience?.persona && sentence(spec.target_audience.persona),
    GEO[spec.target_audience?.geo_country ?? ""],
    plural(spec.campaign_duration_weeks ?? 4, "week"),
  ].filter(Boolean) as string[];

  const back = look ? (view === "why" ? "Back to the map" : "Back to the list") : view !== "plan" ? "Back to the plan" : "Back to your brief";
  // Looser checks let in creators from other subjects, so say so and offer the way back.
  const asked = versions[0].limits;
  const looser =
    asked && plan.limits && plan.limits.min_brand_fit < asked.min_brand_fit - 0.02 ? asked.min_brand_fit : null;

  return (
    <div className="plan">
      <header className="top">
        <button
          className="step-back"
          aria-label={back}
          title={back}
          onClick={() => (look ? see(null) : view !== "plan" ? go("plan") : onBack())}
        >
          <ArrowLeft size={21} aria-hidden="true" />
        </button>
        <button className="mark" title="Start again" onClick={onHome}>
          <Logo />
        </button>
        <p className="glance" title={campaign.raw_brief}>
          {campaign.raw_brief}
        </p>
        <nav className="views" aria-label="Parts of this plan">
          {(Object.keys(VIEWS) as View[]).map((v) => (
            <button key={v} aria-current={view === v ? "page" : undefined} onClick={() => go(v)}>
              {VIEWS[v]}
            </button>
          ))}
        </nav>
        {versions.length > 1 && (
          <div className="history" role="group" aria-label="Versions of this plan">
            <button aria-label="Undo" title="Undo (Ctrl+Z)" disabled={index === 0} onClick={() => step(-1)}>
              <Undo2 size={19} aria-hidden="true" />
            </button>
            <button aria-label="Redo" title="Redo (Ctrl+Shift+Z)" disabled={index === versions.length - 1} onClick={() => step(1)}>
              <Redo2 size={19} aria-hidden="true" />
            </button>
          </div>
        )}
        <button
          className="new link"
          onClick={() =>
            void navigator.clipboard.writeText(location.href).then(() => {
              setCopied(true);
              setTimeout(() => setCopied(false), 1800);
            })
          }
        >
          {copied ? "Link copied" : "Copy link"}
        </button>
        <button className="new" onClick={onHome}>
          <Plus size={18} aria-hidden="true" />
          New plan
        </button>
      </header>

      <main className="desk" data-busy={busy} data-view={view}>
        <section className="verdict" aria-label="Forecast">
          <h1>
            <span>{rupees(Math.round(budget / 1000) * 1000)} could bring about</span> {count(views)} views
          </h1>
          <div className="likely">
            <RangeBar range={s.expected_views} max={s.expected_views.high} />
            <p>
              <span>{count(s.expected_views.low)} at the low end</span>
              <span>{count(s.expected_views.high)} at the high end</span>
            </p>
          </div>
          <p className="muted" style={{ marginTop: "0.75rem", fontSize: "0.95rem" }}>
            {rupees(s.total_spend_inr)} planned ({Math.round(s.budget_utilization_pct)}% of budget) ·{" "}
            about {count(s.expected_engagement.median)} likes &amp; comments
            {s.estimated_cpm_inr != null ? ` · ${rupees(Math.round(s.estimated_cpm_inr))} per 1K views` : ""}
          </p>
          {view === "plan" && (
            <>
              <p className="because">
                We checked {plural(considered, "creator")}. {suitable} suit your product and passed every check. These{" "}
                {s.creators_selected} make your budget go furthest.
              </p>
              <div className="next">
                <button className="main" data-hint={!explored || undefined} onClick={() => go("why")}>
                  See why these {s.creators_selected}
                  <ArrowRight size={20} aria-hidden="true" />
                </button>
                <button className="second" onClick={() => go("change")}>
                  Change the plan
                </button>
              </div>
            </>
          )}
        </section>

        {view === "change" && (
          <Controls
            plan={plan}
            goal={goal}
            curve={curve}
            curveId={curveId}
            budget={budget}
            busy={busy}
            strict={strict ?? { fit: minFit, steady: minSteady }}
            onStrict={setStrict}
            preview={preview}
            onPreview={setPreview}
            onChange={(patch) => void change({ patch })}
          />
        )}

        {view === "why" && (
          <section className="centre" aria-label="Decision map">
            <DecisionMap
              plan={plan}
              minFit={minFit}
              minSteady={minSteady}
              strict={strict}
              pool={pool}
              play={story}
              active={active ?? look}
              onHover={setActive}
              onLook={see}
              onDrop={drop}
              onAdd={(id) => add(id, false)}
              onStrict={plan.limits && canDrag ? setStrict : undefined}
              onSettle={(patch) => void change({ patch })}
            />
          </section>
        )}

        <section className="panel" ref={panel} aria-label="Evidence">
          {look ? (
            <Inspector key={look + plan.plan_id} plan={plan} id={look} minFit={minFit} minSteady={minSteady} busy={busy} onBack={() => see(null)} onDrop={drop} onAdd={add} />
          ) : (
            <>
              {view === "why" && (
                <div className="tabs" role="group" aria-label="Evidence">
                  {(Object.keys(TABS) as Tab[]).map((k) => (
                    <button key={k} aria-pressed={tab === k} onClick={() => (setTab(k), panel.current?.scrollTo(0, 0))}>
                      {TABS[k]}
                    </button>
                  ))}
                </div>
              )}
              {view !== "why" && (
                <>
                  {guessed && (
                    <div className="ruling guess">
                      <p>{guessed.reason}</p>
                      <label>
                        Look among
                        <select value={String(guessed.value)} disabled={busy} onChange={(e) => onKind(e.target.value)}>
                          {Object.entries(KINDS).map(([k, label]) => (
                            <option key={k} value={k}>
                              {label}
                            </option>
                          ))}
                        </select>
                      </label>
                    </div>
                  )}
                  {looser && (
                    <div className="ruling guess">
                      <p>
                        You lowered product fit from {Math.round(looser * 100)} to {Math.round(minFit * 100)}, so creators
                        from other subjects can appear here.
                      </p>
                      <button className="put-back" disabled={busy} onClick={() => void change({ patch: { min_brand_fit: looser } })}>
                        Set it back to {Math.round(looser * 100)}
                      </button>
                    </div>
                  )}
                  <h2>{view === "plan" ? "Who to pay" : "Who gets paid now"}</h2>
                  <p className="muted">
                    {plural(s.creators_selected, "creator")}, {plural(s.total_posts, "post")}, {plural(spec.campaign_duration_weeks ?? 4, "week")}.
                    Choose anyone to see their numbers.
                  </p>
                  <Creators allocations={plan.allocations} active={active} fresh={fresh} onHover={setActive} onLook={see} />
                  <button className="quiet" onClick={() => download(plan)}>
                    Download as CSV
                  </button>
                </>
              )}
              {view === "why" && tab === "left" && <NotPicked plan={plan} onHover={setActive} onLook={see} />}
              {view === "why" && tab === "versus" && <Versus plan={plan} />}
              {view === "why" && tab === "notes" && (
                <div className="notes">
                  <h2>What I understood</h2>
                  <p>{understood.join(", ")}.</p>
                  <ul>
                    {campaign.inferred_defaults
                      .filter((d) => d.field !== "platforms" && d.field !== "product_category")
                      .map((d) => (
                        <li key={d.field}>{d.reason}</li>
                      ))}
                  </ul>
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
              )}
            </>
          )}
        </section>

        <Dock
          busy={busy}
          said={said}
          trouble={problem && <Trouble {...problem} onClose={() => setProblem(null)} />}
          ideas={ideas}
          onSay={(text, done) => void change({ revision_prompt: text }, done)}
          onUndo={index > 0 ? () => step(-1) : undefined}
          onDismiss={() => setSaid("")}
        />
      </main>
    </div>
  );
}

/** Say back what a typed request was taken to mean, so nothing is dropped silently. */
function understoodAs(plan: Plan): string {
  const c = plan.changes;
  if (!c) return "";
  const parts = [
    c.budget_inr && `a ${rupees(c.budget_inr)} budget`,
    c.min_brand_fit != null && `product fit of at least ${Math.round(c.min_brand_fit * 100)}`,
    c.min_reliability != null && `steadiness of at least ${Math.round(c.min_reliability * 100)}`,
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
  a.download = `leftright-plan-${shortRupees(plan.summary.budget_inr).slice(1)}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
