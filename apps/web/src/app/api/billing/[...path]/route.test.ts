import { NextRequest } from "next/server";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { customerBackend } from "@/features/customer/server";
import { GET, POST } from "./route";

vi.mock("@/features/customer/server", async (importOriginal) => {
  const actual =
    await importOriginal<typeof import("@/features/customer/server")>();
  return { ...actual, customerBackend: vi.fn() };
});

const origin = "https://hvacline.example";
const body = {
  request_id: "00000000-0000-4000-8000-000000000001",
  requested_at: "2026-11-30T10:00:00Z",
  plan: "essential",
  accepted_amount: 24900,
  explicit_confirmation: true,
};

beforeEach(() => {
  vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "https://api.example");
  vi.stubEnv("CUSTOMER_PORTAL_SECRET", "");
  vi.mocked(customerBackend).mockReset();
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

function context(path: string) {
  return { params: Promise.resolve({ path: path.split("/") }) };
}

function post(path: string, requestOrigin = origin) {
  return new NextRequest(`${origin}/api/billing/${path}`, {
    method: "POST",
    headers: { origin: requestOrigin, "content-type": "application/json" },
    body: JSON.stringify(body),
  });
}

it("forwards guest checkout without login cookies or portal credentials", async () => {
  const fetcher = vi.fn().mockResolvedValue(
    Response.json({ url: "https://checkout.stripe.com/c/pay/cs_test_guest" }),
  );
  vi.stubGlobal("fetch", fetcher);
  const response = await POST(post("guest-checkout"), context("guest-checkout"));
  expect(response.status).toBe(200);
  expect(fetcher).toHaveBeenCalledWith(
    "https://api.example/api/v1/billing/guest-checkout",
    expect.objectContaining({
      method: "POST",
      body: JSON.stringify(body),
      headers: { "Content-Type": "application/json" },
      redirect: "error",
    }),
  );
  expect(customerBackend).not.toHaveBeenCalled();
  expect(response.headers.get("cache-control")).toBe("no-store");
});

it("rejects cross-origin guest checkout before forwarding", async () => {
  const fetcher = vi.fn();
  vi.stubGlobal("fetch", fetcher);
  const response = await POST(
    post("guest-checkout", "https://other.example"),
    context("guest-checkout"),
  );
  expect(response.status).toBe(403);
  expect(fetcher).not.toHaveBeenCalled();
});

it.each(["checkout", "topup", "refresh", "portal"])(
  "keeps %s behind the customer session backend",
  async (path) => {
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    vi.mocked(customerBackend).mockResolvedValue(
      Response.json(
        { error: { message: "Sign in required." } },
        { status: 401 },
      ),
    );
    expect((await POST(post(path), context(path))).status).toBe(401);
    expect(customerBackend).toHaveBeenCalled();
    expect(fetcher).not.toHaveBeenCalled();
  },
);

it.each(["status", "history"])(
  "keeps %s behind the customer session backend",
  async (path) => {
    vi.mocked(customerBackend).mockResolvedValue(
      Response.json(
        { error: { message: "Sign in required." } },
        { status: 401 },
      ),
    );
    const response = await GET(
      new NextRequest(`${origin}/api/billing/${path}`),
      context(path),
    );
    expect(response.status).toBe(401);
    expect(customerBackend).toHaveBeenCalled();
  },
);
