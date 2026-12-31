const RUPEE = ["11111", "00010", "11111", "00010", "11100", "01000", "00100", "00010"];

/** The product in one mark: a ₹ made of creators, with the one worth paying picked out. */
export function Logo() {
  return (
    <span className="logo">
      <svg viewBox="0 0 25 40" aria-hidden="true">
        {RUPEE.flatMap((row, y) =>
          [...row].map((on, x) =>
            on === "1" ? (
              <circle
                key={`${x}-${y}`}
                cx={x * 5 + 2.5}
                cy={y * 5 + 2.5}
                r="2.2"
                fill={y === RUPEE.length - 1 ? "#ff6b4a" : "#8ff0d2"}
                style={{ "--d": x + y } as React.CSSProperties}
              />
            ) : null,
          ),
        )}
      </svg>
      Spend It Right
    </span>
  );
}
