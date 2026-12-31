import { ChevronDown, Dumbbell, GraduationCap, Laugh, Scissors, Smartphone, Sparkles, UserRound, type LucideIcon } from "lucide-react";
import type { Allocation, Range } from "../lib/api";
import { alias, count, plural, rupees, sentence, TIERS, words } from "../lib/format";
import { shade } from "./Blocks";

/** Views are skewed, so a square-root scale keeps small creators visible. */
export function RangeBar({ range, max, colour }: { range: Range; max: number; colour: string }) {
  const at = (v: number) => `${Math.sqrt(Math.max(v, 0) / max) * 100}%`;
  return (
    <div className="range" style={{ "--c": colour } as React.CSSProperties}>
      <i style={{ left: at(range.low), right: `calc(100% - ${at(range.high)})` }} />
      <b style={{ left: at(range.median) }} />
    </div>
  );
}

function Why({ a, onDrop }: { a: Allocation; onDrop: () => void }) {
  const best = Math.max(...a.slot_evidence.map((s) => s.marginal_utility_per_lakh), 1e-9);
  const { trend_evidence: t, audit_evidence: q } = a;
  return (
    <div className="why">
      <div>
        <h4>What each post adds per rupee</h4>
        {a.slot_evidence.map((s) => (
          <div key={s.slot} className="slot" data-bought={s.purchased}>
            <span>Post {s.slot}</span>
            <div>
              <i style={{ width: `${(s.marginal_utility_per_lakh / best) * 100}%` }} />
            </div>
            <span>{rupees(s.cost_inr)}</span>
            {!s.purchased && <small>{s.reason}</small>}
          </div>
        ))}
      </div>
      <dl>
        <div>
          <dt>Fits your product</dt>
          <dd>{Math.round(q.brand_fit * 100)} of 100</dd>
        </div>
        <div>
          <dt>Steady engagement</dt>
          <dd>{Math.round(q.reliability * 100)} of 100</dd>
        </div>
        <div>
          <dt>Interest in {words(t.topic_slug)}</dt>
          <dd>
            {sentence(t.direction)}, {t.forecast_growth_pct > 0 ? "+" : ""}
            {t.forecast_growth_pct.toFixed(1)}%
          </dd>
        </div>
      </dl>
      {q.warnings?.map((w) => (
        <p key={w} className="warn">
          {w}
        </p>
      ))}
      <button className="quiet" onClick={onDrop}>
        Plan without this creator
      </button>
    </div>
  );
}

/** Creators are anonymous, so their subject stands in for a face. */
const SUBJECTS: [RegExp, LucideIcon][] = [
  [/fitness/i, Dumbbell],
  [/campus|student/i, GraduationCap],
  [/comedy/i, Laugh],
  [/grooming/i, Scissors],
  [/tech|gadget/i, Smartphone],
  [/beauty|skin/i, Sparkles],
];

interface Props {
  allocations: Allocation[];
  open: string | null;
  active: string | null;
  fresh: Set<string>;
  onHover: (id: string | null) => void;
  onToggle: (id: string) => void;
  onDrop: (id: string) => void;
}

export function Creators({ allocations, open, active, fresh, onHover, onToggle, onDrop }: Props) {
  const max = Math.max(...allocations.map((a) => a.predicted_views.high), 1);
  return (
    <ul className="creators">
      {allocations.map((a, i) => {
        const id = a.creator_id;
        const colour = shade(i);
        const Icon = SUBJECTS.find(([name]) => name.test(a.display_alias))?.[1] ?? UserRound;
        return (
          <li key={id} id={`c-${id}`} data-active={active === id} data-open={open === id}>
            <button
              className="row"
              aria-expanded={open === id}
              onClick={() => onToggle(id)}
              onMouseEnter={() => onHover(id)}
              onMouseLeave={() => onHover(null)}
            >
              <i className="swatch" style={{ background: colour, color: i < 6 ? "#04282c" : "#fff" }}>
                <Icon size={21} aria-hidden="true" />
              </i>
              <span className="who">
                <b>{alias(a.display_alias)}</b>
                <small>
                  {TIERS[a.tier]}
                  {fresh.has(id) && <em>New in this version</em>}
                </small>
              </span>
              <span className="reach">
                <RangeBar range={a.predicted_views} max={max} colour={colour} />
                <small>
                  about {count(a.predicted_views.median)} views, likely {count(a.predicted_views.low)} to{" "}
                  {count(a.predicted_views.high)}
                </small>
              </span>
              <ChevronDown className="chevron" size={20} aria-hidden="true" />
              <span className="cost">
                <b>{rupees(a.allocated_spend_inr)}</b>
                <small>{plural(a.posts_allocated, "post")}</small>
              </span>
            </button>
            <div className="fold" inert={open !== id}>
              <div>{open === id && <Why a={a} onDrop={() => onDrop(id)} />}</div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
