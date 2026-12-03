import { beforeEach, expect, it, vi } from "vitest";
import { runTrialAction, trialApi } from "./client";
import { parseCalendars, parseSession, type TrialSession } from "./contracts";

const { fetcher } = vi.hoisted(() => ({ fetcher: vi.fn<typeof fetch>() }));
vi.mock("@/lib/provider-fetch", () => ({ providerFetch: fetcher }));

beforeEach(() => fetcher.mockReset());

function locationNotRequired() {
  return Response.json(
    {
      error: {
        code: "GHL_TRIAL_LOCATION_NOT_REQUIRED",
        message: "Continue with the selected GHL account.",
      },
    },
    { status: 409 },
  );
}

const connected: TrialSession = {
  state: "CONNECTED",
  expires_at: "2026-12-03T15:00:00Z",
  location_name: "Synthetic business",
  timezone: "America/New_York",
  booking: null,
};

const locationActions: Array<[string, object | undefined]> = [
  ["locations", undefined],
  ["locations?page=synthetic", undefined],
  ["location", { location_id: "location-one" }],
];

it.each(locationActions)(
  "refreshes stale account selection after %s without repeating it",
  async (path, body) => {
    fetcher
      .mockResolvedValueOnce(locationNotRequired())
      .mockResolvedValueOnce(Response.json(connected))
      .mockResolvedValueOnce(
        Response.json({
          calendars: [{ id: "calendar-one", name: "Test calendar", minutes: 30 }],
        }),
      );
    const showSession = vi.fn();
    const showCalendars = vi.fn();
    await runTrialAction(
      async () => {
        await trialApi(path, body);
      },
      async () => {
        const session = parseSession(await trialApi("status"));
        showSession(session);
        if (session.state === "CONNECTED")
          showCalendars(parseCalendars(await trialApi("calendars")));
      },
    );
    expect(showSession).toHaveBeenCalledWith(connected);
    expect(showCalendars).toHaveBeenCalledWith([
      { id: "calendar-one", name: "Test calendar", minutes: 30 },
    ]);
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
      `/api/ghl-trial/${path}`,
      "/api/ghl-trial/status",
      "/api/ghl-trial/calendars",
    ]);
  },
);

it("surfaces failed recovery without retrying account selection or status", async () => {
  fetcher.mockResolvedValueOnce(locationNotRequired());
  const refresh = vi.fn(async () => {
    throw new Error("Session expired. Open the demo again.");
  });
  await expect(
    runTrialAction(async () => {
      await trialApi("location", { location_id: "location-one" });
    }, refresh),
  ).rejects.toThrow("Session expired");
  expect(refresh).toHaveBeenCalledTimes(1);
  expect(fetcher).toHaveBeenCalledTimes(1);
});

it("preserves permission errors and uncertain booking failures", async () => {
  const refresh = vi.fn();
  for (const [path, code] of [
    ["location", "GHL_TRIAL_LOCATION_FORBIDDEN"],
    ["booking", "GHL_TRIAL_TIMEOUT"],
  ]) {
    fetcher.mockResolvedValueOnce(
      Response.json(
        { error: { code, message: "Check status before trying again." } },
        { status: 409 },
      ),
    );
    await expect(
      runTrialAction(async () => {
        await trialApi(path, {});
      }, refresh),
    ).rejects.toThrow("Check status before trying again.");
  }
  expect(refresh).not.toHaveBeenCalled();
  expect(fetcher).toHaveBeenCalledTimes(2);
});

it("does not refresh after a successful action", async () => {
  const task = vi.fn(async () => undefined);
  const refresh = vi.fn();
  await runTrialAction(task, refresh);
  expect(task).toHaveBeenCalledTimes(1);
  expect(refresh).not.toHaveBeenCalled();
});
