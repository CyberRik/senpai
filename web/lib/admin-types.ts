export interface GraphNode {
  id: string;
  label: string;
  kind: string;
  outcome?: string;
  degree?: number;
  category?: string;
  industry?: string;
}

export interface GraphLink {
  source: string;
  target: string;
}

export interface ComparisonSide {
  label: string;
  latency_ms: number;
  chunks: number;
  context_tokens: number;
  note: string;
  sample: {
    customer?: string;
    deal?: string;
    score?: number;
    snippet?: string;
    label?: string;
    n_deals?: number;
    win_rate?: number;
  }[];
}

export type GraphRagEvent =
  | { type: "node_visited"; kind: string; label: string; n_deals?: number; win_rate?: number; won?: number; closed?: number }
  | { type: "edge_traversed"; source: string; target: string }
  | { type: "retrieved"; [key: string]: any }
  | { type: "comparison"; graph: ComparisonSide; traditional: ComparisonSide }
  | { type: "done" };

export interface Community {
  id: string;
  level: "category" | "leaf";
  category: string;
  industry: string;
  n_deals: number;
  n_won: number;
  n_lost: number;
  n_open: number;
  win_rate: number;
  top_failure_signals?: { signal: string; count: number }[];
  narrative_ja?: string;
  narrative_source?: string;
  recommended_principle_ids?: string[];
}

export interface UsageBucket {
  label?: string;
  model?: string;
  total_tokens: number;
  calls: number;
}

export interface AdminRep {
  employee_id: string;
  name: string;
  role: string;
  open_deals: number;
  reports_to: string;
  manager_name?: string;
  department?: string;
  division?: string;
  is_manager?: boolean;
  is_top_performer?: boolean;
  team_size?: number;
  has_account?: boolean;
}

export interface ManagerRef {
  employee_id: string;
  name: string;
  role?: string;
}

export interface AdminActivityEvent {
  type: "coaching" | "report";
  date: string;
  rep: string;
  manager?: string;
  deal?: string;
  text: string;
}

export interface AdminOverview {
  reps: number;
  managers: number;
  juniors: number;
  accounts: number;
  deals: number;
  open_deals: number;
  communities: number;
  knowledge_pending: number;
  tokens_total: number;
  llm_calls: number;
}

export interface AdminOrg {
  groups: { manager: ManagerRef; team: AdminRep[] }[];
  unassigned: AdminRep[];
  manager_pool: ManagerRef[];
}

export interface AdminAccount {
  [key: string]: any;
}

export interface AdminPipelineHealth {
  totals: {
    n_deals: number;
    n_won: number;
    n_lost: number;
    n_open: number;
  };
  failure_signals: { signal: string; count: number }[];
  lowest_win_segments: {
    category: string;
    industry: string;
    win_rate: number;
    n_lost: number;
  }[];
}

export interface AdminSystemStatus {
  use_llm: boolean;
  today: string;
  retrieval_mode: string;
  endpoints: {
    primary: { base_url: string; model: string };
    fallback: { base_url: string; model: string };
  };
  flags: Record<string, boolean>;
  data: {
    reps: number;
    deals: number;
    overlays: string[];
  };
}

export interface AdminUsage {
  totals: { calls: number; prompt_tokens: number; completion_tokens: number; total_tokens: number; estimated_calls: number; est_cost: number };
  cost_per_1k: number;
  by_day: UsageBucket[];
  by_model: UsageBucket[];
  by_label: UsageBucket[];
  recent: {
    ts: string;
    label: string;
    estimated?: boolean;
    streamed?: boolean;
    model: string;
    endpoint: string;
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
  }[];
}

export interface AdminGraph {
  nodes: GraphNode[];
  links: GraphLink[];
  stats: Record<string, number>;
}

