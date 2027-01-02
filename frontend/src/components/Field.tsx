import { useEffect, useRef } from "react";
import { calm } from "../hooks/useTween";
import { fit, handoff, shuffled } from "../lib/dots";

interface Props {
  mode: "home" | "working";
  total: number;
  /** Creators still in play once the checks have run. */
  eligible?: number;
  chosen?: number;
}
type Point = [number, number, number];

/** Fill a ₹ with evenly spaced points on a front and a back face, `n` in all. */
function rupee(n: number): Point[] {
  const S = 300;
  const c = document.createElement("canvas");
  c.width = c.height = S;
  const g = c.getContext("2d", { willReadFrequently: true })!;
  g.font = `700 ${S * 0.98}px "Anek Latin Variable", "Segoe UI", sans-serif`;
  g.textAlign = "center";
  const m = g.measureText("₹");
  g.fillText("₹", S / 2, S / 2 + (m.actualBoundingBoxAscent - m.actualBoundingBoxDescent) / 2);
  const ink = g.getImageData(0, 0, S, S).data;
  const height = m.actualBoundingBoxAscent + m.actualBoundingBoxDescent;
  const cells = (step: number) => {
    const out: [number, number][] = [];
    for (let y = step / 2, r = 0; y < S; y += step * 0.87, r++)
      for (let x = r % 2 ? step : step / 2; x < S; x += step)
        if (ink[(Math.floor(y) * S + Math.floor(x)) * 4 + 3] > 128)
          out.push([((x - S / 2) / height) * 2, ((y - S / 2) / height) * 2]);
    return out;
  };
  let step = 30;
  while (step > 4 && cells(step).length * 2 < n) step -= 0.2;
  const faces = cells(step).flatMap(([x, y]): Point[] => [[x, y, 0.17], [x, y, -0.17]]);
  return Array.from({ length: n }, (_, i) => faces[i % faces.length]);
}

const sphere = (n: number): Point[] =>
  Array.from({ length: n }, (_, i) => {
    const y = 1 - (2 * i + 1) / n;
    const r = Math.sqrt(1 - y * y);
    return [Math.cos(i * 2.39996) * r, y, Math.sin(i * 2.39996) * r];
  });

// Back to front, in steps too fine to see as bands.
const STOPS = [[22, 84, 87], [42, 140, 131], [112, 220, 194], [214, 253, 240]];
const DEPTH = Array.from({ length: 48 }, (_, i) => {
  const at = (i / 47) * (STOPS.length - 1);
  const k = Math.min(Math.floor(at), STOPS.length - 2);
  return `rgb(${STOPS[k].map((c, j) => Math.round(c + (STOPS[k + 1][j] - c) * (at - k))).join(" ")})`;
});
/** On the home page a handful stand out: the few worth paying. */
const FEW = 9;

/** One dot per creator in the pool: a ₹ at rest, a globe that empties while the planner works. */
export function Field(props: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const latest = useRef(props);
  latest.current = props;
  const { total } = props;

  useEffect(() => {
    const el = canvas.current!;
    const order = shuffled(total);
    const ball = sphere(total);
    let glyph = rupee(total);
    let live = true;
    void document.fonts.load('700 100px "Anek Latin Variable"', "₹").then(() => live && (glyph = rupee(total)));

    // x, y, depth, radius, opacity
    const dots = Array.from({ length: total }, () => new Float32Array(5));
    const paint = Array.from({ length: total }, (_, i) => i);
    const hot = new Uint8Array(total);
    const still = calm();
    const mouse = { x: -999, y: -999, tilt: 0 };
    let started = false;
    let shake = 0;
    let last = performance.now();
    let frame = 0;
    let visible = true;

    const move = (e: PointerEvent) => {
      if (e.pointerType === "touch") return;
      const box = el.getBoundingClientRect();
      mouse.x = e.clientX - box.left;
      mouse.y = e.clientY - box.top;
    };
    const typed = () => (shake = 1);
    const io = new IntersectionObserver(([e]) => (visible = e.isIntersecting));
    io.observe(el);
    addEventListener("pointermove", move);
    document.addEventListener("input", typed);

    const draw = (now: number) => {
      frame = requestAnimationFrame(draw);
      // The first frame can be stamped slightly before the effect ran.
      const dt = Math.max(0, Math.min((now - last) / 1000, 0.05));
      last = now;
      if (!visible) return;
      const { mode, eligible, chosen } = latest.current;
      const [ctx, w, h] = fit(el);
      const box = el.getBoundingClientRect();
      const wide = w > 860;
      const home = mode === "home";
      const cx = wide ? w * 0.755 : w / 2;
      const cy = wide ? h * 0.49 : home ? h - 196 : h * 0.27;
      const size = wide ? Math.min(h * (home ? 0.36 : 0.35), w * 0.21, 350) : home ? 112 : Math.min(h * 0.2, w * 0.36);
      mouse.tilt += ((mouse.x < 0 ? 0 : (mouse.x - cx) / w) - mouse.tilt) * Math.min(dt * 3, 1);
      const yaw = still ? 0.42 : home ? Math.sin(now / 2600) * 0.5 + mouse.tilt * 0.7 : now / 2400;
      const [sin, cos] = [Math.sin(yaw), Math.cos(yaw)];
      const dot = size * Math.min(Math.sqrt(783 / Math.max(total, 1)), 1.85) * (home ? 0.0325 : 0.029);
      shake *= Math.exp(-dt * 5);

      // By the clock, not by frames, so a slow start cannot leave the dots behind the text.
      if (handoff.lift === -1) handoff.lift = now;
      const lift = handoff.lift === undefined ? Infinity : (now - handoff.lift) / 450;
      const speed = Math.min(lift, 1) ** 2;
      const had = handoff.points.length;
      handoff.points.length = total;
      for (let k = 0; k < total; k++) {
        const i = order[k]; // k is the rank: the chosen come first, then the rest of the eligible.
        const out = !home && eligible !== undefined && k >= eligible;
        const picked = !home && chosen !== undefined && k < chosen;
        let [x, y, z] = home ? glyph[i] : ball[i];
        if (!home) {
          const reach = picked ? 0.42 : out ? 1.12 : eligible !== undefined ? 0.74 : 1;
          if (picked) [x, y, z] = [Math.cos((k / chosen!) * 6.283), Math.sin(k * 2.4) * 0.6, Math.sin((k / chosen!) * 6.283)];
          x *= reach;
          y *= reach;
          z *= reach;
        }
        const rz = z * cos - x * sin;
        const rx = x * cos + z * sin;
        const near = 1 / (1 - rz * 0.24);
        let tx = cx + rx * near * size;
        let ty = cy + y * near * size;
        const [dx, dy] = [tx - mouse.x, ty - mouse.y];
        const far = Math.hypot(dx, dy);
        if (!still && far < 110) {
          const push = ((1 - far / 110) ** 2 * 62) / (far || 1);
          tx += dx * push;
          ty += dy * push;
        }
        const wave = still ? 1 : 1 + (home ? shake * 0.5 : eligible === undefined ? 0.3 : 0.06) * Math.sin(now / (home ? 90 : 240) + y * 5 + i * 0.02);
        const r = dot * near * (home && k < FEW ? 1.75 : picked ? 3.4 : out ? 0.5 : eligible !== undefined && !home ? 1.5 : 1) * wave;
        const d = dots[i];
        if (!started) {
          // Arrive from wherever the dots were, or from a loose cloud.
          const from = now - handoff.at < 1500 ? (handoff.points[k] ?? (lift < 3 ? handoff.points[k % had] : undefined)) : undefined;
          d[0] = still ? tx : from ? from[0] - box.left : cx + (((i * 97) % 200) / 100 - 1) * size * 2.1;
          if (lift < 1 && handoff.size) [d[3], d[4]] = [handoff.size * (k < FEW ? 1.95 : 1), 1];
          d[1] = still ? ty : from ? from[1] - box.top : cy + (((i * 61) % 200) / 100 - 1) * size * 1.5;
        }
        // Each dot has its own pace, so shapes form like a flock rather than a slide.
        const rate = 4.2 + ((i * 37) % 50) / 10;
        const pull = still ? 1 : 1 - Math.exp(-dt * rate * speed);
        const fade = still ? 1 : 1 - Math.exp(-dt * rate);
        d[0] += (tx - d[0]) * pull;
        d[1] += (ty - d[1]) * pull;
        d[2] = rz;
        hot[i] = picked || (home && k < FEW) ? 1 : 0;
        d[3] += (r - d[3]) * fade;
        d[4] += ((out ? 0.4 : 1) - d[4]) * fade;
        handoff.points[k] = [d[0] + box.left, d[1] + box.top];
      }
      handoff.at = now;
      started = true;
      handoff.taken = true;
      paint.sort((a, b) => hot[a] - hot[b] || dots[a][2] - dots[b][2]);
      const span = home ? 0.5 : 1;
      for (const i of paint) {
        const [x, y, z, r, a] = dots[i];
        const level = Math.round((Math.max(-1, Math.min(z / span, 1)) + 1) * 0.5 * (DEPTH.length - 1));
        ctx.globalAlpha = a;
        ctx.fillStyle = hot[i] ? "#ff6b4a" : DEPTH[level];
        ctx.beginPath();
        ctx.arc(x, y, Math.max(r, 0), 0, 7);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    };
    frame = requestAnimationFrame(draw);
    return () => {
      live = false;
      cancelAnimationFrame(frame);
      io.disconnect();
      removeEventListener("pointermove", move);
      document.removeEventListener("input", typed);
    };
  }, [total]);

  return <canvas ref={canvas} className="dots" aria-hidden="true" />;
}
