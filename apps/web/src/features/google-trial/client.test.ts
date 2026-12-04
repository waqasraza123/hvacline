import { afterEach, expect, it, vi } from "vitest";
import { trialApi } from "./client";

afterEach(() => vi.unstubAllGlobals());

it("does not repeat a booking request after a failed provider response", async () => {
  const fetcher = vi.fn().mockResolvedValue(
    Response.json(
      {
        error: {
          code: "GOOGLE_TRIAL_TIMEOUT",
          message: "Check booking status before trying again.",
        },
      },
      { status: 503 },
    ),
  );
  vi.stubGlobal("fetch", fetcher);
  await expect(trialApi("booking", { confirmed: true })).rejects.toThrow(
    "Check booking status",
  );
  expect(fetcher).toHaveBeenCalledTimes(1);
  expect(fetcher).toHaveBeenCalledWith(
    "/api/google-trial/booking",
    expect.objectContaining({ method: "POST" }),
  );
});
