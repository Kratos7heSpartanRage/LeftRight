import { useMemo, useState } from "react";
import type { Allocation, Exclusion, Plan } from "../lib/api";
import { alias, plural } from "../lib/format";
import { Mark } from "./Mark";

/** Picked although Trend Scout sees interest in their topic falling. */
export const outvoted = (a: Allocation) => a.trend_evidence.direction === "declining";

const isLeft = (c: Exclusion | Allocation): c is Exclusion => "reason_codes" in c;

/** Who said yes and who said no, in one line. */
export function split(c: Exclusion | Allocation): string {
  if (!isLeft(c)) return "Picked: strong forecast and checks outweighed a falling topic";
  const yes = [
    c.supported_by?.includes("influencer_intel") && "a strong forecast",
    c.supported_by?.includes("trend_scout") && "a rising topic",
  ].filter(Boolean);
  return `Left out: ${REASONS[c.reason_codes[0]]?.toLowerCase() ?? "a risk check"}, despite ${yes.join(" and ")}`;
}

export const REASONS: Record<string, string> = {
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
  flagged: "Mixed signals",
  all: "Everyone",
};
type Filter = keyof typeof FILTERS;

interface Props {
  plan: Plan;
  onHover: (id: string | null) => void;
  onLook: (id: string) => void;
}

export function NotPicked({ plan, onHover, onLook }: Props) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("close");
  const [shown, setShown] = useState(8);

  const groups = useMemo(
    () => ({
      close: plan.exclusions.filter((e) => e.exclusion_type !== "guardrail"),
      flagged: [...plan.exclusions.filter((e) => e.agent_disagreement), ...plan.allocations.filter(outvoted)],
      all: plan.exclusions,
    }),
    [plan],
  );
  const list = groups[filter].filter((e) =>
    alias(e.display_alias).toLowerCase().includes(query.trim().toLowerCase()),
  );

  return (
    <>
      <p className="muted">{plural(plan.exclusions.length, "creator")} were considered and left out.</p>
      <div className="tools">
        <div className="filters" role="group" aria-label="Which creators to show">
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
              ? "All checks agreed on every creator this time."
              : "Nobody in this group."}
        </p>
      )}
      {filter === "flagged" && list.length > 0 && (
        <p className="ruling">
          Signals conflicted for these creators. A quality or brand-safety concern always outweighs high reach or a rising
          trend. A cooling topic lowers priority but doesn't rule out a strong creator.
        </p>
      )}
      <ul className="passed">
        {list.slice(0, shown).map((e) => (
          <li key={e.creator_id}>
            <button
              onClick={() => onLook(e.creator_id)}
              onMouseEnter={() => onHover(e.creator_id)}
              onMouseLeave={() => onHover(null)}
            >
              <Mark name={e.display_alias} fit={e.audit_evidence.brand_fit} steady={e.audit_evidence.reliability} size={42} picked={!isLeft(e)} />
              <span>
                <b>{alias(e.display_alias)}</b>
                <small>{filter === "flagged" || !isLeft(e) ? split(e) : (REASONS[e.reason_codes[0]] ?? e.detail)}</small>
              </span>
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
