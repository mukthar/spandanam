import type { Admin, Dashboard, IngestionLog, IngestionRun, SourceStatus } from "@spandanam/shared-types/admin";

const TIMEOUT_MS = 15_000;

/** The API answered, but not with success. Network failures stay ordinary errors. */
export class AdminApiError extends Error {
  constructor(readonly status: number) {
    super(`The admin API answered ${status}`);
  }
}

/** Browser only: a path on this site, which next.config.ts passes on to the API. */
async function request(path: string, init: RequestInit = {}): Promise<Response> {
  return fetch(`/api/v1/admin${path}`, { cache: "no-store", signal: AbortSignal.timeout(TIMEOUT_MS), ...init });
}

async function get<T>(path: string): Promise<T> {
  const response = await request(path);
  if (!response.ok) throw new AdminApiError(response.status);
  return response.json();
}

const getItems = async <T>(path: string) => (await get<{ items: T[] }>(path)).items;

export async function signIn(email: string, password: string): Promise<Admin> {
  const response = await request("/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!response.ok) throw new AdminApiError(response.status);
  return response.json();
}

/** Resolves when no session is left, including when it had already ended. */
export async function signOut(): Promise<void> {
  const response = await request("/logout", { method: "POST" });
  if (!response.ok && response.status !== 401) throw new AdminApiError(response.status);
}

export const getDashboard = () => get<Dashboard>("/dashboard");
export const getSources = () => getItems<SourceStatus>("/sources");
export const getRecentRuns = () => getItems<IngestionRun>("/ingestion-runs?limit=10");
export const getRecentErrors = () => getItems<IngestionLog>("/ingestion-logs?status=failed&limit=10");

/** Starts a run, or finds the one that is already going. runId is null if that one has no record yet. */
export async function startRefresh(): Promise<{ runId: string | null; alreadyRunning: boolean }> {
  const response = await request("/ingestion/refresh", { method: "POST" });
  if (response.status === 409) return { runId: (await response.json()).active_run_id, alreadyRunning: true };
  if (!response.ok) throw new AdminApiError(response.status);
  return { runId: (await response.json()).run_id, alreadyRunning: false };
}
