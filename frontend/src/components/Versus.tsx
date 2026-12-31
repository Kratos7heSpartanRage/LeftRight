import { useEffect, useState } from "react";
import { compare, type Baseline, type Plan } from "../lib/api";
import { count, plural } from "../lib/format";

const cache = new Map<string, Promise<Baseline>>();

/** The comparison for one plan, worked out once. */
export function versus(plan: string): Promise<Baseline> {
  let answer = cache.get(plan);
  if (!answer) {
    answer = compare(plan);
    answer.catch(() => cache.delete(plan));
    cache.set(plan, answer);
  }
  return answer;
}

/** Our plan against simply buying the biggest names with the same money. */
export function Versus({ plan }: { plan: Plan }) {
  const [data, setData] = useState<Baseline | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true;
    setFailed(false);
    versus(plan.plan_id)
      .then((d) => live && setData(d))
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
    };
  }, [plan]);

  if (failed) return <p className="muted">The comparison didn't load. Your plan is not affected. Open this tab again to retry.</p>;
  if (!data?.plan || !data.baseline)
    return (
      <p className="muted" role="status">
        Pricing the biggest names with the same budget…
      </p>
    );
  const rows = [
    { label: "Views", ours: data.plan.expected_views.median, theirs: data.baseline.expected_views.median },
    {
      label: "Likes and comments",
      ours: data.plan.expected_engagement.median,
      theirs: data.baseline.expected_engagement.median,
    },
  ];
  const [v] = rows;
  const title =
    v.theirs === 0
      ? "The biggest names don't fit this budget at all"
      : v.ours >= v.theirs * 1.5
        ? `${(v.ours / v.theirs).toFixed(1)} times the forecast views of buying the biggest names`
        : v.ours >= v.theirs
          ? "Slightly more views than buying the biggest names"
          : "Buying the biggest names would forecast more views here";
  return (
    <section className="versus">
      <h2>{title}</h2>
      <p className="muted">
        Same budget, same prices. The other option is {plural(data.baseline.creators_selected, "creator")} chosen only by
        follower count, without checking fit or reliability.
      </p>
      {rows.map((r) => {
        const max = Math.max(r.ours, r.theirs, 1);
        return (
          <div key={r.label} className="duel">
            <h4>{r.label}</h4>
            <div style={{ "--w": r.ours / max } as React.CSSProperties} className="ours">
              <i />
              <span>
                This plan <b>{count(r.ours)}</b>
              </span>
            </div>
            <div style={{ "--w": r.theirs / max } as React.CSSProperties}>
              <i />
              <span>
                Biggest names <b>{count(r.theirs)}</b>
              </span>
            </div>
          </div>
        );
      })}
      <p className="note">
        These are forecasts, not results. Our test on real 2018–19 posts was mixed and uncertain: plans tended to do better
        when prices track followers, but not when prices track past views.
      </p>
    </section>
  );
}
