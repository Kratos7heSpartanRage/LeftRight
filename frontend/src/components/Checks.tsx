const CHECKS: [string, string, React.ReactNode][] = [
  [
    "How many views will a post really get?",
    "A forecast from that creator's own past posts, always shown as a range.",
    <>
      <path d="M10 92C50 92 62 22 100 22S150 92 210 92Z" fill="var(--mint)" />
      <path d="M100 14V92" stroke="var(--deep)" strokeWidth="4" strokeLinecap="round" />
      <path d="M10 104H210" stroke="var(--deep)" strokeWidth="4" strokeLinecap="round" />
    </>,
  ],
  [
    "Is interest in the topic growing?",
    "Recent public interest in each topic, projected over the weeks you'll be live.",
    <>
      <path d="M130 58L210 14V74L130 62Z" fill="var(--mint)" />
      <path d="M10 92L40 80L66 88L98 62L130 60" fill="none" stroke="var(--deep)" strokeWidth="5" strokeLinejoin="round" strokeLinecap="round" />
      <path d="M130 60L210 42" stroke="var(--deep)" strokeWidth="5" strokeDasharray="2 11" strokeLinecap="round" />
    </>,
  ],
  [
    "Does the account look right for you?",
    "How close their videos are to your product, and whether engagement looks unusual.",
    <>
      {[[30, 72], [52, 48], [70, 80], [88, 56], [108, 74], [126, 50], [58, 98], [96, 98], [134, 88]].map(([x, y]) => (
        <circle key={x} cx={x} cy={y} r="9" fill="var(--deep)" />
      ))}
      <circle cx="192" cy="24" r="9" fill="var(--hot)" />
      <circle cx="192" cy="24" r="18" fill="none" stroke="var(--hot)" strokeWidth="3" />
    </>,
  ],
  [
    "What does the next rupee buy?",
    "A second post adds less than the first. Every combination competes for your budget.",
    <>
      {[92, 68, 46, 28, 16].map((h, i) => (
        <rect key={h} x={10 + i * 41} y={108 - h} width="34" height={h} rx="6" fill={i < 3 ? "var(--deep)" : "#a5d9cd"} />
      ))}
      <path d="M134 6V108" stroke="var(--hot)" strokeWidth="4" strokeDasharray="2 9" strokeLinecap="round" />
    </>,
  ],
];

/** The four things worked out for every creator, each with its own small picture. */
export function Checks() {
  return (
    <section className="band checks">
      <h2>Follower counts can't answer these. We ask them about every creator.</h2>
      <ul>
        {CHECKS.map(([title, text, art]) => (
          <li key={title}>
            <svg viewBox="0 0 220 112" aria-hidden="true">
              {art}
            </svg>
            <h3>{title}</h3>
            <p>{text}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
