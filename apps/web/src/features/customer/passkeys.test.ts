import { afterEach, describe, expect, it, vi } from "vitest";
import {
  creationOptions,
  decodePasskeyBytes,
  encodePasskeyBytes,
  passkeyFailure,
  passkeysAvailable,
  requestOptions,
} from "./passkeys";

afterEach(() => vi.unstubAllGlobals());

describe("passkey browser boundary", () => {
  it("preserves binary credential and challenge bytes in URL-safe form", () => {
    const bytes = Uint8Array.from([0, 255, 251, 128, 42]).buffer;
    const encoded = encodePasskeyBytes(bytes);
    expect(encoded).not.toMatch(/[+/=]/);
    expect(new Uint8Array(decodePasskeyBytes(encoded))).toEqual(
      new Uint8Array(bytes),
    );
    expect(() => decodePasskeyBytes("bad+challenge")).toThrow();
  });
  it("requires device verification and discoverable platform credentials for enrollment", () => {
    const value = creationOptions({
      options: {
        challenge: "AQID",
        rp: { id: "example.test", name: "HVACLine" },
        user: {
          id: "BAUG",
          name: "fictional@example.test",
          displayName: "Fictional",
        },
        pubKeyCredParams: [{ type: "public-key", alg: -7 }],
        excludeCredentials: [{ type: "public-key", id: "BwgJ" }],
      },
    });
    expect(new Uint8Array(value.challenge as ArrayBuffer)).toEqual(
      new Uint8Array([1, 2, 3]),
    );
    expect(value.authenticatorSelection).toEqual({
      authenticatorAttachment: "platform",
      residentKey: "required",
      userVerification: "required",
    });
    expect(
      new Uint8Array(value.excludeCredentials![0].id as ArrayBuffer),
    ).toEqual(new Uint8Array([7, 8, 9]));
    expect(() => creationOptions({ options: { challenge: "AQID" } })).toThrow();
  });
  it("requests discoverable credentials for the exact RP with required verification", () => {
    const options = requestOptions({
      options: {
        challenge: "AQID",
        rpId: "example.test",
        userVerification: "preferred",
      },
    });
    expect(options).toMatchObject({
      rpId: "example.test",
      userVerification: "required",
      allowCredentials: [],
    });
    expect(() => requestOptions({ options: { challenge: "AQID" } })).toThrow();
  });
  it("keeps password fallback clear after cancellation and duplicate enrollment", () => {
    expect(
      passkeyFailure(new DOMException("native detail", "NotAllowedError")),
    ).toContain("use your password");
    expect(
      passkeyFailure(new DOMException("native detail", "InvalidStateError")),
    ).toContain("already has that passkey");
  });
  it("does not request a ceremony on an insecure origin or unsupported browser", async () => {
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    vi.stubGlobal("window", { isSecureContext: false });
    expect(await passkeysAvailable()).toBe(false);
    expect(fetcher).not.toHaveBeenCalled();
  });
});
