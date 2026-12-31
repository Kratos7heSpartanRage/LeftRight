import { ChevronDown, Minus, Plus } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Curve, Goal, Patch, Plan } from "../lib/api";
import { rupees } from "../lib/format";
import { GOALS } from "../lib/goals";
import { BudgetCurve } from "./BudgetCurve";

export interface Strictness {
  fit: number;
  steady: number;
}

interface Props {
  plan: Plan;
  goal?: Goal;
  curve: Curve | null;
  curveId: string;
  budget: number;
  busy: boolean;
  strict: Strictness;
  onStrict: (s: Strictness | null) => void;
  preview: { budget: number; views: number } | null;
  onPreview: (p: { budget: number; views: number } | null) => void;
  onChange: (patch: Patch) => void;
}

function Gate(props: { id: string; label: string; value: number; onSlide: (v: number) => void; onDone: () => void }) {
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const held = useRef(false);
  useEffect(() => () => clearTimeout(timer.current), []);
  const done = () => {
    held.current = false;
    clearTimeout(timer.current);
    props.onDone();
  };
  return (
    <div className="gate">
      <label htmlFor={props.id}>{props.label}</label>
      <output htmlFor={props.id}>{Math.round(props.value * 100)}</output>
      <input
        id={props.id}
        type="range"
        min={30}
        max={95}
        value={Math.round(props.value * 100)}
        style={{ "--at": `${((props.value * 100 - 30) / 65) * 100}%` } as React.CSSProperties}
        onChange={(e) => {
          props.onSlide(+e.target.value / 100);
          clearTimeout(timer.current);
          // Keys have no "release"; a mouse or finger that pauses is still holding on.
          if (!held.current) timer.current = setTimeout(done, 900);
        }}
        onPointerDown={(e) => {
          held.current = true;
          clearTimeout(timer.current);
          e.currentTarget.setPointerCapture(e.pointerId);
        }}
        onPointerUp={done}
        onPointerCancel={done}
      />
    </div>
  );
}

/** Everything that shapes the plan, always in view beside it. */
export function Controls(p: Props) {
  const { plan, strict } = p;
  const limits = plan.limits;
  const latest = useRef(p);
  latest.current = p;
  const settle = () => {
    const { strict: s, plan: now } = latest.current;
    const patch: Patch = {};
    if (now.limits && s.fit !== now.limits.min_brand_fit) patch.min_brand_fit = s.fit;
    if (now.limits && s.steady !== now.limits.min_reliability) patch.min_reliability = s.steady;
    if (Object.keys(patch).length) p.onChange(patch);
    else p.onStrict(null);
  };
  const [most, setMost] = useState<number | null>(null);
  const wait = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => {
    setMost(null);
    return () => clearTimeout(wait.current);
  }, [plan]);
  const cap = most ?? limits?.max_creators ?? 10;
  const setCap = (n: number) => {
    setMost(n);
    clearTimeout(wait.current);
    wait.current = setTimeout(() => (n === limits?.max_creators ? setMost(null) : p.onChange({ max_creators: n })), 600);
  };

  return (
    <aside className="controls" aria-label="Shape the plan">
      <section>
        <h2>
          Budget <b>{rupees(Math.round(p.budget / 1000) * 1000)}</b>
        </h2>
        <BudgetCurve
          key={p.curveId}
          curve={p.curve}
          budget={plan.summary.budget_inr}
          views={plan.summary.expected_views.median}
          busy={p.busy}
          preview={p.preview}
          onPreview={p.onPreview}
          onCommit={(b) => p.onChange({ budget_inr: b })}
        />
      </section>
      <section>
        <h2 id="goal">Goal</h2>
        <div className="goals" role="group" aria-labelledby="goal">
          {(Object.keys(GOALS) as Goal[]).map((g) => (
            <button key={g} title={GOALS[g][1]} aria-pressed={p.goal === g} onClick={() => p.goal !== g && p.onChange({ objective_mode: g })}>
              {GOALS[g][0]}
            </button>
          ))}
        </div>
        {p.goal && <p className="hint">{GOALS[p.goal][1]}</p>}
      </section>
      {limits && (
        <details>
          <summary>
            More options
            <ChevronDown size={20} aria-hidden="true" />
          </summary>
          <h2>How picky to be</h2>
          <Gate id="fit" label="Product fit needed" value={strict.fit} onSlide={(fit) => p.onStrict({ ...strict, fit })} onDone={settle} />
          <Gate id="steady" label="Steadiness needed" value={strict.steady} onSlide={(steady) => p.onStrict({ ...strict, steady })} onDone={settle} />
          <div className="most">
            <span id="most">Most creators</span>
            <button aria-label="Fewer creators" disabled={cap <= limits.min_creators} onClick={() => setCap(cap - 1)}>
              <Minus size={18} aria-hidden="true" />
            </button>
            <output aria-labelledby="most">{cap}</output>
            <button aria-label="More creators" disabled={cap >= 20} onClick={() => setCap(cap + 1)}>
              <Plus size={18} aria-hidden="true" />
            </button>
          </div>
        </details>
      )}
    </aside>
  );
}
