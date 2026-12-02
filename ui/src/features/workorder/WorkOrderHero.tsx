import { motion } from "framer-motion";
import { pct, safety, words } from "../../lib/format";
import type { Example, Summary, TraceStep } from "../../lib/types";
import styles from "./WorkOrderHero.module.css";

const LANG: Record<string, string> = { en: "English", nl: "Dutch", de: "German" };
const STEP: Record<string, string> = {
  extract_symptom: "Read the ticket",
  parse_log: "Read the sensor log",
  read_photo: "Read the photo",
  search_manuals: "Search the manuals",
  diagnose: "Weigh the evidence",
  expert_handoff: "Ask an expert",
  lookup_part: "Find the part",
  safety_plan: "Take the safety steps",
  create_work_order: "Open the work order",
};

function stepResult(t: TraceStep): string {
  switch (t.tool) {
    case "extract_symptom":
      return `${LANG[String(t.lang)] ?? "ticket"}: ${words(String(t.out))}`;
    case "parse_log":
      return t.out === null ? "no log: machine not connected" : words(String(t.out));
    case "read_photo":
      return Array.isArray(t.out) ? (t.out.length ? t.out.map((x) => words(String(x))).join(", ") : "nothing visible") : "no photo";
    case "search_manuals":
      return `${(t.candidates as string[]).length} possible causes for the code`;
    case "diagnose":
      return `${words(String(t.fault))}, ${pct(Number(t.confidence))} sure`;
    case "lookup_part":
      return `${t.part} for revision ${t.revision}`;
    case "safety_plan":
      return (t.steps as string[]).map(safety).join("; ");
    default:
      return "done";
  }
}

const list = { hidden: {}, shown: { transition: { staggerChildren: 0.05, delayChildren: 0.1 } } };
const item = { hidden: { opacity: 0, x: -8 }, shown: { opacity: 1, x: 0, transition: { duration: 0.18, ease: [0.2, 0, 0, 1] } } };

export function WorkOrderHero({ example, agent, statusQuo, cases }: { example: Example | null; agent: Summary; statusQuo: Summary; cases: number }) {
  return (
    <header className={styles.hero}>
      <h1>Diagnosed before anyone drives out</h1>
      <p className={styles.lede}>
        Across {cases} held-out service cases, the agent got {pct(agent.first_time_fix)} fixed on the first visit. When the engineer works out
        the cause on site and orders the part from there, it is {pct(statusQuo.first_time_fix)}. Machines stood still {Math.round(agent.downtime_h)} hours
        instead of {Math.round(statusQuo.downtime_h)}.
      </p>
      {example ? (
        <div className={styles.flow}>
          <article className={styles.ticket} aria-label="Incoming ticket">
            <h3>Ticket {example.case.id}</h3>
            <blockquote>{example.case.ticket}</blockquote>
            <p className={styles.meta}>Error {example.case.codes.join(", ")}. Hardware revision {example.case.revision} on record.</p>
          </article>
          <motion.ol className={styles.steps} variants={list} initial="hidden" animate="shown" aria-label="What the agent did">
            {example.trace.map((t, i) => (
              <motion.li key={`${t.tool}-${i}`} variants={item}>
                <span className={styles.stepName}>{STEP[t.tool] ?? words(t.tool)}</span>
                <span className={styles.stepOut}>{stepResult(t)}</span>
              </motion.li>
            ))}
          </motion.ol>
          <motion.article
            className={styles.order}
            aria-label="Work order"
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.55, duration: 0.28, ease: [0.2, 0, 0, 1] }}
          >
            <h3>Work order</h3>
            <dl>
              <div>
                <dt>Cause</dt>
                <dd>{words(example.work_order.fault)}</dd>
              </div>
              <div>
                <dt>Part on the van</dt>
                <dd className={styles.part}>{example.work_order.part}</dd>
              </div>
              <div>
                <dt>Before opening the machine</dt>
                <dd>
                  <ul className={styles.tags}>
                    {example.work_order.safety.map((s) => (
                      <li key={s}>
                        <span aria-hidden="true">⚠</span> {safety(s)}
                      </li>
                    ))}
                  </ul>
                </dd>
              </div>
            </dl>
            <p className={styles.check}>
              {example.truth.fault === example.work_order.fault && example.truth.part === example.work_order.part
                ? "Checked against the simulated truth: right cause, right part."
                : `Checked against the simulated truth: it was ${words(example.truth.fault)}, part ${example.truth.part}.`}
            </p>
          </motion.article>
        </div>
      ) : (
        <p className={styles.meta}>No example case in this run.</p>
      )}
    </header>
  );
}
