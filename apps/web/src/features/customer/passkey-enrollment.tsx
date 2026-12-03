"use client";

import { useState } from "react";
import {
  creationOptions,
  passkeyFailure,
  passkeyRequest,
  serializePasskey,
} from "./passkeys";

export function PasskeyEnrollment({ onDone }: { onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  async function enroll() {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const data = await passkeyRequest("register-options", {});
      const credential = await navigator.credentials.create({
        publicKey: creationOptions(data),
      });
      await passkeyRequest("register", {
        credential: serializePasskey(credential),
      });
      setSaved(true);
    } catch (failure) {
      setError(passkeyFailure(failure));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section
      className="auth-card"
      aria-labelledby="passkey-title"
      aria-busy={busy}
    >
      <h2 id="passkey-title">
        {saved ? "Your passkey is ready." : "Use your device to sign in."}
      </h2>
      <p>
        {saved
          ? "You can now choose your passkey at sign-in, then enter your authenticator code."
          : "Save a passkey to sign in with your fingerprint, face or device unlock. Your device chooses the available method. Authenticator verification is still required."}
      </p>
      <p className="auth-field-help">
        Your fingerprint and face data stay with your device.
      </p>
      {error && (
        <p className="customer-error" role="alert">
          {error}
        </p>
      )}
      {!saved && (
        <button
          className="product-button auth-submit"
          type="button"
          disabled={busy}
          onClick={() => void enroll()}
        >
          {busy ? "Waiting for your device…" : "Set up a passkey"}
        </button>
      )}
      <button
        className="product-text-link"
        type="button"
        disabled={busy}
        onClick={onDone}
      >
        {saved ? "Continue" : "Skip for now"}
      </button>
    </section>
  );
}
