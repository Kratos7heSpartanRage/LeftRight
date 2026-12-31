import { ArrowLeft } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ApiError, explain, type Counterfactual, type Plan } from "../lib/api";
import { alias, count, plural, rupees, sentence, signed, TIERS, words } from "../lib/format";
import { RangeBar } from "./Creators";
import { Mark } from "./Mark";
import { outvoted, REASONS, split } from "./NotPicked";

const cache = new Map<string, Promise<Counterfactual | null>>();
/** What the plan becomes if this creator is swapped in or out. Asked once per plan and creator. */
export function whatIf(plan: string, creator: string): Promise<Counterfactual | null> {
  const key = `${plan}/${creator}`;
  let answer = cache.get(key);
  if (!answer) {
    answer = explain(plan, creator).then((a) => a.counterfactual_if_forced ?? a.counterfactual_if_removed ?? null);
    answer.catch(() => cache.delete(key));
    cache.set(key, answer);
  }
  return answer;
}

function Score({ label, value, needed }: { label: string; value: number; needed: number }) {
  return (
    <div className="score" data-pass={value >= needed}>
      <p>
        <b>{label}</b>
        <span>
          {Math.round(value * 100)}, needs {Math.round(needed * 100)}
        </span>
      </p>
      <div>
        <i style={{ width: `${value * 100}%` }} />
        <u style={{ left: `${needed * 100}%` }} />
      </div>
    </div>
  );
}

interface Props {
  plan: Plan;
  id: string;
  minFit: number;
  minSteady: number;
  busy: boolean;
  onBack: () => void;
  onDrop: (id: string) => void;
  onAdd: (id: string, override: boolean) => void;
}

/** Everything known about one creator, and what changes if you overrule the plan. */
export function Inspector({ plan, id, minFit, minSteady, busy, onBack, onDrop, onAdd }: Props) {
  const chosen = plan.allocations.find((a) => a.creator_id === id);
  const left = plan.exclusions.find((e) => e.creator_id === id);
  const who = chosen ?? left;
  const [answer, setAnswer] = useState<Counterfactual | null>(null);
  const [error, setError] = useState("");
  const [sure, setSure] = useState(false);
  const title = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    title.current?.focus({ preventScroll: true });
    let live = true;
    whatIf(plan.plan_id, id)
      .then((a) => live && setAnswer(a))
      .catch((e) => live && setError(e instanceof ApiError ? e.message : "That didn't work. Try again."));
    return () => {
      live = false;
    };
  }, [plan, id]);

  if (!who) return null;
  const { audit_evidence: audit, trend_evidence: trend } = who;
  const names = new Map([...plan.allocations, ...plan.exclusions].map((a) => [a.creator_id, alias(a.display_alias)]));
  const list = (ids: string[]) =>
    ids.length > 3 ? plural(ids.length, "creator") : ids.map((i) => names.get(i) ?? i).join(", ");
  const unsafe = left?.reason_codes.includes("SAFETY_GATE_FAILED");
  const guarded = left?.exclusion_type === "guardrail";
  const best = Math.max(...(chosen?.slot_evidence.map((s) => s.marginal_utility_per_lakh) ?? []), 1e-9);

  return (
    <article className="inspect" key={id}>
      <button className="quiet back" onClick={onBack}>
        <ArrowLeft size={18} aria-hidden="true" /> Back
      </button>
      <header>
        <Mark name={who.display_alias} fit={audit.brand_fit} steady={audit.reliability} size={76} picked={!!chosen} />
        <div>
          <h2 ref={title} tabIndex={-1}>
            {alias(who.display_alias)}
          </h2>
          <p className="muted">{TIERS[who.tier]}</p>
          <p className="stamp" data-in={!!chosen}>
            {chosen ? `Gets ${rupees(chosen.allocated_spend_inr)} for ${plural(chosen.posts_allocated, "post")}` : "Not in the plan"}
          </p>
        </div>
      </header>
      {left && <p>{left.reason_codes.map((c) => REASONS[c] ?? left.detail).join(". ")}.</p>}
      {(left?.agent_disagreement || (chosen && outvoted(chosen))) && (
        <p className="ruling">
          <b>The agents disagreed.</b> {split((left ?? chosen)!)}.
        </p>
      )}
      <Score label="Fits your product" value={audit.brand_fit} needed={minFit} />
      <Score label="Steady engagement" value={audit.reliability} needed={minSteady} />
      <p className="fact">
        <b>Interest in {words(trend.topic_slug)}</b>
        <span>
          {sentence(trend.direction)}, {trend.forecast_growth_pct > 0 ? "+" : ""}
          {trend.forecast_growth_pct.toFixed(1)}%
        </span>
      </p>
      {audit.warnings?.map((w) => (
        <p key={w} className="warn">
          {w}
        </p>
      ))}
      {chosen && (
        <section className="reach">
          <h3>About {count(chosen.predicted_views.median)} views</h3>
          <RangeBar range={chosen.predicted_views} max={chosen.predicted_views.high} />
          <p>
            <span>{count(chosen.predicted_views.low)} at the low end</span>
            <span>{count(chosen.predicted_views.high)} at the high end</span>
          </p>
        </section>
      )}
      {chosen && (
        <section>
          <h3>What each post adds per rupee</h3>
          {chosen.slot_evidence.map((s) => (
            <div key={s.slot} className="slot" data-bought={s.purchased}>
              <span>Post {s.slot}</span>
              <div>
                <i style={{ width: `${(s.marginal_utility_per_lakh / best) * 100}%` }} />
              </div>
              <span>{rupees(s.cost_inr)}</span>
              {!s.purchased && <small>{s.reason}</small>}
            </div>
          ))}
        </section>
      )}
      <section>
        <h3>{chosen ? "If you leave them out" : "If you add them"}</h3>
        {error && <p className="warn">{error}</p>}
        {!answer && !error && <p className="muted">Re-solving the plan…</p>}
        {answer && !answer.feasible && !unsafe && <p>No plan can do that and still keep to your budget and limits.</p>}
        {answer?.feasible && (
          <>
            <div className="swap">
              <div data-good={(answer.median_views_delta ?? 0) >= 0}>
                <b>{signed(answer.median_views_delta ?? 0, count)}</b> views
              </div>
              <div data-good={(answer.median_engagement_delta ?? 0) >= 0}>
                <b>{signed(answer.median_engagement_delta ?? 0, count)}</b> likes and comments
              </div>
            </div>
            <ul className="moves">
              {!chosen && <li>They would get {rupees(answer.required_spend_inr ?? 0)}.</li>}
              {!!answer.added_creators?.length && <li>Joining: {list(answer.added_creators)}</li>}
              {!!answer.displaced_creators?.length && <li>Leaving: {list(answer.displaced_creators)}</li>}
            </ul>
          </>
        )}
        {unsafe && <p className="warn">The brand-safety check can't be overridden.</p>}
        {answer?.feasible && guarded && !unsafe && (
          <label className="sure">
            <input type="checkbox" id="sure" checked={sure} onChange={(e) => setSure(e.target.checked)} />I have reviewed
            this creator and want to include them
          </label>
        )}
        {answer?.feasible && !unsafe && (
          <button className="main" disabled={busy || (guarded && !sure)} onClick={() => (chosen ? onDrop(id) : onAdd(id, guarded!))}>
            {chosen ? "Leave them out" : "Add to my plan"}
          </button>
        )}
      </section>
    </article>
  );
}
