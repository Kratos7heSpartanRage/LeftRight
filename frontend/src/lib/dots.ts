/** Where every dot was last drawn, in page-independent viewport pixels, so the next screen can pick them up.
 * From the opening scene: `lift` is when they set off (-1: not yet), starting gently at their
 * `size`, and `taken` says the next screen has them. */
export const handoff: { at: number; points: [number, number][]; lift?: number; size?: number; taken?: boolean } = { at: 0, points: [] };

/** A fixed shuffle: the same creators-to-dots order on every visit. */
export function shuffled(n: number): number[] {
  const out = Array.from({ length: n }, (_, i) => i);
  let seed = 7;
  for (let i = n - 1; i > 0; i--) {
    seed = (seed * 16807) % 2147483647;
    const j = seed % (i + 1);
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

/** Match the canvas's pixels to its size on screen and return a context in CSS pixels. */
export function fit(el: HTMLCanvasElement): [CanvasRenderingContext2D, number, number] {
  const ctx = el.getContext("2d")!;
  const [w, h] = [el.clientWidth, el.clientHeight];
  const dpr = Math.min(devicePixelRatio, 2);
  if (el.width !== Math.round(w * dpr) || el.height !== Math.round(h * dpr)) {
    el.width = Math.round(w * dpr);
    el.height = Math.round(h * dpr);
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  return [ctx, w, h];
}
