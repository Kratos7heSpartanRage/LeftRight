import { ArrowUp, Undo2, X } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";

interface Props {
  busy: boolean;
  /** What the last change did, in words. */
  said: string;
  trouble: ReactNode;
  ideas: string[];
  onSay: (text: string, done: () => void) => void;
  onUndo?: () => void;
  onDismiss: () => void;
}

/** Always within reach: say what to change, and hear what it did, wherever you are on the page. */
export function Dock({ busy, said, trouble, ideas, onSay, onUndo, onDismiss }: Props) {
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape" && box.current!.contains(document.activeElement)) input.current!.blur();
      if (e.key !== "/" || (e.target as HTMLElement).matches?.("input, textarea") || document.querySelector("dialog[open]")) return;
      e.preventDefault();
      input.current!.focus();
    };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, []);

  const send = (t: string) => {
    if (!t.trim() || busy) return;
    input.current!.blur();
    setOpen(false);
    onSay(t.trim(), () => setText(""));
  };

  return (
    <div
      className="dock"
      ref={box}
      onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setOpen(false)}
    >
      {trouble}
      <div aria-live="polite">
        {!trouble && (busy || said) && (
          <div className="reply" data-busy={busy}>
            <p>{busy ? "Re-solving your plan…" : said}</p>
            {!busy && onUndo && (
              <button onClick={onUndo}>
                <Undo2 size={17} aria-hidden="true" /> Undo
              </button>
            )}
            {!busy && (
              <button aria-label="Dismiss" onClick={onDismiss}>
                <X size={18} aria-hidden="true" />
              </button>
            )}
          </div>
        )}
      </div>
      {open && !text && (
        <div className="ideas">
          {ideas.map((i) => (
            // Keep focus in the box so the list doesn't close before the click lands.
            <button key={i} onMouseDown={(e) => e.preventDefault()} onClick={() => send(i)}>
              {i}
            </button>
          ))}
        </div>
      )}
      <form
        className="say"
        onSubmit={(e) => {
          e.preventDefault();
          send(text);
        }}
      >
        <label htmlFor="say" className="sr">
          Tell the planner what to change
        </label>
        <input
          id="say"
          ref={input}
          value={text}
          maxLength={1000}
          autoComplete="off"
          placeholder="Tell me what to change"
          onFocus={() => setOpen(true)}
          onClick={() => setOpen(true)}
          onChange={(e) => setText(e.target.value)}
        />
        <kbd aria-hidden="true">/</kbd>
        <button aria-label="Change the plan" disabled={!text.trim() || busy}>
          <ArrowUp size={21} aria-hidden="true" />
        </button>
      </form>
    </div>
  );
}
