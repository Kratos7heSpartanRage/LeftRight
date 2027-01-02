import { useEffect, useRef } from "react";
import { getReady } from "../lib/api";
import { fit, handoff } from "../lib/dots";

/*
 * The name, acted out. One creator becomes thousands; they pour through a line and are sorted;
 * the sorted dots write "Left" and "Right". Left is swept away, and Right becomes the landing page's ₹.
 */

/** Seconds */
const BURST = 0.32;
const SORT = 1.35;
const SPREAD = 0.72; // between the first dot to be sorted and the last
const TRAVEL = 0.95;
const SORTED = SORT + SPREAD + TRAVEL;
const LENGTH = SORTED + 1.35; // time to read the name
/** Never keep anyone waiting longer than this for a slow server. */
const LIMIT = 6;
const LEAVE_MS = 1150;
/** How long one frame's streak looks back. */
const SHUTTER = 0.022;
/** The landing page picks out nine dots in coral; they are the same nine. */
const FEW = 9;

/** The crowd from far to near, then the sorted: skipped, worth paying, catching the light, the few. */
const COLOURS = ["#25706f", "#3d9a92", "#6cc9b8", "#a4ecd9", "#dcfff5", "#3c8482", "#9cf5da", "#e9fff8", "#ff6b4a"];
const [SKIP, PAY, LIT, HOT] = [5, 6, 7, 8];
const STRENGTH = [1, 0.5, 0.22];

const clamp = (v: number) => Math.max(0, Math.min(v, 1));
const out = (v: number) => 1 - (1 - clamp(v)) ** 4;
const inOut = (v: number) => {
  const t = clamp(v);
  return t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2;
};

interface Dot {
  right: boolean;
  hot: boolean;
  x: number; // its place in the word
  y: number;
  cloud: [number, number, number];
  start: number;
  gate: number; // where it crosses the line, -1 to 1
  pace: number;
  lastX: number; // where it was drawn a frame ago
  lastY: number;
}
interface Scene {
  w: number;
  h: number;
  dots: Dot[];
  size: number;
  /** Where the line stands: between the two words. */
  line: number;
  captions: { text: string; x: number; y: number; align: CanvasTextAlign }[];
}

/** Evenly spaced points inside a word. */
function write(word: string, px: number, step: number): { points: [number, number][]; width: number } {
  const c = document.createElement("canvas");
  const g = c.getContext("2d", { willReadFrequently: true })!;
  const font = `720 ${px}px "Anek Latin Variable", "Segoe UI", sans-serif`;
  g.font = font;
  const m = g.measureText(word);
  const width = m.actualBoundingBoxRight + m.actualBoundingBoxLeft;
  c.width = Math.ceil(width) + 2;
  c.height = Math.ceil(px * 1.3);
  g.font = font;
  g.fillText(word, m.actualBoundingBoxLeft, px);
  const ink = g.getImageData(0, 0, c.width, c.height).data;
  const points: [number, number][] = [];
  for (let y = step / 2, r = 0; y < c.height; y += step * 0.87, r++)
    for (let x = r % 2 ? step : step / 2; x < c.width; x += step)
      if (ink[(Math.floor(y) * c.width + Math.floor(x)) * 4 + 3] > 110) points.push([x, y - px]); // y from the baseline
  return { points, width };
}

function compose(w: number, h: number): Scene {
  let seed = 23;
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const stacked = w < 700 && h > w;
  const probe = (write("Right", 100, 50).width + (stacked ? 0 : write("Left", 100, 50).width + 9)) / 100;
  const px = stacked ? Math.min((w * 0.84) / probe, h * 0.24) : Math.min((w * 0.86) / probe, h * 0.5);
  const step = Math.max(px * 0.0285, 3.1);
  const left = write("Left", px, step);
  const right = write("Right", px, step);
  const gap = px * 0.045;
  const edge = (w - right.width) / 2;
  const line = stacked ? w / 2 : (w - left.width - right.width) / 2 + left.width;
  const at = stacked
    ? { left: [edge, h * 0.47 - px * 0.1], right: [edge, h * 0.47 + px * 0.9] }
    : { left: [line - gap - left.width, h / 2 + px * 0.28], right: [line + gap, h / 2 + px * 0.28] };

  const dots: Dot[] = [];
  const add = (points: [number, number][], [ox, oy]: number[], isRight: boolean) => {
    for (const [x, y] of points) {
      // A ball of creators, hollow enough that the first burst reads as a shell.
      const [a, z, r] = [rnd() * 6.283, rnd() * 2 - 1, 0.45 + 0.55 * Math.cbrt(rnd())];
      const flat = Math.sqrt(1 - z * z) * r;
      dots.push({
        right: isRight,
        hot: false,
        x: ox + x,
        y: oy + y,
        cloud: [Math.cos(a) * flat, Math.sin(a) * flat, z * r],
        start: SORT + rnd() * SPREAD,
        gate: rnd() * 2 - 1,
        pace: 0.7 + rnd() * 0.6,
        lastX: NaN,
        lastY: NaN,
      });
    }
  };
  add(right.points, at.right, true);
  // Shuffled, so the nine and the order they reach the landing page are spread over the word.
  for (let i = dots.length - 1; i > 0; i--) {
    const j = Math.floor(rnd() * (i + 1));
    [dots[i], dots[j]] = [dots[j], dots[i]];
  }
  dots.slice(0, FEW).forEach((d) => (d.hot = true));
  add(left.points, at.left, false);

  return {
    w,
    h,
    dots,
    size: step * 0.41,
    line,
    captions: stacked
      ? [
          { text: "who to skip", x: at.left[0] + 4, y: at.left[1] - px * 0.86, align: "left" },
          { text: "who to pay", x: at.right[0] + right.width - 4, y: at.right[1] + px * 0.42, align: "right" },
        ]
      : [
          { text: "who to skip", x: at.left[0] + 4, y: at.left[1] + px * 0.36, align: "left" },
          { text: "who to pay", x: at.right[0] + right.width - 4, y: at.right[1] + px * 0.36, align: "right" },
        ],
  };
}

export function Opening({ leaving, onLeave, onDone }: { leaving: boolean; onLeave: () => void; onDone: () => void }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const leave = useRef(onLeave);
  leave.current = onLeave;
  const over = useRef(leaving);
  over.current = leaving;

  useEffect(() => {
    if (leaving) {
      const timer = setTimeout(onDone, LEAVE_MS);
      return () => clearTimeout(timer);
    }
    const skip = (e: KeyboardEvent) => {
      if (["Tab", "Shift", "Control", "Alt", "Meta"].includes(e.key) || e.ctrlKey || e.metaKey || e.altKey) return;
      e.preventDefault(); // Or the key would also type into the brief that is about to take focus.
      leave.current();
    };
    addEventListener("keydown", skip);
    return () => removeEventListener("keydown", skip);
  }, [leaving, onDone]);

  useEffect(() => {
    const el = canvas.current!;
    const mouse = { x: -999, y: -999 };
    let scene: Scene | undefined;
    let ready = false;
    let t = 0;
    let gone = 0; // seconds since leaving
    let last = performance.now();
    let frame = 0;
    void getReady().catch(() => {}).finally(() => (ready = true));
    const move = (e: PointerEvent) => {
      if (e.pointerType !== "touch") [mouse.x, mouse.y] = [e.clientX, e.clientY];
    };
    addEventListener("pointermove", move);

    /** Where a dot is at a moment, and how near the viewer. One object, reused: this runs for every dot, every frame. */
    const spot = { x: 0, y: 0, near: 1 };
    const place = (d: Dot, at: number, s: Scene) => {
      const cx = s.line;
      const cy = s.h / 2;
      const u = inOut((at - d.start) / TRAVEL);
      spot.x = d.x;
      spot.y = d.y;
      spot.near = 1;
      if (u < 1) {
        // The crowd: bursts from one point and turns slowly in front of the viewer.
        const grow = out((at - BURST) / 1.1);
        const yaw = at * 0.55;
        const sin = Math.sin(yaw);
        const cos = Math.cos(yaw);
        const a = d.cloud[0];
        const c = d.cloud[2];
        const depth = 1 / (1.45 - (c * cos - a * sin) * grow);
        const reach = grow * Math.max(s.w, s.h) * 0.52 * depth;
        // Everyone passes the line on the way to a side.
        const p = (1 - u) ** 2;
        const q = 2 * u * (1 - u);
        const r = u * u;
        spot.x = (cx + (a * cos + c * sin) * reach) * p + cx * q + d.x * r;
        spot.y = (cy + d.cloud[1] * reach * 0.8) * p + (cy + d.gate * s.h * 0.34) * q + d.y * r;
        spot.near = depth * 1.45 * (1 - u) + u;
      }
    };
    const strokes = new Map<number, Path2D>();
    const points: [number, number][] = [];

    const draw = (now: number) => {
      frame = requestAnimationFrame(draw);
      if (!scene || now - last < 13) return; // 60 a second is plenty on faster screens.
      const dt = Math.max(0, Math.min((now - last) / 1000, 0.05));
      last = now;
      if (over.current) gone += dt;
      else t += dt;
      if (t > LENGTH && (ready || t > LIMIT)) leave.current();

      const [ctx, w, h] = fit(el);
      if (!w || !h) return; // Just removed from the page.
      if (w !== scene.w || h !== scene.h) scene = compose(w, h);
      const { dots, size, captions } = scene;
      const [cx, cy] = [scene.line, h / 2];
      ctx.lineCap = "round";

      // The line everyone is sorted by
      const open = out((t - SORT + 0.15) / 0.5) * (1 - inOut((t - SORTED + 0.35) / 0.5)) * clamp(1 - gone * 6);
      if (open > 0.01) {
        const reach = h * 0.46 * open;
        const shine = ctx.createLinearGradient(0, cy - reach, 0, cy + reach);
        shine.addColorStop(0, "rgb(200 255 240 / 0)");
        shine.addColorStop(0.5, "rgb(200 255 240 / 1)");
        shine.addColorStop(1, "rgb(200 255 240 / 0)");
        ctx.strokeStyle = shine;
        for (const [width, alpha] of [[46, 0.05], [18, 0.09], [2, 0.9]]) {
          ctx.globalAlpha = alpha * open;
          ctx.lineWidth = width;
          ctx.beginPath();
          ctx.moveTo(cx, cy - reach);
          ctx.lineTo(cx, cy + reach);
          ctx.stroke();
        }
      }

      // Dots are short strokes, so speed shows as a streak. Same colour, width and strength share one path.
      strokes.clear();
      const birth = out(t / 0.28);
      const taken = handoff.taken && gone > 0;
      let k = 0;
      const shutter = Math.min(SHUTTER / Math.max(dt, 0.001), 1);
      for (const d of dots) {
        if (d.right && taken) continue; // The landing page is drawing it now.
        place(d, t, scene);
        let { x, y } = spot;
        const { near } = spot;
        const side = clamp((t - d.start) / TRAVEL) > 0.5;
        if (gone > 0 && !d.right) {
          // Left is swept off its own side.
          x -= (Math.max(0, gone - (d.x / w) * 0.16) * d.pace) ** 2 * Math.max(w, 900) * 5;
          if (x < -80) continue;
        } else if (t > SORTED - 0.2 && gone === 0) {
          const dx = x - mouse.x;
          const dy = y - mouse.y;
          const far = Math.hypot(dx, dy);
          if (far < 90) {
            const shove = ((1 - far / 90) ** 2 * 34) / (far || 1);
            x += dx * shove;
            y += dy * shove;
          }
        }
        const px = Number.isNaN(d.lastX) ? x : x + (d.lastX - x) * shutter;
        const py = Number.isNaN(d.lastY) ? y : y + (d.lastY - y) * shutter;
        d.lastX = x;
        d.lastY = y;
        if (d.right) {
          const at = (points[k++] ??= [0, 0]);
          at[0] = x;
          at[1] = y;
        }
        // Once sorted, a light runs through Right.
        const front = cx + (t - SORTED + 0.1) * w * 0.95;
        const shimmer = d.right && side ? Math.exp(-(((d.x - front) / (w * 0.035)) ** 2)) * 0.55 : 0;
        const r = size * near * (d.hot && side ? 1.95 : 1) * (1 + shimmer);
        const colour = !side ? Math.round(clamp((near - 0.62) / 1.1) * 4) : d.hot ? HOT : shimmer > 0.2 ? LIT : d.right ? PAY : SKIP;
        // Very near dots go soft, as they would through a lens.
        const strength = near > 2.2 ? 2 : near > 1.6 ? 1 : 0;
        const key = (colour * 256 + Math.max(2, Math.min(Math.round(r * 4), 255))) * 3 + strength; // width in half pixels
        let path = strokes.get(key);
        if (!path) strokes.set(key, (path = new Path2D()));
        path.moveTo(px, py);
        path.lineTo(x + 0.01, y);
      }
      points.length = k || points.length;
      // In key order the few come last, on top of everyone.
      for (const [key, path] of [...strokes].sort((a, b) => a[0] - b[0])) {
        const wide = Math.floor(key / 3);
        ctx.strokeStyle = COLOURS[wide >> 8];
        ctx.lineWidth = (wide & 255) / 2;
        ctx.globalAlpha = STRENGTH[key % 3] * clamp((t - BURST) / 0.1);
        ctx.stroke(path);
      }

      // The first creator, before the crowd
      const alone = birth * (1 - clamp((t - BURST) / 0.22));
      if (alone > 0) {
        ctx.globalAlpha = 1;
        ctx.fillStyle = COLOURS[HOT];
        ctx.beginPath();
        ctx.arc(cx, cy, 13 * alone, 0, 7);
        ctx.fill();
      }

      ctx.font = `560 ${Math.max(19, Math.min(w * 0.019, 27))}px "Anek Latin Variable", "Segoe UI", sans-serif`;
      captions.forEach((c, i) => {
        const show = out((t - SORTED + 0.15 - i * 0.14) / 0.5) * clamp(1 - gone * 7);
        ctx.globalAlpha = show;
        ctx.fillStyle = i ? "#ffffff" : "#8fb9b6";
        ctx.textAlign = c.align;
        ctx.fillText(c.text, c.x, c.y + (1 - show) * 10);
      });
      ctx.globalAlpha = 1;

      if (!taken) {
        handoff.points = points;
        handoff.size = size;
        handoff.at = now;
        handoff.lift = -1;
      }
    };
    handoff.taken = false;
    // The words are drawn in our typeface, so give it a moment to arrive.
    let live = true;
    void Promise.race([document.fonts.load('720 100px "Anek Latin Variable"', "LeftRight"), new Promise((r) => setTimeout(r, 500))]).finally(() => {
      if (!live) return;
      scene = compose(el.clientWidth, el.clientHeight);
      last = performance.now();
      frame = requestAnimationFrame(draw);
    });
    return () => {
      live = false;
      cancelAnimationFrame(frame);
      removeEventListener("pointermove", move);
    };
  }, []);

  return (
    <div className="opening" data-leaving={leaving} onClick={leaving ? undefined : onLeave}>
      <canvas ref={canvas} role="img" aria-label="LeftRight: who to skip, who to pay" />
      <button className="quiet">Skip</button>
    </div>
  );
}
