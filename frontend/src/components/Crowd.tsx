import { useEffect, useRef } from "react";
import { calm } from "../hooks/useTween";

interface Props {
  total: number;
  /** Creators still in play once the guardrails have run. */
  eligible?: number;
  chosen?: number;
}

/** One dot per real creator in the pool. Counts are real; which dot is whom is not. */
export function Crowd(props: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const latest = useRef(props);
  latest.current = props;
  const { total } = props;

  useEffect(() => {
    const el = canvas.current!;
    const ctx = el.getContext("2d")!;
    // A fixed shuffle: ranks decide who stays, so the chosen are always among the eligible.
    const rank = Array.from({ length: total }, (_, i) => i);
    let seed = 7;
    for (let i = total - 1; i > 0; i--) {
      seed = (seed * 16807) % 2147483647;
      const j = seed % (i + 1);
      [rank[i], rank[j]] = [rank[j], rank[i]];
    }
    const size = new Float32Array(total);
    let frame = 0;
    const draw = (now: number) => {
      const { eligible, chosen } = latest.current;
      const w = el.clientWidth;
      const h = el.clientHeight;
      const dpr = Math.min(devicePixelRatio, 2);
      if (el.width !== Math.round(w * dpr)) {
        el.width = Math.round(w * dpr);
        el.height = Math.round(h * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      const step = Math.sqrt((w * h) / total) * 0.97;
      const cols = Math.max(1, Math.floor(w / step));
      const base = step * 0.3;
      const ease = calm() ? 1 : 0.14;
      for (let i = 0; i < total; i++) {
        const out = eligible !== undefined && rank[i] >= eligible;
        const picked = chosen !== undefined && rank[i] < chosen;
        const breathe = calm() || out ? 1 : 1 + 0.12 * Math.sin(now / 380 + i * 0.7);
        const goal = base * (picked ? 1.75 : out ? 0.28 : chosen !== undefined ? 0.7 : 1) * breathe;
        size[i] += (goal - size[i]) * ease;
        ctx.fillStyle = picked ? "#ff6b4a" : out ? "rgb(143 240 210 / .3)" : "#8ff0d2";
        ctx.beginPath();
        ctx.arc((i % cols) * step + step / 2, Math.floor(i / cols) * step + step / 2, size[i], 0, 7);
        ctx.fill();
      }
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [total]);

  return <canvas ref={canvas} className="crowd" aria-hidden="true" />;
}
