import { X } from "lucide-react";
import { useEffect, useRef } from "react";
import type { Patch, Problem } from "../lib/api";
import { rupees } from "../lib/format";

export function Trouble({ p, retry, onClose }: { p: Problem; retry?: (patch: Patch) => void; onClose?: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => box.current?.focus(), [p]);
  const options = retry ? (p.recovery_patches ?? []) : [];
  return (
    <div className="trouble" role="alert" tabIndex={-1} ref={box}>
      <p>{p.detail}</p>
      {onClose && (
        <button className="x" aria-label="Dismiss" onClick={onClose}>
          <X size={18} aria-hidden="true" />
        </button>
      )}
      {options.length > 0 && (
        <>
          <p className="muted">Each of these has been checked and would work:</p>
          <div className="picks">
            {options.map((o) => (
              <button key={o.label} onClick={() => retry!(o.patch)}>
                {o.label.replace("creator(s)", "creators").replace(/₹([\d,]+)/, (_, n) => rupees(+n.replaceAll(",", "")))}
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
