import { useEffect, useState } from "react";
import { plural, rupees } from "../lib/format";

/** Brightest for the biggest share, deepening as shares get smaller. */
const RAMP = ["#8ff0d2", "#6fe0c4", "#53cfb6", "#3dbda9", "#31aa9d", "#2a978f", "#248582", "#207575", "#1d6768", "#1a5a5d"];
export const shade = (i: number) => RAMP[Math.min(i, RAMP.length - 1)];

export interface Block {
  id: string;
  name: string;
  spend: number;
  posts: number;
}

interface Props {
  items: Block[];
  unspent: number;
  vertical?: boolean;
  active: string | null;
  onHover: (id: string | null) => void;
  onPick?: (id: string) => void;
}

/** A budget drawn to scale: every block is one creator's share of the money. */
export function Blocks({ items, unspent, vertical = false, active, onHover, onPick }: Props) {
  // Creators that just left shrink to nothing before they are removed.
  const [shown, setShown] = useState<(Block & { gone?: boolean })[]>(items);
  useEffect(() => {
    const ids = new Set(items.map((b) => b.id));
    setShown((old) => [...items, ...old.filter((b) => !b.gone && !ids.has(b.id)).map((b) => ({ ...b, gone: true }))]);
    const timer = setTimeout(() => setShown(items), 650);
    return () => clearTimeout(timer);
  }, [items]);

  return (
    <div className="blocks" data-vertical={vertical} role="group" aria-label="How the budget is split">
      {shown.map((b, i) => (
        <button
          key={b.id}
          type="button"
          data-active={active === b.id}
          data-gone={b.gone}
          disabled={b.gone}
          style={
            {
              flexGrow: b.gone ? 0 : b.spend,
              backgroundColor: active === b.id ? undefined : shade(i),
              color: i < 6 || active === b.id ? "#04282c" : "#fff",
              "--i": i,
            } as React.CSSProperties
          }
          onMouseEnter={() => onHover(b.id)}
          onMouseLeave={() => onHover(null)}
          onFocus={() => onHover(b.id)}
          onBlur={() => onHover(null)}
          onClick={() => (onPick ?? onHover)(b.id)}
          aria-label={`${b.name}, ${rupees(b.spend)} for ${plural(b.posts, "post")}`}
        >
          <span>
            <b>{rupees(b.spend)}</b>
            <small>{b.name}</small>
          </span>
        </button>
      ))}
      {unspent > 0 && <i className="unspent" style={{ flexGrow: unspent }} title={`${rupees(unspent)} not spent`} />}
    </div>
  );
}
