"use client";

import { useEffect, useState } from "react";
import { PasskeyEnrollment } from "./passkey-enrollment";
import {
  passkeyFailure,
  passkeyRequest,
  passkeysAvailable,
  record,
} from "./passkeys";

type SavedPasskey = { id: string; created_at: string; active: boolean };

export function PasskeySettings() {
  const [keys, setKeys] = useState<SavedPasskey[]>([]);
  const [available, setAvailable] = useState(false);
  const [canEnroll, setCanEnroll] = useState(false);
  const [loading, setLoading] = useState(true);
  const [enrolling, setEnrolling] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  function reload() {
    setLoading(true);
    setError("");
    setRevision((value) => value + 1);
  }
  useEffect(() => {
    let active = true;
    void (async () => {
      const supported = await passkeysAvailable();
      if (!active) return;
      setAvailable(supported);
      if (!supported) return;
      const data = await passkeyRequest("list");
      if (
        !record(data) ||
        !Array.isArray(data.passkeys) ||
        !data.passkeys.every(
          (item: unknown) =>
            record(item) &&
            typeof item.id === "string" &&
            typeof item.created_at === "string" &&
            typeof item.active === "boolean",
        )
      )
        throw new Error("Your passkeys could not be loaded. Try again.");
      if (active) setKeys(data.passkeys as SavedPasskey[]);
      const platform =
        await PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable();
      if (active) setCanEnroll(platform);
    })()
      .catch((failure: unknown) => {
        if (active) setError(passkeyFailure(failure));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [revision]);
  async function remove(id: string) {
    setBusy(true);
    setError("");
    try {
      await passkeyRequest("remove", { id });
      reload();
    } catch (failure) {
      setError(passkeyFailure(failure));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <section
        className="auth-card"
        aria-labelledby="security-title"
        aria-busy={loading || busy}
      >
        <h1 id="security-title">Your sign-in passkeys</h1>
        <p>
          Use fingerprint, face recognition or your device unlock to continue to
          authenticator verification.
        </p>
        {loading ? (
          <p role="status">Loading passkeys…</p>
        ) : !available ? (
          <p>
            Passkeys are unavailable here. You can continue using your password
            and authenticator.
          </p>
        ) : (
          <>
            {keys.length === 0 ? (
              <p>No passkeys saved yet.</p>
            ) : (
              <ul>
                {keys.map((key, index) => (
                  <li key={key.id}>
                    Passkey {index + 1} · Added{" "}
                    {new Date(key.created_at).toLocaleDateString()}
                    {!key.active &&
                      " · Set up again after authenticator recovery"}{" "}
                    <button
                      className="product-text-link"
                      type="button"
                      disabled={busy || enrolling}
                      onClick={() => void remove(key.id)}
                      aria-label={`Remove passkey ${index + 1}`}
                    >
                      Remove
                    </button>
                  </li>
                ))}
              </ul>
            )}
            {canEnroll && !enrolling && (
              <button
                className="product-button"
                type="button"
                disabled={busy}
                onClick={() => setEnrolling(true)}
              >
                Add a passkey
              </button>
            )}
            <p className="auth-field-help">
              To add a passkey, sign in with your authenticator within the last
              10 minutes. Removing it here stops website access; your device may
              keep its own saved entry.
            </p>
          </>
        )}
        {error && (
          <p className="customer-error" role="alert">
            {error}
          </p>
        )}
        {error && (
          <button
            className="product-text-link"
            type="button"
            disabled={loading || busy}
            onClick={reload}
          >
            Try again
          </button>
        )}
      </section>
      {enrolling && (
        <PasskeyEnrollment
          onDone={() => {
            setEnrolling(false);
            reload();
          }}
        />
      )}
    </>
  );
}
