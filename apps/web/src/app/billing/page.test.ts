import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, expect, it, vi } from "vitest";
import { currentCustomer } from "@/features/customer/server";
import BillingPage from "./page";

vi.mock("@/features/customer/server", () => ({ currentCustomer: vi.fn() }));
vi.mock("@/components/theme-toggle", () => ({ ThemeToggle: () => null }));
vi.mock("@/components/account-avatar", () => ({ AccountAvatar: () => null }));
vi.mock("@/features/billing/guest-checkout", () => ({
  GuestCheckout: () => createElement("main", null, "Public test checkout"),
}));
vi.mock("@/features/billing/dashboard", () => ({
  BillingDashboard: () => createElement("main", null, "Owned billing account"),
}));

beforeEach(() => {
  vi.mocked(currentCustomer).mockClear();
  vi.mocked(currentCustomer).mockResolvedValue({ status: "anonymous" });
});

it.each(["anonymous", "unavailable"] as const)(
  "shows public checkout when customer identity is %s",
  async (status) => {
    vi.mocked(currentCustomer).mockResolvedValue({ status });
    const html = renderToStaticMarkup(
      await BillingPage({ searchParams: Promise.resolve({}) }),
    );
    expect(html).toContain("Public test checkout");
    expect(html).not.toContain("Owned billing account");
  },
);

it("preserves signed-in billing and allows a separate guest test", async () => {
  vi.mocked(currentCustomer).mockResolvedValue({
    status: "authenticated",
    user: { id: "synthetic", full_name: "Test", email: "test@example.test" },
  });
  const account = renderToStaticMarkup(
    await BillingPage({ searchParams: Promise.resolve({}) }),
  );
  expect(account).toContain("Owned billing account");
  vi.mocked(currentCustomer).mockClear();
  const guest = renderToStaticMarkup(
    await BillingPage({ searchParams: Promise.resolve({ guest: "1" }) }),
  );
  expect(guest).toContain("Public test checkout");
  expect(guest).not.toContain("Owned billing account");
  expect(currentCustomer).not.toHaveBeenCalled();
});
