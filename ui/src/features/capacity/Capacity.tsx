import { useState } from "react";
import { EmptyState, Section } from "../../components/States";
import { duration, eur, num } from "../../lib/format";
import type { Snapshot } from "../../lib/types";
import styles from "./Capacity.module.css";

const W = 900;
const H = 300;
const PAD = { l: 48, r: 16, t: 16, b: 32 };
const ROUTES: [string, string][] = [
  ["payg_single", "One pay-as-you-go deployment"],
  ["ptu_only", "One PTU deployment"],
  ["ptu_payg_one_region", "PTU + pay-as-you-go, one region"],
  ["gateway_no_breaker", "Gateway, no circuit breaker"],
  ["gateway", "Gateway with circuit breaker"],
];

const clock = (min: number) => `${String(Math.floor(min / 60) % 24).padStart(2, "0")}:${String(Math.round(min % 60)).padStart(2, "0")}`;

export function Capacity({ data }: { data: Snapshot }) {
  const day = data.outage_day;
  const [hover, setHover] = useState<number | null>(null);
  if (!day || day.rpm.length === 0) {
    return (
      <Section id="capacity" title="One Thursday on Azure OpenAI">
        <EmptyState title="No load data in this run">Run fsa snapshot to add the outage day.</EmptyState>
      </Section>
    );
  }
  const cap = day.capacity_rpm;
  const oneRegion = (cap.ptu ?? 0) + (cap.payg ?? 0);
  const gateway = oneRegion + (cap.second_region ?? 0);
  const down = (m: number) => m >= day.outage_from_min && m < day.outage_to_min;
  const yMax = Math.ceil(Math.max(gateway, ...day.rpm) / 100) * 100 + 50;
  const x = (min: number) => PAD.l + (min / 1440) * (W - PAD.l - PAD.r);
  const y = (v: number) => PAD.t + (1 - v / yMax) * (H - PAD.t - PAD.b);
  const minutes = day.rpm.map((_, i) => i * day.minute_step);
  const demand = day.rpm.map((v, i) => `${x(minutes[i]!)},${y(v)}`).join(" ");
  const step = (normal: number, outage: number) => {
    const a = day.outage_from_min;
    const b = day.outage_to_min;
    return `${x(0)},${y(normal)} ${x(a)},${y(normal)} ${x(a)},${y(outage)} ${x(b)},${y(outage)} ${x(b)},${y(normal)} ${x(1440)},${y(normal)}`;
  };
  const onMove = (e: React.MouseEvent<SVGRectElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const frac = (e.clientX - r.left) / r.width;
    const i = Math.min(day.rpm.length - 1, Math.max(0, Math.round((frac * 1440) / day.minute_step)));
    setHover(i);
  };
  const hm = hover === null ? 0 : minutes[hover]!;
  const g = data.gateway;
  return (
    <Section
      id="capacity"
      title="One Thursday on Azure OpenAI"
      lede={`Requests a minute from all service desks on the day the primary region stops answering, ${clock(day.outage_from_min)} to ${clock(day.outage_to_min)}, against the capacity each routing can reach. Prices and capacities are assumptions.`}
    >
      <ul className={styles.legend}>
        <li><span className={styles.swDemand} /> Requests a minute</li>
        <li><span className={styles.swOne} /> One region: PTU + pay-as-you-go</li>
        <li><span className={styles.swGw} /> Gateway: adds a second region</li>
      </ul>
      <div className={styles.chart}>
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Load and capacity over the outage day">
          <rect x={x(day.outage_from_min)} y={PAD.t} width={x(day.outage_to_min) - x(day.outage_from_min)} height={H - PAD.t - PAD.b} className={styles.outage} />
          <text x={x(day.outage_from_min) + 6} y={PAD.t + 14} className={styles.outageLabel}>Primary region down</text>
          {[0, 200, 400, 600].filter((v) => v < yMax).map((v) => (
            <g key={v}>
              <line x1={PAD.l} x2={W - PAD.r} y1={y(v)} y2={y(v)} className={styles.grid} />
              <text x={PAD.l - 8} y={y(v) + 4} textAnchor="end" className={styles.tick}>{v}</text>
            </g>
          ))}
          {[0, 6, 12, 18, 24].map((h) => (
            <text key={h} x={x(h * 60)} y={H - 10} textAnchor="middle" className={styles.tick}>{`${String(h).padStart(2, "0")}:00`}</text>
          ))}
          <polyline points={step(oneRegion, 0)} className={styles.one} />
          <polyline points={step(gateway, cap.second_region ?? 0)} className={styles.gw} />
          <polyline points={demand} className={styles.demand} />
          {hover !== null ? <line x1={x(hm)} x2={x(hm)} y1={PAD.t} y2={H - PAD.b} className={styles.cross} /> : null}
          <rect x={PAD.l} y={PAD.t} width={W - PAD.l - PAD.r} height={H - PAD.t - PAD.b} fill="transparent" onMouseMove={onMove} onMouseLeave={() => setHover(null)} />
        </svg>
        {hover !== null ? (
          <div className={styles.tip} style={{ left: `${(x(hm) / W) * 100}%` }} role="status">
            <strong>{clock(hm)}</strong>
            <span>{num(day.rpm[hover]!)} requests a minute</span>
            <span>One region can take {num(down(hm) ? 0 : oneRegion)}</span>
            <span>Gateway can take {num(down(hm) ? (cap.second_region ?? 0) : gateway)}</span>
          </div>
        ) : null}
      </div>
      <table className={styles.table}>
        <caption>The whole month, by routing</caption>
        <thead>
          <tr>
            <th scope="col">Routing</th>
            <th scope="col">Requests failed</th>
            <th scope="col">Within 6 s</th>
            <th scope="col">p95 in the outage</th>
            <th scope="col">Cost a month</th>
          </tr>
        </thead>
        <tbody>
          {ROUTES.filter(([k]) => g[k]).map(([k, name]) => {
            const r = g[k]!;
            return (
              <tr key={k} className={k === "gateway" ? styles.ours : undefined}>
                <th scope="row">{name}</th>
                <td>{r.failed > 0 ? `${num(r.failed)} (${(r.failed_share * 100).toFixed(1)}%)` : "none"}</td>
                <td>{(r.within_slo_share * 100).toFixed(2)}%</td>
                <td>{r.outage_failed > 0 ? "requests fail" : duration(r.outage_p95_ms)}</td>
                <td>{eur(r.eur_month)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </Section>
  );
}
