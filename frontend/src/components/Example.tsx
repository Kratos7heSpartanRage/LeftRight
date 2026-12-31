import { useEffect, useMemo, useState } from "react";
import { calm, useTween } from "../hooks/useTween";
import { EXAMPLE } from "../lib/example";
import { count, plural, rupees } from "../lib/format";
import { Blocks } from "./Blocks";

const START = EXAMPLE.findIndex((e) => e.budget === 1_000_000);
// One fixed order, so blocks grow and shrink in place instead of swapping.
const ORDER = EXAMPLE[EXAMPLE.length - 1].creators.map(([name]) => name);
const place = (name: string) => (ORDER.includes(name) ? ORDER.indexOf(name) : ORDER.length);

/** A finished plan to play with before writing anything. */
export function Example() {
  const [step, setStep] = useState(calm() ? START : 0);
  const [touched, setTouched] = useState(false);
  const [active, setActive] = useState<string | null>(null);
  const e = EXAMPLE[step];

  // Build up to the example budget once, then leave it to the visitor.
  useEffect(() => {
    if (touched || step >= START) return;
    const timer = setTimeout(() => setStep(step + 1), step ? 420 : 900);
    return () => clearTimeout(timer);
  }, [step, touched]);

  const items = useMemo(
    () =>
      e.creators
        .map(([name, spend, posts]) => ({ id: name, name, spend, posts }))
        .sort((a, b) => place(a.name) - place(b.name)),
    [e],
  );
  const budget = useTween(e.budget, 450);
  const views = useTween(e.views, 450);
  const picked = e.creators.find(([name]) => name === active);

  return (
    <section className="band example" aria-label="Example plan">
      <div className="example-ask">
        <h2>Move the budget. The plan rebuilds itself.</h2>
        <p className="lead">This one is for a student sunscreen launch.</p>
        <p className="figure">{rupees(Math.round(budget / 1000) * 1000)}</p>
        <input
          id="example-budget"
          type="range"
          min={0}
          max={EXAMPLE.length - 1}
          value={step}
          style={{ "--at": `${(step / (EXAMPLE.length - 1)) * 100}%` } as React.CSSProperties}
          aria-label="Example budget"
          aria-valuetext={`${rupees(e.budget)}, about ${count(e.views)} views`}
          onChange={(ev) => (setTouched(true), setStep(+ev.target.value))}
        />
        <p className="example-says">
          {picked
            ? `${picked[0]}: ${plural(picked[2], "post")}, about ${count(picked[3])} views`
            : `${plural(e.creators.length, "creator")}, about ${count(views)} views`}
        </p>
        <p className="note">Sample creators and estimated prices — built with the same planning engine.</p>
      </div>
      <div className="stack">
        <div style={{ height: `${46 + 54 * (e.budget / EXAMPLE[EXAMPLE.length - 1].budget)}%` }}>
          <Blocks vertical items={items} unspent={0} active={active} onHover={setActive} />
        </div>
      </div>
    </section>
  );
}
