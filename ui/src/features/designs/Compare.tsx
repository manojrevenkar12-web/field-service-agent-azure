import { motion } from "framer-motion";
import { useState } from "react";
import { Section } from "../../components/States";
import { eur, num, pct } from "../../lib/format";
import type { Snapshot, Summary } from "../../lib/types";
import styles from "./Compare.module.css";

type Metric = { key: string; label: string; value: (s: Summary) => number; show: (v: number) => string; better: "higher" | "lower" };

const METRICS: Metric[] = [
  { key: "ftf", label: "First-time fix", value: (s) => s.first_time_fix, show: pct, better: "higher" },
  { key: "down", label: "Machine down", value: (s) => s.downtime_h, show: (v) => `${Math.round(v)} h`, better: "lower" },
  { key: "parts", label: "Wrong parts shipped", value: (s) => s.wrong_parts, show: num, better: "lower" },
  { key: "safety", label: "Safety steps missing", value: (s) => s.safety_missing, show: num, better: "lower" },
  { key: "cost", label: "Engineer cost", value: (s) => s.engineer_eur, show: (v) => eur(v), better: "lower" },
];

const ROWS = [
  { key: "status_quo", name: "Engineer diagnoses on site", color: "var(--status-quo)" },
  { key: "rag_chatbot", name: "Chat assistant over the manuals", color: "var(--chatbot)" },
  { key: "agent", name: "This agent", color: "var(--agent)" },
] as const;

export function Compare({ data }: { data: Snapshot }) {
  const [m, setM] = useState<Metric>(METRICS[0]!);
  const values = ROWS.map((r) => m.value(data.designs[r.key]));
  const max = Math.max(...values, 1e-9);
  const ci = data.paired_vs_agent.status_quo;
  return (
    <Section
      id="compare"
      title="The same cases, handled three ways"
      lede={`${data.designs.agent.cases} cases, each handled by every design with the same luck on site. Pick what to compare.`}
    >
      <div className={styles.tabs} role="tablist" aria-label="Measure">
        {METRICS.map((x) => (
          <button key={x.key} role="tab" type="button" aria-selected={x.key === m.key} className={styles.tab} onClick={() => setM(x)}>
            {x.label}
          </button>
        ))}
      </div>
      <div className={styles.bars} role="tabpanel" aria-label={m.label}>
        {ROWS.map((r, i) => (
          <div key={r.key} className={styles.row}>
            <span className={styles.name}>{r.name}</span>
            <div className={styles.track} title={`${r.name}: ${m.show(values[i]!)}`}>
              <motion.span
                className={styles.bar}
                style={{ background: r.color }}
                initial={false}
                animate={{ width: `${(values[i]! / max) * 100}%` }}
                transition={{ duration: 0.28, ease: [0.4, 0, 0.2, 1] }}
              />
            </div>
            <span className={styles.value}>{m.show(values[i]!)}</span>
          </div>
        ))}
      </div>
      <p className={styles.note}>
        {m.better === "higher" ? "Longer is better." : "Shorter is better."} Against the engineer diagnosing on site, the agent fixes{" "}
        {Math.round(ci.first_time_fix[0] * 100)} to {Math.round(ci.first_time_fix[1] * 100)} more cases in a hundred on the first visit and
        cuts {Math.round(-ci.downtime_h[1])} to {Math.round(-ci.downtime_h[0])} hours of downtime per case (95% intervals, paired on the same
        cases). Model calls cost {eur(data.designs.agent.model_eur, 3)} per case.
      </p>
    </Section>
  );
}
