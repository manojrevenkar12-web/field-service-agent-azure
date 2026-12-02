export type DesignKey =
  | "status_quo"
  | "rag_chatbot"
  | "agent"
  | "no_log_analysis"
  | "no_photo"
  | "no_revision_check"
  | "no_safety_rules"
  | "no_expert_handoff"
  | "plain_vector_search";

export interface Summary {
  cases: number;
  first_time_fix: number;
  right_fault: number;
  right_part: number;
  wrong_parts: number;
  safety_missing: number;
  uncertified: number;
  visits: number;
  downtime_h: number;
  downtime_eur: number;
  engineer_eur: number;
  expert_minutes: number;
  model_eur: number;
  latency_p95_s: number;
}

export interface TraceStep {
  tool: string;
  [k: string]: unknown;
}

export interface Example {
  case: { id: string; ticket: string; codes: string[]; revision: string };
  trace: TraceStep[];
  work_order: { fault: string; part: string; safety: string[] };
  truth: { fault: string; part: string };
}

export interface Route {
  requests: number;
  failed: number;
  failed_share: number;
  within_slo_share: number;
  p50_ms: number;
  p95_ms: number;
  outage_failed: number;
  outage_p95_ms: number | null;
  eur_month: number;
  eur_per_1k_requests: number;
  peak_rpm: number;
}

export interface Snapshot {
  seeds: number[];
  config_hash: string;
  designs: Record<DesignKey, Summary>;
  paired_vs_agent: Record<string, { first_time_fix: [number, number]; downtime_h: [number, number] }>;
  agent_misses: Record<string, number>;
  retrieval: { search: string; query: string; cause_recall: number; right_part: number | null }[];
  by_lang: Record<string, Summary>;
  example: Example | null;
  passages: number;
  gateway: Record<string, Route>;
  outage_day: { minute_step: number; rpm: number[]; capacity_rpm: Record<string, number>; outage_from_min: number; outage_to_min: number };
  assumptions: { downtime_eur_hour: number; min_confidence: number };
}
