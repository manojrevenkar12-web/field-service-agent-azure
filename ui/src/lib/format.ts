export const pct = (x: number) => `${Math.round(x * 100)}%`;
export const eur = (x: number, digits = 0) =>
  `€${x.toLocaleString("en-GB", { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;
export const num = (x: number) => Math.round(x).toLocaleString("en-GB");

/** Snake-case names from the engine, the way a service engineer would say them. */
export const words = (s: string) => s.replace(/_/g, " ");

const SAFETY: Record<string, string> = {
  loto: "Lock out, tag out",
  hot_surface: "Hot surface: cool below 40 °C",
  high_voltage: "Electricians only",
  refrigerant_cert: "F-gas certificate",
};
export const safety = (s: string) => SAFETY[s] ?? words(s);

export function duration(ms: number | null): string {
  if (ms === null) return "–";
  if (ms < 60_000) return `${(ms / 1000).toFixed(1)} s`;
  return `${Math.round(ms / 60_000)} min`;
}
