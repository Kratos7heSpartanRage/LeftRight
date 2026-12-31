import { useEffect, useMemo, useRef, useState } from "react";
import type { Curve } from "../lib/api";
import { count, rupees, shortRupees } from "../lib/format";

const H = 260;
const PAD = { top: 62, right: 14, bottom: 30, left: 14 };

interface Props {
  curve: Curve | null;
  budget: number;
  views: number;
  busy: boolean;
  /** Called while dragging with an estimate, and with null when the drag ends. */
  onPreview: (p: { budget: number; views: number } | null) => void;
  onCommit: (budget: number) => void;
}

/** The slider is the chart: drag along what each budget would buy. */
export function BudgetCurve({ curve, budget, views, busy, onPreview, onCommit }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(640);
  const [drag, setDrag] = useState<number | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const latest = useRef(budget);

  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setWidth(e.contentRect.width));
    ro.observe(box.current!);
    return () => ro.disconnect();
  }, []);
  useEffect(() => () => clearTimeout(timer.current), []);

  const points = useMemo(() => {
    const ok = (curve?.points ?? []).filter((p) => p.feasible && p.budget_inr !== budget);
    return [...ok.map((p) => ({ x: p.budget_inr, y: p.expected_views!.median })), { x: budget, y: views }].sort(
      (a, b) => a.x - b.x,
    );
  }, [curve, budget, views]);

  const min = points[0].x;
  const max = points[points.length - 1].x;
  const top = Math.max(...points.map((p) => p.y)) * 1.08;
  const sx = (v: number) => PAD.left + ((v - min) / Math.max(max - min, 1)) * (width - PAD.left - PAD.right);
  const sy = (v: number) => H - PAD.bottom - (v / top) * (H - PAD.top - PAD.bottom);
  const at = (b: number) => {
    const i = Math.max(1, points.findIndex((p) => p.x >= b));
    const [p, q] = [points[i - 1], points[i] ?? points[i - 1]];
    return q.x === p.x ? p.y : p.y + ((q.y - p.y) * (b - p.x)) / (q.x - p.x);
  };

  const here = drag ?? budget;
  const hereViews = drag === null ? views : at(drag);
  const line = points.map((p) => `${sx(p.x)},${sy(p.y)}`).join("L");
  const loading = !curve;

  const change = (value: number) => {
    latest.current = value;
    setDrag(value);
    onPreview({ budget: value, views: at(value) });
    clearTimeout(timer.current);
    timer.current = setTimeout(commit, 700); // Covers keyboard use, which has no "release".
  };
  const commit = () => {
    clearTimeout(timer.current);
    setDrag(null);
    if (latest.current !== budget) onCommit(latest.current);
    else onPreview(null);
  };

  // Where the next lakh starts buying much less than the first lakhs did.
  const first = points.length > 2 ? (points[1].y - points[0].y) / (points[1].x - points[0].x) : 0;
  const last = points.length > 2 ? (points.at(-1)!.y - points.at(-2)!.y) / (points.at(-1)!.x - points.at(-2)!.x) : 0;

  return (
    <div className="curve" ref={box} data-loading={loading} data-busy={busy}>
      <svg width={width} height={H} aria-hidden="true">
        <defs>
          <clipPath id="upto">
            <rect x="0" y="0" width={sx(here)} height={H} />
          </clipPath>
        </defs>
        {!loading && points.length > 1 && (
          <>
            <path d={`M${sx(min)},${H - PAD.bottom}L${line}L${sx(max)},${H - PAD.bottom}Z`} fill="var(--tint)" />
            <path
              clipPath="url(#upto)"
              d={`M${sx(min)},${H - PAD.bottom}L${line}L${sx(max)},${H - PAD.bottom}Z`}
              fill="var(--mint)"
            />
            <path d={`M${line}`} fill="none" stroke="var(--ink)" strokeWidth="2.5" strokeLinejoin="round" />
            <line x1={sx(here)} x2={sx(here)} y1={sy(hereViews)} y2={H - PAD.bottom} stroke="var(--ink)" strokeWidth="1.5" />
            <g className="thumb" transform={`translate(${sx(here)} ${sy(hereViews)})`}>
              <circle r="16" />
              <path d="M-4 -4.5L-8.5 0L-4 4.5M4 -4.5L8.5 0L4 4.5" />
            </g>
            <text x={sx(min)} y={H - 8}>
              {shortRupees(min)}
            </text>
            <text x={sx(max)} y={H - 8} textAnchor="end">
              {shortRupees(max)}
            </text>
          </>
        )}
      </svg>
      {!loading && (
        // Shifting by the same share as the handle keeps the label inside the chart at both ends.
        <div
          className="curve-label"
          aria-hidden="true"
          style={{
            left: sx(here),
            top: sy(hereViews) - 26,
            transform: `translate(${(-100 * sx(here)) / width}%, -100%)`,
          }}
        >
          <b>{shortRupees(here)}</b> about {count(hereViews)} views
        </div>
      )}
      {loading ? (
        <p className="curve-wait">Working out what other budgets would buy…</p>
      ) : (
        <input
          type="range"
          id="budget"
          min={min}
          max={max}
          step={10000}
          value={here}
          aria-label="Budget"
          aria-valuetext={`${rupees(here)}, about ${count(hereViews)} views`}
          onChange={(e) => change(+e.target.value)}
          onPointerUp={commit}
        />
      )}
      {!loading && first > 0 && (
        <p className="note">
          {last < first * 0.6
            ? `At the top of this range, an extra ₹1 lakh buys about ${count(last * 1e5)} more views. At the bottom it buys ${count(first * 1e5)}.`
            : `Across this range, each extra ₹1 lakh buys roughly ${count(((points.at(-1)!.y - points[0].y) / (max - min)) * 1e5)} more views.`}
        </p>
      )}
    </div>
  );
}
