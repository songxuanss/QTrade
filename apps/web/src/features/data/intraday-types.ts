export type IntradayFreshnessKey = {
  scope_id: string;
  source: string;
  instrument_id: string;
  granularity: string;
  mapping_version: string;
};

export type IntradaySnapshot = {
  key: IntradayFreshnessKey;
  last_completed_bar: string | null;
  threshold_seconds: number;
  lag_seconds: number;
  status: "current" | "late" | "closed" | "unknown";
  checked_at: string;
  basis: string;
};

export type FinalizationConflict = {
  timestamp: string;
  kind: string;
  observed?: string[];
  authoritative?: string[];
};

export type FinalizationReport = {
  scope_id: string;
  instrument_id: string;
  day: string;
  publication: Record<string, unknown> | null;
  matched: number;
  conflicts: FinalizationConflict[];
  missing: string[];
  limitations: string[];
};
