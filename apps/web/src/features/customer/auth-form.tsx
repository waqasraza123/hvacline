"use client";

import { providerFetch } from "@/lib/provider-fetch";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { LoadingSpinner } from "@/components/loading-spinner";
import { Brand } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";
import { ProductIcon, VoiceSymbol } from "@/components/product-icons";
import { type AuthIntent, authPageHref } from "./auth-continuation";
import {
  passkeyFailure,
  passkeyRequest,
  passkeysAvailable,
  record,
  requestOptions,
  serializePasskey,
} from "./passkeys";

export function AuthForm({
  mode,
  intent,
}: {
  mode: "login" | "signup";
  intent?: AuthIntent;
}) {
  const signup = mode === "signup";
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [passkeySupported, setPasskeySupported] = useState(false);
  const pendingPasskey = useRef<AbortController | undefined>(undefined);
  const authenticatePasskey = useCallback(
    async (conditional: boolean) => {
      pendingPasskey.current?.abort();
      const controller = new AbortController();
      pendingPasskey.current = controller;
      if (!conditional) {
        setBusy(true);
        setError("");
      }
      try {
        const data = await passkeyRequest(
          "login-options",
          {},
          controller.signal,
        );
        if (controller.signal.aborted) return;
        const credential = await navigator.credentials.get({
          publicKey: requestOptions(data),
          mediation: conditional ? "conditional" : "optional",
          signal: controller.signal,
        });
        if (controller.signal.aborted) return;
        setBusy(true);
        setError("");
        const result = await passkeyRequest(
          "login",
          { credential: serializePasskey(credential) },
          controller.signal,
        );
        if (controller.signal.aborted) return;
        if (!record(result) || result.mfa_required !== true)
          throw new Error("Continue with your password and authenticator.");
        router.replace(authPageHref("/mfa", intent));
        router.refresh();
      } catch (failure) {
        if (
          !controller.signal.aborted &&
          (!conditional ||
            !(failure instanceof Error) ||
            failure.name !== "NotAllowedError")
        )
          setError(passkeyFailure(failure));
      } finally {
        if (!controller.signal.aborted) {
          setBusy(false);
          pendingPasskey.current = undefined;
        }
      }
    },
    [router, intent],
  );
  useEffect(() => {
    if (signup) return;
    let active = true;
    void passkeysAvailable()
      .then(async (available) => {
        if (!active) return;
        setPasskeySupported(available);
        if (
          available &&
          (await PublicKeyCredential.isConditionalMediationAvailable?.()) &&
          active
        )
          void authenticatePasskey(true);
      })
      .catch(() => undefined);
    return () => {
      active = false;
      pendingPasskey.current?.abort();
    };
  }, [signup, authenticatePasskey]);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    pendingPasskey.current?.abort();
    const fields = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      const response = await providerFetch(`/api/account/${mode}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: fields.get("email"),
          password: fields.get("password"),
          ...(signup
            ? {
                full_name: fields.get("full_name"),
              }
            : {}),
        }),
        signal: AbortSignal.timeout(20000),
      });
      if (!response.ok) {
        const body: unknown = await response.json();
        const message =
          typeof body === "object" &&
          body !== null &&
          "error" in body &&
          typeof body.error === "object" &&
          body.error !== null &&
          "message" in body.error &&
          typeof body.error.message === "string"
            ? body.error.message
            : "We couldn’t finish that. Check your details and try again.";
        throw new Error(message);
      }
      const result: unknown = await response.json();
      if (
        typeof result !== "object" ||
        result === null ||
        !("mfa_required" in result) ||
        result.mfa_required !== true
      ) {
        throw new Error(
          "Authenticator setup or verification is required to sign in.",
        );
      }
      router.replace(authPageHref("/mfa", intent));
      router.refresh();
    } catch (failure) {
      setError(
        failure instanceof Error &&
          failure.name !== "TimeoutError" &&
          failure.name !== "TypeError"
          ? failure.message
          : "We couldn’t connect. Please try again in a moment.",
      );
      setBusy(false);
    }
  }
  return (
    <div className="customer-shell auth-page">
      <header className="product-header product-container">
        <Brand />
        <div className="product-page-actions">
          <ThemeToggle />
          <Link className="product-text-link" href="/">
            Back to home <span>↗</span>
          </Link>
        </div>
      </header>
      <main className="auth-layout product-container">
        <section className="auth-story">
          <p className="product-eyebrow">A BETTER WAY TO BOOK.</p>
          <h1>
            Your comfort.
            <br />
            <span>
              One conversation
              <br />
              away.
            </span>
          </h1>
          <p>
            A little less waiting. A lot less back-and-forth. Let’s find the
            right time for your home.
          </p>
          <div className="auth-line-mark">
            <span>
              <VoiceSymbol />
            </span>
            <div>
              Meet Line<small>Your AI booking assistant</small>
            </div>
          </div>
          <ul>
            <li>
              <ProductIcon name="check" /> Talk through what you need.
            </li>
            <li>
              <ProductIcon name="check" /> Choose an available appointment.
            </li>
            <li>
              <ProductIcon name="check" /> Keep your bookings in one place.
            </li>
          </ul>
        </section>
        <section className="auth-card" aria-labelledby="auth-title">
          <span className="auth-card-icon">
            <ProductIcon name={signup ? "home" : "calendar"} />
          </span>
          <h2 id="auth-title">
            {signup ? "Make yourself at home." : "Good to have you back."}
          </h2>
          <p>
            {intent === "demo-call"
              ? "Sign in or create an account, then complete authenticator verification to continue to your demo call."
              : signup
                ? "Create your account, then set up your required authenticator."
                : "Sign in with your password and authenticator to continue."}
          </p>
          <form onSubmit={(event) => void submit(event)} aria-busy={busy}>
            {signup && (
              <label htmlFor="full_name">
                Your name
                <input
                  autoComplete="name"
                  id="full_name"
                  name="full_name"
                  required
                  maxLength={160}
                  disabled={busy}
                  placeholder="Full name"
                />
              </label>
            )}
            <label htmlFor="email">
              Email address
              <input
                id="email"
                name="email"
                type="email"
                autoComplete={
                  signup
                    ? "email"
                    : passkeySupported
                      ? "username webauthn"
                      : "username"
                }
                maxLength={254}
                required
                disabled={busy}
                placeholder="you@example.com"
              />
            </label>
            <label htmlFor="password">
              Password
              <span className="password-field">
                <input
                  id="password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete={signup ? "new-password" : "current-password"}
                  minLength={signup ? 15 : 1}
                  maxLength={128}
                  required
                  disabled={busy}
                  aria-describedby={signup ? "password-help" : undefined}
                  placeholder={
                    signup ? "Create a strong password" : "Your password"
                  }
                />
                <button
                  type="button"
                  aria-pressed={showPassword}
                  aria-controls="password"
                  onClick={() => setShowPassword(!showPassword)}
                >
                  {showPassword ? "Hide" : "Show"}
                </button>
              </span>
            </label>
            {signup && (
              <p className="auth-field-help" id="password-help">
                Use at least 15 characters. A few memorable words work well.
              </p>
            )}
            {error && (
              <p className="customer-error" role="alert">
                {error}
              </p>
            )}
            <button
              className="product-button auth-submit"
              disabled={busy}
              type="submit"
            >
              {busy ? (
                <LoadingSpinner label="Just a moment…" />
              ) : signup ? (
                "Create account & set up authenticator"
              ) : (
                "Continue to authenticator"
              )}
              {!busy && <ProductIcon name="arrow" />}
            </button>
          </form>
          {!signup && passkeySupported && (
            <div>
              <button
                className="product-button product-button-secondary auth-submit"
                type="button"
                disabled={busy}
                onClick={() => void authenticatePasskey(false)}
              >
                Sign in with a passkey
              </button>
              <p className="auth-field-help">
                Use your fingerprint, face or device unlock, then complete
                authenticator verification.
              </p>
            </div>
          )}
          <p className="auth-switch">
            {signup ? "Already have an account?" : "New to HVACLine?"}{" "}
            <Link href={authPageHref(signup ? "/login" : "/signup", intent)}>
              {signup ? "Sign in" : "Create an account"}
            </Link>
          </p>
          <p className="auth-privacy">
            <ProductIcon name="shield" /> Your microphone stays off until you
            choose to start.
          </p>
        </section>
      </main>
      <footer className="auth-footer product-container">
        Good service starts with a better conversation.
      </footer>
    </div>
  );
}
