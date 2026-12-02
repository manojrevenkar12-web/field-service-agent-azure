import { ErrorState, Skeleton } from "./components/States";
import { Ablations } from "./features/ablations/Ablations";
import { Capacity } from "./features/capacity/Capacity";
import { Compare } from "./features/designs/Compare";
import { Misses } from "./features/misses/Misses";
import { WorkOrderHero } from "./features/workorder/WorkOrderHero";
import { useSnapshot } from "./lib/useSnapshot";
import styles from "./App.module.css";

export function App() {
  const load = useSnapshot();
  return (
    <main className={styles.page}>
      {load.state === "loading" ? (
        <>
          <Skeleton lines={2} />
          <Skeleton tall />
          <Skeleton lines={4} />
        </>
      ) : load.state === "error" ? (
        <ErrorState message={load.message} onRetry={load.retry} />
      ) : (
        <>
          <WorkOrderHero
            example={load.data.example}
            agent={load.data.designs.agent}
            statusQuo={load.data.designs.status_quo}
            cases={load.data.designs.agent.cases}
          />
          <Compare data={load.data} />
          <Ablations data={load.data} />
          <Misses data={load.data} />
          <Capacity data={load.data} />
          <footer className={styles.footer}>
            Held-out seeds {load.data.seeds.join(", ")}, run once, config {load.data.config_hash}. The machines, tickets, logs, photos,
            manuals and on-site outcomes are simulated so every design can be scored against a known truth; downtime is valued at an
            assumed €{load.data.assumptions.downtime_eur_hour} an hour.
          </footer>
        </>
      )}
    </main>
  );
}
