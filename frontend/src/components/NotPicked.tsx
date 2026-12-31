import { useEffect, useMemo, useRef, useState } from "react";
import { ApiError, explain, type Exclusion, type Explain, type Plan } from "../lib/api";
import { alias, count, plural, rupees, signed, TIERS } from "../lib/format";

const REASONS: Record<string, string> = {
  SAFETY_GATE_FAILED: "Didn't pass the brand-safety check",
  HIGH_ANOMALY_FLAG: "Unusual engagement pattern, worth a manual look",
  RELIABILITY_BELOW_MIN: "Views vary too much to forecast well",
  BRAND_FIT_BELOW_MIN: "Content isn't close enough to your product",
  PRICE_ABOVE_CREATOR_CAP: "One post costs more than the per-creator limit",
  LOWER_MARGINAL_UTILITY_PER_INR: "Good fit, but others gave more per rupee",
  MANAGER_EXCLUDED: "You left them out",
};
const FILTERS = {
  close: "Nearly made it",
  flagged: "Agents disagreed",
  all: "Everyone",
};
type Filter = keyof typeof FILTERS;

interface Props {
  plan: Plan;
  onAsk: (e: Exclusion) => void;
}

export function NotPicked({ plan, onAsk }: Props) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("close");
  const [shown, setShown] = useState(8);

  const groups = useMemo(
    () => ({
      close: plan.exclusions.filter((e) => e.exclusion_type !== "guardrail"),
      flagged: plan.exclusions.filter((e) => e.agent_disagreement),
      all: plan.exclusions,
    }),
    [plan],
  );
  const list = groups[filter].filter((e) =>
    alias(e.display_alias).toLowerCase().includes(query.trim().toLowerCase()),
  );

  return (
    <>
      <div className="tools">
        <div className="tabs" role="group" aria-label="Which creators to show">
          {(Object.keys(FILTERS) as Filter[]).map((f) => (
            <button key={f} aria-pressed={filter === f} onClick={() => (setFilter(f), setShown(8))}>
              {FILTERS[f]} <small>{groups[f].length}</small>
            </button>
          ))}
        </div>
        <input
          id="find"
          type="search"
          placeholder="Find a creator"
          aria-label="Find a creator"
          value={query}
          onChange={(e) => (setQuery(e.target.value), setShown(8))}
        />
      </div>
      {list.length === 0 && (
        <p className="empty">
          {query
            ? `No creator here matches “${query}”.`
            : filter === "flagged"
              ? "The agents agreed on everyone this time."
              : "Nobody in this group."}
        </p>
      )}
      <ul className="passed">
        {list.slice(0, shown).map((e) => (
          <li key={e.creator_id}>
            <span>
              <b>{alias(e.display_alias)}</b>
              <small>{REASONS[e.reason_codes[0]] ?? e.detail}</small>
            </span>
            <button className="quiet" onClick={() => onAsk(e)}>
              Why not?
            </button>
          </li>
        ))}
      </ul>
      {list.length > shown && (
        <button className="quiet more" onClick={() => setShown(shown + 24)}>
          Show more ({list.length - shown} left)
        </button>
      )}
    </>
  );
}

function Score({ label, value, needed }: { label: string; value: number; needed: number }) {
  return (
    <div className="score" data-pass={value >= needed}>
      <p>
        <b>{label}</b> {Math.round(value * 100)} of 100, needs {Math.round(needed * 100)}
      </p>
      <div>
        <i style={{ width: `${value * 100}%` }} />
        <u style={{ left: `${needed * 100}%` }} />
      </div>
    </div>
  );
}

export function WhyNot(props: {
  plan: Plan;
  minFit: number;
  minSteady: number;
  creator: Exclusion;
  onClose: () => void;
  onInclude: (override: boolean) => void;
}) {
  const { plan, creator } = props;
  const dialog = useRef<HTMLDialogElement>(null);
  const [answer, setAnswer] = useState<Explain | null>(null);
  const [error, setError] = useState("");
  const [sure, setSure] = useState(false);

  useEffect(() => {
    dialog.current!.showModal();
    let live = true;
    explain(plan.plan_id, creator.creator_id)
      .then((a) => live && setAnswer(a))
      .catch((e) => live && setError(e instanceof ApiError ? e.message : "That didn't work. Try again."));
    return () => {
      live = false;
    };
  }, [plan, creator]);

  const names = new Map(plan.allocations.map((a) => [a.creator_id, alias(a.display_alias)]));
  const swap = answer?.counterfactual_if_forced;
  const unsafe = creator.reason_codes.includes("SAFETY_GATE_FAILED");
  const guarded = creator.exclusion_type === "guardrail";
  const dropped = swap?.displaced_creators ?? [];

  return (
    <dialog
      ref={dialog}
      className="ask"
      aria-labelledby="ask-title"
      onClose={props.onClose}
      onClick={(e) => e.target === dialog.current && dialog.current.close()}
    >
      <div>
        <h3 id="ask-title">{alias(creator.display_alias)}</h3>
        <p className="muted">{TIERS[creator.tier]}</p>
        <p>{creator.reason_codes.map((c) => REASONS[c] ?? creator.detail).join(". ")}.</p>
        <Score label="Fits your product" value={creator.audit_evidence.brand_fit} needed={props.minFit} />
        <Score label="Steady engagement" value={creator.audit_evidence.reliability} needed={props.minSteady} />
        {creator.audit_evidence.warnings?.map((w) => (
          <p key={w} className="warn">
            {w}
          </p>
        ))}
        <h4>If you add them anyway</h4>
        {error && <p className="warn">{error}</p>}
        {!answer && !error && <p className="muted">Re-solving your plan with them in…</p>}
        {swap && !swap.feasible && <p>No plan can include them and still keep to your budget and limits.</p>}
        {swap?.feasible && (
          <>
            <div className="swap">
              <div data-good={(swap.median_views_delta ?? 0) >= 0}>
                <b>{signed(swap.median_views_delta ?? 0, count)}</b> views
              </div>
              <div data-good={(swap.median_engagement_delta ?? 0) >= 0}>
                <b>{signed(swap.median_engagement_delta ?? 0, count)}</b> likes and comments
              </div>
            </div>
            <p>
              They would get {rupees(swap.required_spend_inr ?? 0)}.{" "}
              {dropped.length > 0
                ? `${plural(dropped.length, "creator")} would leave to make room: ${dropped.map((d) => names.get(d) ?? d).join(", ")}.`
                : "Nobody else has to leave."}
            </p>
          </>
        )}
        {unsafe && <p className="warn">The brand-safety check can't be overridden.</p>}
        {swap?.feasible && guarded && !unsafe && (
          <label className="sure">
            <input type="checkbox" id="sure" checked={sure} onChange={(e) => setSure(e.target.checked)} />I have
            reviewed this creator and want to include them
          </label>
        )}
        <div className="actions">
          {swap?.feasible && !unsafe && (
            <button className="main" disabled={guarded && !sure} onClick={() => props.onInclude(guarded)}>
              Add to my plan
            </button>
          )}
          <button className="quiet" onClick={() => dialog.current!.close()}>
            Keep my plan
          </button>
        </div>
      </div>
    </dialog>
  );
}
