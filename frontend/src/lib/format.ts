const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

export const rupees = (n: number) => `₹${inr.format(Math.round(n))}`;

/** An estimate, rounded so it doesn't look more exact than it is. */
export function count(n: number): string {
  const abs = Math.abs(n);
  const trim = (x: number) => (x >= 100 ? x.toFixed(0) : x.toFixed(1).replace(/\.0$/, ""));
  const sign = n < 0 ? "−" : "";
  if (abs >= 1e7) return `${sign}${trim(abs / 1e7)} crore`;
  if (abs >= 1e5) return `${sign}${trim(abs / 1e5)} lakh`;
  return sign + inr.format(+abs.toPrecision(abs >= 1000 ? 2 : 3));
}

export function shortRupees(n: number): string {
  if (n >= 1e7) return `₹${+(n / 1e7).toFixed(1)}Cr`;
  if (n >= 1e5) return `₹${+(n / 1e5).toFixed(1)}L`;
  return `₹${+(n / 1e3).toFixed(0)}K`;
}

export const signed = (n: number, f: (n: number) => string) =>
  n >= 0 ? `+${f(n)}` : `−${f(-n)}`;

export const words = (slug: string) => slug.replaceAll("_", " ");

export const sentence = (slug: string) => {
  const w = words(slug);
  return w.charAt(0).toUpperCase() + w.slice(1);
};

export const plural = (n: number, one: string) => `${inr.format(n)} ${one}${n === 1 ? "" : "s"}`;

/** Aliases from the live corpus start with a country code that adds nothing on screen. */
export const alias = (name: string) => name.replace(/^IN /, "");

export const TIERS: Record<string, string> = {
  nano: "Under 10K followers",
  micro: "10K–1 lakh followers",
  mid_tier: "1–5 lakh followers",
  macro: "5–20 lakh followers",
  mega: "Over 20 lakh followers",
  unknown: "Followers not public",
};
