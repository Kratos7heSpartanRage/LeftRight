import { RotateCcw } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Exclusion, Plan } from "../lib/api";
import { calm } from "../hooks/useTween";
import { fit, handoff } from "../lib/dots";
import { alias, plural, rupees, shortRupees } from "../lib/format";

interface Node {
  id: string;
  name: string;
  fit: number;
  steady: number;
  spend: number;
  /** The first check this creator didn't pass; 9 when they passed them all. */
  fails: number;
  nudge: [number, number];
  exclusion?: Exclusion;
}

const failsAt = (codes: string[]) =>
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
  ["get the money", "From the rest, the optimizer picks the group that makes your budget go furthest. Bigger circle, more money."],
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
  onPick: (id: string) => void;
  onAsk: (e: Exclusion) => void;
}

/** Every creator considered, where they scored, and who was left at each check. */
export function DecisionMap(props: Props) {
  const { plan, minFit, minSteady } = props;
  const canvas = useRef<HTMLCanvasElement>(null);
  const [step, setStep] = useState(props.play && !calm() ? 0 : LAST);
  const [playing, setPlaying] = useState(props.play && !calm());
  const [tip, setTip] = useState<{ node: Node; x: number; y: number; w: number } | null>(null);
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
      ...plan.allocations.map((a) => ({ ...base(a), spend: a.allocated_spend_inr, fails: 9 })),
      ...plan.exclusions
        .map((e) => ({ ...base(e), spend: 0, fails: failsAt(e.reason_codes), exclusion: e }))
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
      return { px, py, pad };
    };
    let axes: ReturnType<typeof place>;

    const draw = (now: number) => {
      frame = requestAnimationFrame(draw);
      // The first frame can be stamped slightly before the effect ran.
      const dt = Math.max(0, Math.min((now - last) / 1000, 0.05));
      last = now;
      if (!visible) return;
      const { step, active } = latest.current;
      const [ctx, w, h] = fit(el);
      if (size !== `${w}x${h}`) {
        size = `${w}x${h}`;
        axes = place(w, h);
      }
      const { px, py, pad } = axes;
      const [gx, gy] = [px(minFit), py(minSteady)];

      // The part of the map where a creator passes both scores.
      ctx.fillStyle = "rgb(143 240 210 / .09)";
      ctx.beginPath();
      ctx.roundRect(gx, 4, w - gx, gy - 4, 14);
      ctx.fill();
      ctx.strokeStyle = "rgb(143 240 210 / .28)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(gx, 4);
      ctx.lineTo(gx, h - pad.b);
      ctx.moveTo(pad.l, gy);
      ctx.lineTo(w, gy);
      ctx.stroke();
      ctx.font = '14px "Anek Latin Variable", "Segoe UI", sans-serif';
      ctx.fillStyle = "#a9cdca";
      ctx.textAlign = "left";
      ctx.fillText("Closer to your product →", pad.l, h - 10);
      ctx.textAlign = "center";
      ctx.fillText(`${Math.round(minFit * 100)} needed`, Math.max(gx, 250), h - 10);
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
        const out = n.fails <= step;
        const picked = step === LAST && n.spend > 0;
        const hot = active === n.id;
        const tr = picked ? big : hot ? 7 : out ? 2 : step >= 3 ? 5 : 3.4;
        let d = sim.current.get(n.id);
        if (!d) {
          const from = adopt ? handoff.points[k % handoff.points.length] : undefined;
          d = new Float32Array([from ? from[0] - box.left : w * 0.5, from ? from[1] - box.top : h * 0.5, 2, 1, 0]);
          if (!from) [d[0], d[1]] = [tx, ty];
          sim.current.set(n.id, d);
        }
        const pull = still ? 1 : 1 - Math.exp(-dt * (3.4 + ((k * 37) % 40) / 14));
        d[0] += (tx - d[0]) * pull;
        d[1] += (ty - d[1]) * pull;
        d[2] += (tr - d[2]) * pull;
        d[3] += ((out && !hot ? 0.34 : 1) - d[3]) * pull;
        d[4] += ((picked ? 1 : 0) - d[4]) * pull;
        ctx.globalAlpha = d[3];
        ctx.fillStyle = d[4] > 0.35 ? "#ff6b4a" : out ? "#6fb5ab" : "#8ff0d2";
        ctx.beginPath();
        ctx.arc(d[0], d[1], d[2], 0, 7);
        ctx.fill();
        if (hot || picked) {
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
        list.push({ node: n, x: d[0], y: d[1], r: d[2] });
      }
      ctx.globalAlpha = 1;
      hits.current = list;
    };
    frame = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(frame);
      io.disconnect();
    };
  }, [nodes, plan, minFit, minSteady]);

  const under = (e: React.PointerEvent | React.MouseEvent) => {
    const box = canvas.current!.getBoundingClientRect();
    const [x, y] = [e.clientX - box.left, e.clientY - box.top];
    let best: (typeof hits.current)[number] | undefined;
    let least = 14;
    for (const h of hits.current) {
      const d = Math.hypot(h.x - x, h.y - y) - (h.node.spend ? h.r : 0);
      if (d <= least) [best, least] = [h, d];
    }
    return best && { ...best, w: box.width };
  };
  const leave = () => {
    setTip(null);
    props.onHover(null);
  };

  return (
    <div className="map">
      <div className="map-box">
        <canvas
          ref={canvas}
          aria-hidden="true"
          style={{ cursor: tip ? "pointer" : "default" }}
          onPointerMove={(e) => {
            const h = e.pointerType === "touch" ? undefined : under(e);
            if (h?.node.id === tip?.node.id) return;
            setTip(h ? { node: h.node, x: h.x, y: h.y - h.r, w: h.w } : null);
            props.onHover(h?.node.id ?? null);
          }}
          onPointerLeave={leave}
          onClick={(e) => {
            const h = under(e);
            if (!h) return;
            leave();
            if (h.node.exclusion) props.onAsk(h.node.exclusion);
            else props.onPick(h.node.id);
          }}
        />
        {tip && (
          <p className="tip" style={{ left: tip.x, top: tip.y - 10, transform: `translate(${(-100 * tip.x) / tip.w}%, ${tip.y < 100 ? "28px" : "-100%"})` }}>
            <b>{tip.node.name}</b>
            Product fit {Math.round(tip.node.fit * 100)}, steadiness {Math.round(tip.node.steady * 100)}
            <span>{tip.node.spend ? `Gets ${rupees(tip.node.spend)}. Select to see why.` : "Not in the plan. Select to ask why."}</span>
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
          {STEPS[step][1]}
          {step === 0 && unpriced > 0 && ` ${unpriced} more couldn't be priced.`}
        </span>
        <button className="quiet" disabled={playing} onClick={() => (setStep(0), setPlaying(true))}>
          <RotateCcw size={16} aria-hidden="true" /> Replay
        </button>
      </p>
    </div>
  );
}
