import type { Allocation, Range } from "../lib/api";
import { alias, count, plural, rupees } from "../lib/format";
import { Mark } from "./Mark";

/** Views are skewed, so a square-root scale keeps small creators visible. */
export function RangeBar({ range, max }: { range: Range; max: number }) {
  const at = (v: number) => `${Math.sqrt(Math.max(v, 0) / max) * 100}%`;
  return (
    <div className="range">
      <i style={{ left: at(range.low), right: `calc(100% - ${at(range.high)})` }} />
      <b style={{ left: at(range.median) }} />
    </div>
  );
}

interface Props {
  allocations: Allocation[];
  active: string | null;
  fresh: Set<string>;
  onHover: (id: string | null) => void;
  onLook: (id: string) => void;
}

export function Creators({ allocations, active, fresh, onHover, onLook }: Props) {
  const max = Math.max(...allocations.map((a) => a.predicted_views.high), 1);
  return (
    <ul className="creators">
      {allocations.map((a) => (
        <li key={a.creator_id} data-active={active === a.creator_id}>
          <button
            onClick={() => onLook(a.creator_id)}
            onMouseEnter={() => onHover(a.creator_id)}
            onMouseLeave={() => onHover(null)}
          >
            <Mark name={a.display_alias} fit={a.audit_evidence.brand_fit} steady={a.audit_evidence.reliability} picked />
            <span className="who">
              <b>{alias(a.display_alias)}</b>
              <b>{rupees(a.allocated_spend_inr)}</b>
              <small>
                {plural(a.posts_allocated, "post")}
                {fresh.has(a.creator_id) && <em>New</em>}
              </small>
              <small>{count(a.predicted_views.median)} views</small>
              <RangeBar range={a.predicted_views} max={max} />
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
