import { providerFetch } from "@/lib/provider-fetch";

export function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export async function passkeyRequest(
  action: string,
  body?: object,
  signal?: AbortSignal,
): Promise<unknown> {
  const response = await providerFetch(`/api/account/passkey-${action}`, {
    method: body === undefined ? "GET" : "POST",
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: signal
      ? AbortSignal.any([signal, AbortSignal.timeout(20_000)])
      : AbortSignal.timeout(20_000),
  });
  const data: unknown = await response.json();
  if (!response.ok)
    throw new Error(
      record(data) &&
        record(data.error) &&
        typeof data.error.message === "string"
        ? data.error.message
        : "Passkey sign-in is unavailable. Use your password or try again.",
    );
  return data;
}

export function decodePasskeyBytes(value: string): ArrayBuffer {
  if (!/^[A-Za-z0-9_-]+$/.test(value))
    throw new Error("The passkey request could not be read.");
  return Uint8Array.from(
    atob(value.replace(/-/g, "+").replace(/_/g, "/")),
    (character) => character.charCodeAt(0),
  ).buffer;
}

export function encodePasskeyBytes(value: ArrayBuffer): string {
  return btoa(String.fromCharCode(...new Uint8Array(value)))
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
}

function options(
  value: unknown,
): Record<string, unknown> & { challenge: string } {
  if (
    !record(value) ||
    !record(value.options) ||
    typeof value.options.challenge !== "string"
  )
    throw new Error("The passkey request could not be read.");
  return value.options as Record<string, unknown> & { challenge: string };
}

export function creationOptions(
  value: unknown,
): PublicKeyCredentialCreationOptions {
  const data = options(value);
  if (
    !record(data.user) ||
    typeof data.user.id !== "string" ||
    typeof data.user.name !== "string" ||
    typeof data.user.displayName !== "string" ||
    !record(data.rp) ||
    typeof data.rp.id !== "string" ||
    typeof data.rp.name !== "string" ||
    !Array.isArray(data.pubKeyCredParams)
  )
    throw new Error("The passkey request could not be read.");
  const pubKeyCredParams: PublicKeyCredentialParameters[] =
    data.pubKeyCredParams.map((item: unknown) => {
      if (
        !record(item) ||
        item.type !== "public-key" ||
        typeof item.alg !== "number"
      )
        throw new Error("The passkey request could not be read.");
      return { type: "public-key", alg: item.alg };
    });
  const excludeCredentials: PublicKeyCredentialDescriptor[] = Array.isArray(
    data.excludeCredentials,
  )
    ? data.excludeCredentials.map((item: unknown) => {
        if (
          !record(item) ||
          item.type !== "public-key" ||
          typeof item.id !== "string"
        )
          throw new Error("The passkey request could not be read.");
        return { type: "public-key", id: decodePasskeyBytes(item.id) };
      })
    : [];
  return {
    challenge: decodePasskeyBytes(data.challenge),
    rp: { id: data.rp.id, name: data.rp.name },
    user: {
      id: decodePasskeyBytes(data.user.id),
      name: data.user.name,
      displayName: data.user.displayName,
    },
    pubKeyCredParams,
    excludeCredentials,
    timeout: 60_000,
    authenticatorSelection: {
      authenticatorAttachment: "platform",
      residentKey: "required",
      userVerification: "required",
    },
    attestation: "none",
  };
}

export function requestOptions(
  value: unknown,
): PublicKeyCredentialRequestOptions {
  const data = options(value);
  if (typeof data.rpId !== "string")
    throw new Error("The passkey request could not be read.");
  return {
    rpId: data.rpId,
    challenge: decodePasskeyBytes(data.challenge),
    timeout: 60_000,
    allowCredentials: [],
    userVerification: "required",
  };
}

export function serializePasskey(value: Credential | null): object {
  if (!(value instanceof PublicKeyCredential))
    throw new Error("No passkey was selected.");
  const response = value.response;
  return {
    id: value.id,
    rawId: encodePasskeyBytes(value.rawId),
    type: value.type,
    authenticatorAttachment: value.authenticatorAttachment,
    clientExtensionResults: value.getClientExtensionResults(),
    response:
      response instanceof AuthenticatorAttestationResponse
        ? {
            clientDataJSON: encodePasskeyBytes(response.clientDataJSON),
            attestationObject: encodePasskeyBytes(response.attestationObject),
            transports: response.getTransports?.() ?? [],
          }
        : response instanceof AuthenticatorAssertionResponse
          ? {
              clientDataJSON: encodePasskeyBytes(response.clientDataJSON),
              authenticatorData: encodePasskeyBytes(response.authenticatorData),
              signature: encodePasskeyBytes(response.signature),
              userHandle: response.userHandle
                ? encodePasskeyBytes(response.userHandle)
                : null,
            }
          : (() => {
              throw new Error("The passkey response could not be read.");
            })(),
  };
}

export function passkeyFailure(failure: unknown): string {
  if (
    failure instanceof Error &&
    ["NotAllowedError", "AbortError"].includes(failure.name)
  )
    return "Passkey sign-in was cancelled or unavailable. Try again or use your password.";
  if (failure instanceof Error && failure.name === "InvalidStateError")
    return "This device already has that passkey. Use it to sign in or choose another device.";
  return failure instanceof Error &&
    !["TypeError", "TimeoutError"].includes(failure.name)
    ? failure.message
    : "Passkey sign-in is unavailable. Use your password or try again.";
}

export async function passkeysAvailable(): Promise<boolean> {
  if (
    !window.isSecureContext ||
    typeof PublicKeyCredential === "undefined" ||
    !navigator.credentials
  )
    return false;
  const config = await passkeyRequest("config");
  return record(config) && config.enabled === true;
}
