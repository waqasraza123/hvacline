import { providerFetch } from "@/lib/provider-fetch";
import { record } from "./contracts";

class TrialApiError extends Error {
  constructor(
    message: string,
    readonly code: string | null,
  ) {
    super(message);
    this.name = "TrialApiError";
  }
}

export async function trialApi(path: string, body?: object): Promise<unknown> {
  const response = await providerFetch(`/api/ghl-trial/${path}`, {
    method: body ? "POST" : "GET",
    cache: "no-store",
    redirect: "error",
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(35_000),
  });
  const value: unknown = await response.json();
  if (!response.ok) {
    const error = record(value) && record(value.error) ? value.error : null;
    throw new TrialApiError(
      typeof error?.message === "string"
        ? error.message
        : "The connection was interrupted. Check status before trying again.",
      typeof error?.code === "string" ? error.code : null,
    );
  }
  return value;
}

export async function runTrialAction(
  task: () => Promise<void>,
  refreshSession: () => Promise<void>,
): Promise<void> {
  try {
    await task();
  } catch (error) {
    if (
      !(error instanceof TrialApiError) ||
      error.code !== "GHL_TRIAL_LOCATION_NOT_REQUIRED"
    )
      throw error;
    await refreshSession();
  }
}
