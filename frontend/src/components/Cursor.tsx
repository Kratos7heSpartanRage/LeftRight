import { useEffect, useRef } from "react";

const TYPING = "textarea, input:not([type=range]):not([type=checkbox])";

/**
 * The pointer: an arrow that is always exactly where the mouse is, and a ring that follows and
 * changes shape to say what can be done here. Touch screens, reduced motion and text boxes keep
 * the system's own pointer.
 */
export function Cursor() {
  const arrow = useRef<HTMLDivElement>(null);
  const ring = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const ok = matchMedia("(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)");
    const root = document.documentElement;
    const at = { x: 0, y: 0, rx: 0, ry: 0 };
    let shown = false;
    let frame = 0;
    let last = 0;
    let held: Element | null = null; // What was pressed keeps its shape, even when dragged off it.

    const read = (el: Element | null): string => {
      if (!el) return "plain";
      if (el.matches(TYPING)) return "text";
      // The map says what is under the pointer through its own cursor style.
      if (el instanceof HTMLCanvasElement) {
        const c = el.style.cursor;
        return c === "ew-resize" ? "ew" : c === "ns-resize" ? "ns" : c === "grab" || c === "grabbing" ? c : "plain";
      }
      if (el.matches("input[type=range], .curve-grab")) return "ew";
      const control = el.closest("button, a, label, input");
      return control && !(control as HTMLButtonElement).disabled ? "link" : "plain";
    };
    const paint = (now: number) => {
      const dt = Math.min((now - last) / 1000, 0.05);
      last = now;
      const next = read(held?.isConnected ? held : document.elementFromPoint(at.x, at.y));
      // On a slider the ring stands in for the arrow, so it must not trail behind the mouse.
      const pull = next === "ew" || next === "ns" ? 1 : 1 - Math.exp(-Math.max(dt, 0.001) * 20);
      at.rx += (at.x - at.rx) * pull;
      at.ry += (at.y - at.ry) * pull;
      ring.current!.style.translate = `${at.rx}px ${at.ry}px`;
      if (ring.current!.dataset.on !== next) ring.current!.dataset.on = arrow.current!.dataset.on = next;
      // Keeps running while shown: the page can change under a pointer that isn't moving.
      frame = shown ? requestAnimationFrame(paint) : 0;
    };
    const show = (on: boolean) => {
      if (on === shown) return;
      shown = on;
      root.toggleAttribute("data-pointer", on);
      if (on) {
        [at.rx, at.ry, last] = [at.x, at.y, performance.now()];
        if (!frame) frame = requestAnimationFrame(paint);
      }
    };
    const move = (e: PointerEvent) => {
      if (e.pointerType !== "mouse" || !ok.matches) return show(false);
      at.x = e.clientX;
      at.y = e.clientY;
      arrow.current!.style.translate = `${at.x}px ${at.y}px`;
      show(true);
    };
    const down = (e: PointerEvent) => {
      held = e.target as Element;
      ring.current!.toggleAttribute("data-down", true);
    };
    const up = () => {
      held = null;
      ring.current!.removeAttribute("data-down");
    };
    const away = () => show(false);

    addEventListener("pointermove", move, { passive: true });
    addEventListener("pointerdown", down);
    addEventListener("pointerup", up);
    addEventListener("pointercancel", up);
    root.addEventListener("mouseleave", away);
    addEventListener("blur", away);
    return () => {
      show(false);
      cancelAnimationFrame(frame);
      removeEventListener("pointermove", move);
      removeEventListener("pointerdown", down);
      removeEventListener("pointerup", up);
      removeEventListener("pointercancel", up);
      root.removeEventListener("mouseleave", away);
      removeEventListener("blur", away);
    };
  }, []);

  return (
    <div className="cursor" aria-hidden="true">
      <div ref={ring} className="cursor-ring">
        <i />
      </div>
      <div ref={arrow} className="cursor-arrow">
        <svg width="26" height="28" viewBox="0 0 26 28">
          <path d="M3 2.5L22 12.2L13.4 14.6L9.2 23.2Z" fill="#ff6b4a" stroke="#fff" strokeWidth="2.4" strokeLinejoin="round" />
        </svg>
      </div>
    </div>
  );
}
