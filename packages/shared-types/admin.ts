/** Admin responses. Mirrors apps/api/app/schemas/admin.py; change both together. Times are UTC, ISO 8601. */

export interface Admin {
  id: string;
  email: string;
}

export type RunStatus = "running" | "succeeded" | "partial" | "failed" | "aborted";

export interface IngestionRun {
  id: string;
  status: RunStatus;
  started_at: string;
  completed_at: string | null;
  articles_found: number;
  articles_inserted: number;
  duplicates_skipped: number;
  error_count: number;
}

export interface Dashboard {
  articles_total: number;
  articles_last_24h: number;
  latest_run: IngestionRun | null;
}

export interface SourceStatus {
  code: string;
  name: string;
  feed_url: string;
  website_url: string | null;
  language: string | null;
  enabled: boolean;
  last_attempt_at: string | null;
  last_success_at: string | null;
  /** Null once the source works again. */
  last_error: string | null;
}

export interface IngestionLog {
  id: string;
  run_id: string;
  source: { code: string; name: string };
  status: "succeeded" | "failed";
  articles_found: number;
  articles_inserted: number;
  error_message: string | null;
  attempted_at: string;
}
