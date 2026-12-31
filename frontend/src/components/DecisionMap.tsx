import { RotateCcw } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Counterfactual, Patch, Plan } from "../lib/api";
import { calm } from "../hooks/useTween";
import { fit, handoff } from "../lib/dots";
import { alias, count, plural, rupees, shortRupees, signed } from "../lib/format";
import type { Strictness } from "./Controls";
import { whatIf } from "./Inspector";

interface Node {
  id: string;
  name: string;
  fit: number;
  steady: number;
  spend: number;
  /** The first check this creator didn't pass; 9 when they passed them all. */
  fails: number;
  nudge: [number, number];
  /** Shows warning signs, whatever the other two scores say. */
  flagged: boolean;
  /** Held back by a check, so adding them needs a deliberate review. */
  guarded: boolean;
}

export const failsAt = (codes: string[]) =>
  codes.includes("HIGH_ANOMALY_FLAG") || codes.includes("SAFETY_GATE_FAILED")
    ? 1
    : codes.includes("RELIABILITY_BELOW_MIN")
      ? 2
      : codes.includes("BRAND_FIT_BELOW_MIN")
        ? 3
        : 9;

const LAST = 4;
const STEPS: [string, string][] = [
  ["considered", "Every creator in the pool, placed by how close they are to your product and how steady their engagement is."],
  ["no warning signs", "Creators with unusual engagement or a brand-safety concern drop out first."],
  ["steady enough", "Next go the ones whose results swing too much to forecast."],
  ["fit your product", "Then anyone whose recent videos aren't close enough to what you're launching."],
  ["get the money", "From the rest, the optimizer picks the group that makes your budget go furthest."],
];

interface Props {
  plan: Plan;
  minFit: number;
  minSteady: number;
  /** Everyone in the pool, including any the planner could not price. */
  pool?: number;
  /** Play the narrowing-down once on arrival. */
  play: boolean;
  active: string | null;
  onHover: (id: string | null) => void;
  onLook: (id: string) => void;
  onDrop: (id: string) => void;
  onAdd: (id: string) => void;
  /** The limits being tried out while a line is dragged. */
  strict: Strictness | null;
  onStrict?: (s: Strictness | null) => void;
  onSettle: (patch: Patch) => void;
}

/** Every creator considered, where they scored, and who was left at each check. */
export function DecisionMap(props: Props) {
  const { plan, minFit, minSteady } = props;
  const canvas = useRef<HTMLCanvasElement>(null);
  const [step, setStep] = useState(props.play && !calm() ? 0 : LAST);
  const [playing, setPlaying] = useState(props.play && !calm());
  const [tip, setTip] = useState<{ node: Node; x: number; y: number; r: number; w: number } | null>(null);
  const latest = useRef({ ...props, step });
  latest.current = { ...props, step };

  const nodes = useMemo<Node[]>(() => {
    const nudge = (id: string): [number, number] => {
      let n = 11;
      for (const ch of id) n = (n * 31 + ch.charCodeAt(0)) % 100003;
      return [(n % 101) / 50 - 1, ((n * 7) % 103) / 51 - 1];
    };
    const base = (a: { creator_id: string; display_alias: string; audit_evidence: { brand_fit: number; reliability: number } }) => ({
      id: a.creator_id,
      name: alias(a.display_alias),
      fit: a.audit_evidence.brand_fit,
      steady: a.audit_evidence.reliability,
      nudge: nudge(a.creator_id),
    });
    return [
      ...plan.allocations.map((a) => ({ ...base(a), spend: a.allocated_spend_inr, fails: 9, flagged: false, guarded: false })),
      ...plan.exclusions
        .map((e) => ({ ...base(e), spend: 0, fails: failsAt(e.reason_codes), flagged: failsAt(e.reason_codes) === 1, guarded: e.exclusion_type === "guardrail" }))
        .sort((a, b) => b.fails - a.fails),
    ];
  }, [plan]);
  const counts = [0, 1, 2, 3].map((k) => nodes.filter((n) => n.fails > k).length).concat(plan.allocations.length);

  const unpriced = (props.pool ?? 0) - counts[0];

  useEffect(() => {
    if (!playing) return;
    if (step >= LAST) return setPlaying(false);
    const timer = setTimeout(() => setStep(step + 1), step ? 1100 : 1500);
    return () => clearTimeout(timer);
  }, [playing, step]);
  // A changed plan is about who is in it now.
  const first = useRef(plan);
  useEffect(() => {
    if (first.current === plan) return;
    setPlaying(false);
    setStep(LAST);
    setTip(null);
  }, [plan]);

  // Dots keep their place between versions of a plan: x, y, radius, opacity, warmth.
  const sim = useRef(new Map<string, Float32Array>());
  const gates = useRef({ x: 0, y: 0, fit: (_: number): number => 0, steady: (_: number): number => 0 });
  const held = useRef<{ node: Node; x: number; y: number } | null>(null);
  const hits = useRef<{ node: Node; x: number; y: number; r: number }[]>([]);
  useEffect(() => {
    const el = canvas.current!;
    const still = calm();
    let last = performance.now();
    let frame = 0;
    let visible = true;
    let size = "";
    let spots = new Map<string, [number, number, number]>();
    const io = new IntersectionObserver(([e]) => (visible = e.isIntersecting));
    io.observe(el);

    // The checks sit mid-map, so the crowded low end doesn't squeeze out the part that matters.
    const scale = (v: number, gate: number, share: number) =>
      v < gate ? (v / gate) * share : share + ((v - gate) / (1 - gate || 1)) * (1 - share);
    const place = (w: number, h: number) => {
      const pad = { l: 34, r: 16, t: 18, b: 36 };
      const px = (v: number) => pad.l + scale(v, minFit, 0.52) * (w - pad.l - pad.r);
      const py = (v: number) => h - pad.b - scale(v, minSteady, 0.42) * (h - pad.t - pad.b);
      const reach = Math.min(w, h) * 0.19;
      spots = new Map(
        nodes.map((n) => [
          n.id,
          [
            Math.max(pad.l + 3, px(n.fit) + n.nudge[0] * 7),
            Math.min(h - pad.b - 3, py(n.steady) + n.nudge[1] * 9),
            n.spend ? Math.max(10, reach * Math.sqrt(n.spend / plan.summary.budget_inr)) : 0,
          ],
        ]),
      );
      const chosen = nodes.filter((n) => n.spend);
      const big = chosen.map((n) => spots.get(n.id)!);
      for (let turn = 0; turn < 160; turn++)
        for (let i = 0; i < big.length; i++) {
          const a = big[i];
          for (let j = 0; j < i; j++) {
            const b = big[j];
            const [dx, dy] = [a[0] - b[0] || 0.1, a[1] - b[1] || 0.1];
            const gap = Math.hypot(dx, dy);
            const over = a[2] + b[2] + 3 - gap;
            if (over <= 0) continue;
            const [mx, my] = [((dx / gap) * over) / 2, ((dy / gap) * over) / 2];
            a[0] += mx;
            a[1] += my;
            b[0] -= mx;
            b[1] -= my;
          }
          // Moving a circle aside must not move it out of the part of the map it earned.
          const { fit, steady } = chosen[i];
          a[0] = Math.max((fit >= minFit ? px(minFit) : pad.l) + a[2] + 3, Math.min(w - a[2] - 3, a[0]));
          a[1] = Math.max(a[2] + 7, Math.min((steady >= minSteady ? py(minSteady) : h - pad.b) - a[2] - 3, a[1]));
        }
      // And back again, to read a limit off the place a line was dragged to.
      const value = (share: number, gate: number, at: number) =>
        share < at ? (share / at) * gate : gate + ((share - at) / (1 - at)) * (1 - gate);
      gates.current = {
        x: px(minFit),
        y: py(minSteady),
        fit: (x) => value((x - pad.l) / (w - pad.l - pad.r), minFit, 0.52),
        steady: (y) => value((h - pad.b - y) / (h - pad.t - pad.b), minSteady, 0.42),
      };
      return { px, py, pad };
    };
    let axes: ReturnType<typeof place>;

    const draw = (now: number) => {
      frame = requestAnimationFrame(draw);
      // The first frame can be stamped slightly before the effect ran.
      const dt = Math.max(0, Math.min((now - last) / 1000, 0.05));
      last = now;
      if (!visible) return;
      const { step, active, strict } = latest.current;
      const [ctx, w, h] = fit(el);
      if (size !== `${w}x${h}`) {
        size = `${w}x${h}`;
        axes = place(w, h);
      }
      const { px, py, pad } = axes;
      const [gx, gy] = [px(strict?.fit ?? minFit), py(strict?.steady ?? minSteady)];

      // The part of the map where a creator passes both scores.
      ctx.fillStyle = "rgb(143 240 210 / .09)";
      ctx.beginPath();
      ctx.roundRect(gx, 4, w - gx, gy - 4, 14);
      ctx.fill();
      ctx.strokeStyle = strict ? "#8ff0d2" : "rgb(143 240 210 / .45)";
      ctx.lineWidth = strict ? 2 : 1.25;
      ctx.beginPath();
      ctx.moveTo(gx, 4);
      ctx.lineTo(gx, h - pad.b);
      ctx.moveTo(pad.l, gy);
      ctx.lineTo(w, gy);
      ctx.stroke();
      if (latest.current.onStrict)
        for (const [x, y, wide] of [[gx, h - pad.b - 22, 0], [w - 26, gy, 1]] as const) {
          ctx.fillStyle = "#fff";
          ctx.beginPath();
          ctx.roundRect(x - (wide ? 17 : 7), y - (wide ? 7 : 17), wide ? 34 : 14, wide ? 14 : 34, 7);
          ctx.fill();
          ctx.fillStyle = "#063a40";
          for (const k of [-5, 0, 5]) {
            ctx.beginPath();
            ctx.arc(x + (wide ? k : 0), y + (wide ? 0 : k), 1.5, 0, 7);
            ctx.fill();
          }
        }
      ctx.font = '14px "Anek Latin Variable", "Segoe UI", sans-serif';
      ctx.fillStyle = "#a9cdca";
      ctx.textAlign = "left";
      ctx.fillText("Closer to your product →", pad.l, h - 10);
      ctx.textAlign = "center";
      ctx.fillText(`${Math.round((strict?.fit ?? minFit) * 100)} needed`, Math.max(gx, 250), h - 10);
      ctx.save();
      ctx.translate(16, h - pad.b);
      ctx.rotate(-Math.PI / 2);
      ctx.textAlign = "left";
      ctx.fillText("Steadier engagement →", 0, 0);
      ctx.restore();

      const box = el.getBoundingClientRect();
      const adopt = now - handoff.at < 2500 && handoff.points.length > 0;
      const list: typeof hits.current = [];
      // The chosen come first in the list and are painted last, on top.
      for (let k = nodes.length - 1; k >= 0; k--) {
        const n = nodes[k];
        const [tx, ty, big] = spots.get(n.id)!;
        const pass = strict && !n.flagged && n.fit >= strict.fit && n.steady >= strict.steady;
        const out = strict ? !pass : n.fails <= step;
        const picked = step === LAST && n.spend > 0;
        const hot = active === n.id;
        const tr = picked ? big : hot ? 7 : out ? 2 : step >= 3 || strict ? 5 : 3.4;
        let d = sim.current.get(n.id);
        if (!d) {
          const from = adopt ? handoff.points[k % handoff.points.length] : undefined;
          d = new Float32Array([from ? from[0] - box.left : w * 0.5, from ? from[1] - box.top : h * 0.5, 2, 1, 0]);
          if (!from) [d[0], d[1]] = [tx, ty];
          sim.current.set(n.id, d);
        }
        const grip = held.current?.node === n ? held.current : null;
        const pull = still ? 1 : 1 - Math.exp(-dt * (3.4 + ((k * 37) % 40) / 14));
        d[0] += (tx - d[0]) * pull;
        d[1] += (ty - d[1]) * pull;
        if (grip) {
          ctx.globalAlpha = 0.7;
          ctx.strokeStyle = "#fff";
          ctx.lineWidth = 1.5;
          ctx.setLineDash([2, 7]);
          ctx.beginPath();
          ctx.moveTo(tx, ty);
          ctx.lineTo(grip.x, grip.y);
          ctx.stroke();
          ctx.setLineDash([]);
          [d[0], d[1]] = [grip.x, grip.y];
        }
        d[2] += ((grip ? Math.max(tr, 15) : tr) - d[2]) * pull;
        d[3] += ((out && !hot ? 0.34 : 1) - d[3]) * pull;
        d[4] += ((picked ? 1 : 0) - d[4]) * pull;
        ctx.globalAlpha = d[3];
        ctx.fillStyle = d[4] > 0.35 ? "#ff6b4a" : out ? "#6fb5ab" : "#8ff0d2";
        ctx.beginPath();
        ctx.arc(d[0], d[1], d[2], 0, 7);
        ctx.fill();
        if (hot || picked || grip) {
          ctx.strokeStyle = hot ? "#fff" : "#063a40";
          ctx.lineWidth = hot ? 3 : 1.5;
          ctx.stroke();
        }
        if (picked && d[2] > 21) {
          ctx.fillStyle = "#2a0a02";
          ctx.font = `640 ${Math.min(22, d[2] * 0.44)}px "Anek Latin Variable", "Segoe UI", sans-serif`;
          ctx.textAlign = "center";
          ctx.fillText(shortRupees(n.spend), d[0], d[1] + d[2] * 0.14);
        }
        handoff.points[k] = [d[0] + box.left, d[1] + box.top]; // So going back, the dots fly home.
        list.push({ node: n, x: d[0], y: d[1], r: d[2] });
      }
      ctx.globalAlpha = 1;
      handoff.points.length = nodes.length;
      handoff.at = now;
      hits.current = list;
    };
    frame = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(frame);
      io.disconnect();
    };
  }, [nodes, plan, minFit, minSteady]);

  const point = (e: React.PointerEvent | React.MouseEvent) => {
    const box = canvas.current!.getBoundingClientRect();
    return { x: e.clientX - box.left, y: e.clientY - box.top, w: box.width };
  };
  const under = (e: React.PointerEvent | React.MouseEvent) => {
    const { x, y, w } = point(e);
    let best: (typeof hits.current)[number] | undefined;
    let least = 14;
    for (const h of hits.current) {
      const d = Math.hypot(h.x - x, h.y - y) - (h.node.spend ? h.r : 0);
      if (d <= least) [best, least] = [h, d];
    }
    return best && { ...best, w };
  };
  /** Which pass line the pointer is on, if any. */
  const line = (e: React.PointerEvent): "fit" | "steady" | null => {
    if (!props.onStrict) return null;
    const { x, y } = point(e);
    const { x: gx, y: gy } = gates.current;
    return Math.abs(x - gx) < 9 && y < canvas.current!.clientHeight - 34 ? "fit" : Math.abs(y - gy) < 9 && x > 34 ? "steady" : null;
  };
  const leave = () => {
    setTip(null);
    props.onHover(null);
  };

  // Dragging: a creator to the tray, or a pass line along its axis.
  const press = useRef<{ x: number; y: number; node?: Node; line?: "fit" | "steady"; moved: boolean } | null>(null);
  const dragged = useRef(false); // A drag ends in a click event too; that one is not a click.
  const tray = useRef<HTMLDivElement>(null);
  const [carry, setCarry] = useState<{ node: Node; over: boolean } | null>(null);
  const [effect, setEffect] = useState<Counterfactual | null>(null);
  const [cursor, setCursor] = useState("default");
  const overTray = (e: React.PointerEvent) => {
    const b = tray.current?.getBoundingClientRect();
    return !!b && e.clientX > b.left - 12 && e.clientX < b.right + 12 && e.clientY > b.top - 12 && e.clientY < b.bottom + 12;
  };
  const release = () => {
    held.current = null;
    setCarry(null);
    setEffect(null);
  };
  const down = (e: React.PointerEvent<HTMLCanvasElement>) => {
    press.current = null;
    dragged.current = false;
    if (e.pointerType === "touch" || e.button) return;
    const node = under(e)?.node;
    const edge = node?.spend ? null : line(e);
    if (!node && !edge) return;
    press.current = { ...point(e), node: edge ? undefined : node, line: edge ?? undefined, moved: false };
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const move = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (e.pointerType === "touch") return;
    const at = point(e);
    const p = press.current;
    if (p && !p.moved && Math.hypot(at.x - p.x, at.y - p.y) < 5) return;
    if (p?.line) {
      p.moved = true;
      const now = props.strict ?? { fit: minFit, steady: minSteady };
      const read = p.line === "fit" ? gates.current.fit(at.x) : gates.current.steady(at.y);
      props.onStrict!({ ...now, [p.line]: Math.round(Math.max(0.3, Math.min(0.95, read)) * 100) / 100 });
      leave();
      return;
    }
    if (p?.node) {
      if (!p.moved) {
        p.moved = true;
        leave();
        setPlaying(false);
        setStep(LAST);
        const { node } = p;
        whatIf(plan.plan_id, node.id)
          .then((a) => held.current?.node === node && setEffect(a))
          .catch(() => {});
      }
      held.current = { node: p.node, x: at.x, y: at.y };
      const over = overTray(e);
      if (carry?.node !== p.node || carry.over !== over) setCarry({ node: p.node, over });
      return;
    }
    const h = under(e);
    const edge = h?.node.spend ? null : line(e);
    setCursor(edge ? (edge === "fit" ? "ew-resize" : "ns-resize") : h ? "grab" : "default");
    const next = edge ? undefined : h;
    if (next?.node.id === tip?.node.id) return;
    setTip(next ? { node: next.node, x: next.x, y: next.y, r: next.r, w: next.w } : null);
    props.onHover(next?.node.id ?? null);
  };
  const up = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const p = press.current;
    press.current = null;
    dragged.current = !!p?.moved;
    if (!p?.moved) return;
    if (p.line && props.strict) {
      const { fit, steady } = props.strict;
      if (fit === minFit && steady === minSteady) props.onStrict!(null);
      else props.onSettle({ ...(fit !== minFit && { min_brand_fit: fit }), ...(steady !== minSteady && { min_reliability: steady }) });
    }
    if (p.node && overTray(e)) {
      if (p.node.spend) props.onDrop(p.node.id);
      else if (p.node.guarded) props.onLook(p.node.id); // Held back by a check: review before adding.
      else props.onAdd(p.node.id);
    }
    release();
  };
  const trying = props.strict && nodes.filter((n) => !n.flagged && n.fit >= props.strict!.fit && n.steady >= props.strict!.steady).length;

  return (
    <div className="map">
      <div className="map-box">
        <canvas
          ref={canvas}
          aria-hidden="true"
          style={{ cursor: carry ? "grabbing" : cursor }}
          onPointerDown={down}
          onPointerMove={move}
          onPointerUp={up}
          onPointerCancel={() => {
            press.current = null;
            release();
            if (props.strict) props.onStrict?.(null);
          }}
          onPointerLeave={leave}
          onClick={(e) => {
            if (dragged.current) return void (dragged.current = false);
            const h = under(e);
            leave();
            if (h) props.onLook(h.node.id);
          }}
        />
        {carry && (
          <div className="tray" ref={tray} data-over={carry.over} data-out={carry.node.spend > 0}>
            <b>
              {carry.node.spend ? "Let go here to leave out " : carry.node.guarded ? "Let go here to review " : "Let go here to add "}
              {carry.node.name}
            </b>
            <span>
              {effect
                ? effect.feasible
                  ? `${signed(effect.median_views_delta ?? 0, count)} views, ${signed(effect.median_engagement_delta ?? 0, count)} likes and comments`
                  : "No plan works with this change"
                : "Working out what it would change…"}
            </span>
          </div>
        )}
        {tip && !carry && (
          <p className="tip" style={{ left: tip.x, top: tip.y < 130 ? tip.y + tip.r + 34 : tip.y - tip.r - 14, transform: `translate(${(-100 * tip.x) / tip.w}%, ${tip.y < 130 ? "0" : "-100%"})` }}>
            <b>{tip.node.name}</b>
            Product fit {Math.round(tip.node.fit * 100)}, steadiness {Math.round(tip.node.steady * 100)}
            <span>{tip.node.spend ? `Gets ${rupees(tip.node.spend)}. Click to see why, or drag them out.` : "Not in the plan. Click to ask why."}</span>
          </p>
        )}
      </div>
      <div className="gates" role="group" aria-label="How the pool was narrowed down">
        {STEPS.map(([label], k) => (
          <button
            key={label}
            aria-pressed={step === k}
            data-done={k <= step}
            onClick={() => (setPlaying(false), setStep(k))}
            aria-label={`${plural(counts[k], "creator")} ${label}`}
          >
            <i style={{ width: `${Math.max(Math.sqrt(counts[k] / counts[0]) * 100, 5)}%` }} />
            <b>{counts[k]}</b>
            <span>{label}</span>
          </button>
        ))}
      </div>
      <p className="gate-note">
        <span>
          {props.strict
            ? `${plural(trying ?? 0, "creator")} would pass with product fit ${Math.round(props.strict.fit * 100)} and steadiness ${Math.round(props.strict.steady * 100)}.`
            : STEPS[step][1]}
          {!props.strict && step === LAST && props.onStrict && " Drag a circle out, or drag a line to be more or less picky."}
          {!props.strict && step === 0 && unpriced > 0 && ` ${unpriced} more couldn't be priced.`}
        </span>
        <button className="quiet" disabled={playing} onClick={() => (setStep(0), setPlaying(true))}>
          <RotateCcw size={16} aria-hidden="true" /> Replay
        </button>
      </p>
    </div>
  );
}
