import { NextRequest } from "next/server";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { handleTrial, handleTrialCallback, TRIAL_COOKIE } from "./proxy";

const fetcher = vi.fn<typeof fetch>();
const origin = "https://hvacline.example";
const token = "s".repeat(43);
beforeEach(() => {
  fetcher.mockReset();
  vi.stubGlobal("fetch", fetcher);
  vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "https://api.example.com");
  vi.stubEnv(
    "GOOGLE_TRIAL_PORTAL_SECRET",
    "synthetic-trial-portal-key-at-least-32-characters",
  );
  vi.stubEnv(
    "GOOGLE_TRIAL_REDIRECT_URI",
    `${origin}/api/integrations/google-calendar/callback`,
  );
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

function post(
  path: string,
  headers: Record<string, string> = {},
  body: object = {},
) {
  return new NextRequest(`${origin}/api/google-trial/${path}`, {
    method: "POST",
    headers: {
      Origin: origin,
      "Content-Type": "application/json",
      Cookie: `${TRIAL_COOKIE}=${token}`,
      ...headers,
    },
    body: JSON.stringify(body),
  });
}

it("rejects cross-origin writes, unknown paths, and browser callback submissions", async () => {
  expect(
    (
      await handleTrial(
        post("authorize", { Origin: "https://foreign.example" }),
        "authorize",
      )
    ).status,
  ).toBe(403);
  expect((await handleTrial(post("callback"), "callback")).status).toBe(404);
  expect((await handleTrial(post("../workspace"), "../workspace")).status).toBe(
    404,
  );
  expect(fetcher).not.toHaveBeenCalled();
});

it("issues a separate HttpOnly Lax cookie without requiring an HVACline account", async () => {
  fetcher.mockResolvedValue(Response.json({ state: "READY" }));
  const request = new NextRequest(`${origin}/api/google-trial/session`, {
    method: "POST",
    headers: { Origin: origin, "Content-Type": "application/json" },
    body: "{}",
  });
  const response = await handleTrial(request, "session");
  expect(response.headers.get("set-cookie")).toContain(`${TRIAL_COOKIE}=`);
  expect(response.headers.get("set-cookie")).toContain("HttpOnly");
  expect(response.headers.get("set-cookie")).toContain("SameSite=lax");
  expect(response.headers.get("set-cookie")).toContain("Max-Age=1800");
  expect(await response.json()).not.toHaveProperty("session_token");
});

it("forwards only the trial cookie and configured server key", async () => {
  fetcher.mockResolvedValue(Response.json({ state: "CONNECTED" }));
  const response = await handleTrial(
    post("authorize", {
      Authorization: "Bearer browser-controlled",
      "X-Google-Trial-Key": "browser-controlled",
    }),
    "authorize",
  );
  expect(response.headers.get("set-cookie")).toBeNull();
  expect(fetcher).toHaveBeenCalledWith(
    "https://api.example.com/api/v1/google-trial/authorize",
    expect.objectContaining({
      redirect: "error",
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
        "X-Google-Trial-Key":
          "synthetic-trial-portal-key-at-least-32-characters",
        "X-Google-Trial-Visitor": token,
      },
    }),
  );
});

it("does not accept customer or staff cookies as trial identity", async () => {
  const request = new NextRequest(`${origin}/api/google-trial/status`, {
    headers: {
      Cookie:
        "hvacline-session=customer; hvacline-workspace=staff; hvacline-ghl-trial=sssssssssssssssssssssssssssssssssssssssssss",
    },
  });
  expect((await handleTrial(request, "status")).status).toBe(401);
  expect(fetcher).not.toHaveBeenCalled();
});

it("handles OAuth on the server and removes codes from the returned page", async () => {
  fetcher.mockResolvedValue(Response.json({ state: "CONNECTED" }));
  const state = "v".repeat(43);
  const request = new NextRequest(
    `${origin}/api/integrations/google-calendar/callback?${new URLSearchParams({ state, code: "synthetic-authorization-code" })}`,
    { headers: { Cookie: `${TRIAL_COOKIE}=${token}` } },
  );
  const response = await handleTrialCallback(request);
  const html = await response.text();
  expect(fetcher).toHaveBeenCalledWith(
    "https://api.example.com/api/v1/google-trial/callback",
    expect.objectContaining({
      method: "POST",
      body: JSON.stringify({
        state,
        code: "synthetic-authorization-code",
        denied: false,
      }),
    }),
  );
  expect(html).toContain("postMessage");
  expect(html).toContain('outcome:"approved"');
  expect(html).not.toContain("synthetic-authorization-code");
  expect(html).not.toContain(state);
  expect(response.headers.get("Referrer-Policy")).toBe("no-referrer");
  expect(response.headers.get("Content-Security-Policy")).toContain(
    "frame-ancestors 'none'",
  );
});

it("fails closed for callback cookies, state, or origin that do not match", async () => {
  const response = await handleTrialCallback(
    new NextRequest(
      `https://foreign.example/api/integrations/google-calendar/callback?state=${"v".repeat(43)}&code=synthetic`,
      { headers: { Cookie: `${TRIAL_COOKIE}=${token}` } },
    ),
  );
  expect(await response.text()).toContain('outcome:"failed"');
  expect(fetcher).not.toHaveBeenCalled();
});
