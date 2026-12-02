import { EmptyState, Section } from "../../components/States";
import { pct } from "../../lib/format";
import type { Snapshot } from "../../lib/types";
import styles from "./Misses.module.css";

const LANG: Record<string, string> = { en: "English", nl: "Dutch", de: "German" };

export function Misses({ data }: { data: Snapshot }) {
  const misses = Object.entries(data.agent_misses);
  const total = misses.reduce((a, [, v]) => a + v, 0);
  return (
    <Section id="misses" title="Where it still gets it wrong" lede="The agent's cases that needed a second visit, by reason, and how the manuals are searched.">
      <div className={styles.grid}>
        <div>
          <h3>Why a second visit was needed</h3>
          {misses.length === 0 ? (
            <EmptyState title="No misses in this run">Every case was fixed on the first visit.</EmptyState>
          ) : (
            <ul className={styles.list}>
              {misses.map(([k, v]) => (
                <li key={k}>
                  <span className={styles.label}>{k}</span>
                  <span className={styles.track}>
                    <span className={styles.bar} style={{ width: `${(v / Math.max(...misses.map(([, x]) => x))) * 100}%` }} />
                  </span>
                  <span className={styles.count}>{v}</span>
                </li>
              ))}
            </ul>
          )}
          <p className={styles.note}>
            {total} of {data.designs.agent.cases} cases. A field upgrade the installed-base record missed cannot be seen from the desk; a cause
            no manual lists goes to the expert, who sends someone to look.
          </p>
        </div>
        <div>
          <h3>Searching {data.passages} manual passages</h3>
          <table className={styles.table}>
            <thead>
              <tr>
                <th scope="col">Search</th>
                <th scope="col">Query</th>
                <th scope="col">Right cause in top 5</th>
              </tr>
            </thead>
            <tbody>
              {data.retrieval.map((r) => (
                <tr key={`${r.search}-${r.query}`}>
                  <th scope="row">{r.search}</th>
                  <td>{r.query}</td>
                  <td>{pct(r.cause_recall)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <h3 className={styles.sub}>By ticket language</h3>
          <table className={styles.table}>
            <tbody>
              {Object.entries(data.by_lang).map(([k, v]) => (
                <tr key={k}>
                  <th scope="row">{LANG[k] ?? k}</th>
                  <td>{v.cases} cases</td>
                  <td>{pct(v.first_time_fix)} first-time fix</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </Section>
  );
}
