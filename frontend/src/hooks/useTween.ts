import { useEffect, useRef, useState } from "react";

export const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Ease a number towards its target so figures roll instead of jumping. */
export function useTween(target: number, ms = 600): number {
  const [value, setValue] = useState(target);
  const current = useRef(target);
  useEffect(() => {
    const from = current.current;
    if (from === target) return;
    const duration = calm() ? 0 : ms;
    const start = performance.now();
    let frame = requestAnimationFrame(function step(now) {
      const t = duration ? Math.min((now - start) / duration, 1) : 1;
      current.current = t === 1 ? target : from + (target - from) * (1 - (1 - t) ** 4);
      setValue(current.current);
      if (t < 1) frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [target, ms]);
  return value;
}
