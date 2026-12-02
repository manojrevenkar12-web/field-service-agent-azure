import { Section } from "../../components/States";
import { pct } from "../../lib/format";
import type { DesignKey, Snapshot } from "../../lib/types";
import styles from "./Ablations.module.css";

const ROWS: { key: DesignKey; name: string; moved: (d: Snapshot["designs"]) => string }[] = [
  { key: "no_revision_check", name: "Without the hardware-revision check", moved: (d) => `${d.no_revision_check.wrong_parts} wrong parts instead of ${d.agent.wrong_parts}` },
  { key: "no_safety_rules", name: "Safety steps from generated text", moved: (d) => `${d.no_safety_rules.safety_missing} work orders missing a safety step, ${d.no_safety_rules.uncertified} uncertified engineers sent` },
  { key: "no_expert_handoff", name: "Never asks an expert", moved: (d) => `${d.no_expert_handoff.wrong_parts} wrong parts instead of ${d.agent.wrong_parts}` },
  { key: "plain_vector_search", name: "Plain vector search, no filters", moved: (d) => `${d.plain_vector_search.expert_minutes.toFixed(1)} expert minutes per case instead of ${d.agent.expert_minutes.toFixed(1)}` },
  { key: "no_photo", name: "Without the technician photo", moved: (d) => `${d.no_photo.expert_minutes.toFixed(1)} expert minutes per case` },
  { key: "no_log_analysis", name: "Without reading the sensor log", moved: (d) => `${d.no_log_analysis.expert_minutes.toFixed(1)} expert minutes per case` },
];

export function Ablations({ data }: { data: Snapshot }) {
  const d = data.designs;
  const base = d.agent.first_time_fix;
  const worst = Math.max(...ROWS.map((r) => base - d[r.key].first_time_fix), 0.01);
  return (
    <Section id="ablations" title="What each part of the agent is worth" lede="The agent again, each time without one part. The bar is the drop in first-time fix.">
      <table className={styles.table}>
        <thead>
          <tr>
            <th scope="col">Agent without</th>
            <th scope="col">First-time fix</th>
            <th scope="col" className={styles.barHead}>
              Drop
            </th>
            <th scope="col">What else moved</th>
          </tr>
        </thead>
        <tbody>
          {ROWS.map((r) => {
            const drop = base - d[r.key].first_time_fix;
            return (
              <tr key={r.key}>
                <th scope="row">{r.name}</th>
                <td>{pct(d[r.key].first_time_fix)}</td>
                <td className={styles.barCell}>
                  <span className={styles.bar} style={{ width: `${(Math.max(drop, 0) / worst) * 100}%` }} />
                  <span className={styles.drop}>{drop > 0.005 ? `−${Math.round(drop * 100)} pts` : "about the same"}</span>
                </td>
                <td className={styles.moved}>{r.moved(d)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className={styles.note}>
        The sensor log and the photo add little on top of each other in this fleet: the error codes and the other evidence already
        separate most causes, and the expert catches the rest at a cost in expert time.
      </p>
    </Section>
  );
}
