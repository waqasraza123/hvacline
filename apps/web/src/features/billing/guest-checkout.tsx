"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { LoadingSpinner } from "@/components/loading-spinner";
import { billingRequest, checkoutRedirect, draftCatalog } from "./contracts";
import type { Catalog, Plan, PlanKey } from "./contracts";
import { PlanCards } from "./pricing";
import styles from "./billing.module.css";

type GuestPurchase = {
  request_id: string;
  requested_at: string;
  plan: PlanKey;
  accepted_amount: number;
  explicit_confirmation: true;
};

const STORAGE_KEY = "hvacline-guest-checkout";

function savedPurchase(raw: string): GuestPurchase {
  const value: unknown = JSON.parse(raw);
  if (
    typeof value !== "object" ||
    value === null ||
    !("request_id" in value) ||
    typeof value.request_id !== "string" ||
    !/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i.test(
      value.request_id,
    ) ||
    !("requested_at" in value) ||
    typeof value.requested_at !== "string" ||
    !Number.isFinite(Date.parse(value.requested_at)) ||
    !("plan" in value) ||
    typeof value.plan !== "string" ||
    !["essential", "comfort", "complete"].includes(value.plan) ||
    !("accepted_amount" in value) ||
    typeof value.accepted_amount !== "number" ||
    !Number.isInteger(value.accepted_amount) ||
    value.accepted_amount <= 0 ||
    !("explicit_confirmation" in value) ||
    value.explicit_confirmation !== true
  ) {
    throw new Error(
      "The saved test request could not be read. Review previous attempts in the Stripe sandbox before starting a separate test.",
    );
  }
  return value as GuestPurchase;
}

export function GuestCheckout() {
  const [catalog, setCatalog] = useState<Catalog>(draftCatalog);
  const [loading, setLoading] = useState(true);
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState<GuestPurchase>();
  const busyRef = useRef(false);

  useEffect(() => {
    let active = true;
    try {
      const url = new URL(window.location.href);
      const returned = url.searchParams.get("guest_checkout");
      if (returned === "returned") {
        sessionStorage.removeItem(STORAGE_KEY);
        setPending(undefined);
        setMessage(
          "You returned from Stripe. Review the test payment in the Stripe sandbox. Guest tests do not credit account hours.",
        );
      } else {
        const raw = sessionStorage.getItem(STORAGE_KEY);
        if (raw) setPending(savedPurchase(raw));
        if (returned === "canceled")
          setMessage(
            "Checkout was canceled. Choose the same package to resume your test.",
          );
      }
      if (returned) {
        url.searchParams.delete("guest_checkout");
        window.history.replaceState(window.history.state, "", url);
      }
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Allow browser storage to keep your test request for retries.",
      );
    }
    void billingRequest<Catalog>("plans")
      .then((value) => {
        if (active) setCatalog(value);
      })
      .catch((failure: unknown) => {
        if (active)
          setError(
            failure instanceof Error
              ? failure.message
              : "Test checkout is temporarily unavailable.",
          );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function choose(plan: Plan) {
    if (busyRef.current || !accepted || !catalog.checkout_enabled) return;
    busyRef.current = true;
    setBusy(plan.key);
    setError("");
    let redirecting = false;
    try {
      const raw = sessionStorage.getItem(STORAGE_KEY);
      const purchase = raw
        ? savedPurchase(raw)
        : {
            request_id: crypto.randomUUID(),
            requested_at: new Date().toISOString(),
            plan: plan.key,
            accepted_amount: plan.amount,
            explicit_confirmation: true as const,
          };
      if (purchase.plan !== plan.key)
        throw new Error(
          "Choose the same package to retry the saved test, or deliberately start a separate test below.",
        );
      if (Date.now() - Date.parse(purchase.requested_at) >= 23 * 60 * 60 * 1000)
        throw new Error(
          "This test is too old to retry safely. Review previous attempts in the Stripe sandbox before starting a separate test.",
        );
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(purchase));
      setPending(purchase);
      const result = await billingRequest<{ url: string }>(
        "guest-checkout",
        "POST",
        purchase,
      );
      checkoutRedirect(result.url, "checkout");
      redirecting = true;
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Test checkout could not open. Retry the same package.",
      );
    } finally {
      if (!redirecting) {
        busyRef.current = false;
        setBusy("");
      }
    }
  }

  return (
    <main className={`${styles.dashboard} product-container`}>
      <div className={styles.sectionTop}>
        <span className={styles.eyebrow}>TRY STRIPE CHECKOUT</span>
        <span className={styles.testBadge}>
          SANDBOX ONLY · NO REAL CHARGES
        </span>
      </div>
      <div className={styles.accountHeading}>
        <div>
          <h1>
            Test checkout.
            <br />
            <span>No login needed.</span>
          </h1>
          <p>
            Choose a package and try the hosted Stripe payment flow. No signup
            or MFA required.
          </p>
        </div>
      </div>
      <div className={styles.sandboxNote}>
        <strong>Use test details only.</strong>
        <span>
          Test card 4242 4242 4242 4242, a future expiry and any three-digit CVC.
          This creates a test subscription; guest payments do not add account
          hours or book a visit.
        </span>
      </div>
      {error && (
        <p className={styles.error} role="alert">{error}</p>
      )}
      {message && (
        <p className={styles.notice} role="status">{message}</p>
      )}
      {loading ? (
        <div className={styles.loadingPanel}>
          <LoadingSpinner label="Loading test packages…" />
        </div>
      ) : (
        <>
          {!catalog.checkout_enabled && (
            <p className={styles.notice}>
              Stripe sandbox checkout is not configured yet. Package prices
              are shown for preview.
            </p>
          )}
          <label className={styles.consent}>
            <input
              type="checkbox"
              checked={accepted}
              disabled={!!busy}
              onChange={(event) => setAccepted(event.target.checked)}
            />
            <span>
              I understand each package starts a monthly test subscription at
              the displayed price. No real money is collected.
            </span>
          </label>
          <PlanCards
            plans={catalog.plans}
            onChoose={(plan) => void choose(plan)}
            busy={busy}
            disabled={!accepted || !catalog.checkout_enabled}
            guest
          />
        </>
      )}
      <div className={styles.notice}>
        <p>
          {pending
            ? "A test request is saved in this tab. Retry the same package if the connection was interrupted."
            : "Your test requests stay in this tab for retries."}{" "}
          Starting a separate test leaves earlier sessions and subscriptions
          in the Stripe sandbox. Review them there first.
        </p>
        <button
          className={styles.secondary}
          disabled={loading || !!busy}
          onClick={() => {
            try {
              sessionStorage.removeItem(STORAGE_KEY);
              setPending(undefined);
              setAccepted(false);
              setError("");
              setMessage(
                "Ready for a separate test. Earlier sessions and subscriptions remain in the Stripe sandbox.",
              );
            } catch {
              setError("Allow browser storage before starting another test.");
            }
          }}
        >
          Start a separate test
        </button>
      </div>
      <p className={styles.finePrint}>
        For your saved package, hours and billing history,{" "}
        <Link href="/login?intent=billing">sign in to your account</Link>.
        Guest tests are managed in the Stripe sandbox.
      </p>
    </main>
  );
}
