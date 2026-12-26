import { cookies } from "next/headers";
import type { Admin } from "@spandanam/shared-types/admin";

import { API_BASE_URL } from "@/lib/api-base";

const SESSION_COOKIE = "spandanam_admin"; // set by apps/api/app/api/v1/admin_auth.py

/** Server only: who is signed in, or null. The API decides; throws if it can't be asked. */
export async function getAdmin(): Promise<Admin | null> {
  const session = (await cookies()).get(SESSION_COOKIE);
  if (!session) return null;
  const response = await fetch(`${API_BASE_URL}/api/v1/admin/me`, {
    headers: { Cookie: `${SESSION_COOKIE}=${session.value}` },
    cache: "no-store",
    signal: AbortSignal.timeout(10_000),
  });
  if (response.status === 401) return null;
  if (!response.ok) throw new Error(`The admin API answered ${response.status}`);
  return response.json();
}
