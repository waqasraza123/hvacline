import { NextRequest, NextResponse } from "next/server";
import { cookies } from "next/headers";
import {
  CUSTOMER_COOKIE,
  CUSTOMER_MFA_COOKIE,
  CustomerBackendError,
  completeCustomerLogout,
  customerBackend,
  parseCustomer,
} from "@/features/customer/server";
import {
  forwardResponse,
  proxyFailure,
  requestBody,
  requireSameOrigin,
} from "@/features/customer/proxy";

type Context = { params: Promise<{ action: string }> };
const passkeyActions = [
  "passkey-config",
  "passkey-list",
  "passkey-register-options",
  "passkey-register",
  "passkey-login-options",
  "passkey-login",
  "passkey-remove",
];
const passkeyCookie = (register: boolean) =>
  `${process.env.NODE_ENV === "production" ? "__Host-" : ""}hvacline-passkey-${register ? "register" : "login"}`;

function passkeyResult(action: string, data: unknown): object {
  const invalid = () =>
    new CustomerBackendError(
      502,
      "Passkey settings could not be read. Please try again.",
    );
  if (typeof data !== "object" || data === null) throw invalid();
  if (
    action === "passkey-config" &&
    "enabled" in data &&
    typeof data.enabled === "boolean"
  )
    return { enabled: data.enabled };
  if (
    action === "passkey-list" &&
    "passkeys" in data &&
    Array.isArray(data.passkeys)
  )
    return {
      passkeys: data.passkeys.map((item: unknown) => {
        if (
          typeof item !== "object" ||
          item === null ||
          !("id" in item) ||
          typeof item.id !== "string" ||
          !("created_at" in item) ||
          typeof item.created_at !== "string" ||
          !("active" in item) ||
          typeof item.active !== "boolean"
        )
          throw invalid();
        return {
          id: item.id,
          created_at: item.created_at,
          active: item.active,
        };
      }),
    };
  if (
    action === "passkey-register" &&
    "registered" in data &&
    data.registered === true
  )
    return { registered: true };
  if (action === "passkey-remove" && "removed" in data && data.removed === true)
    return { removed: true };
  throw invalid();
}

async function handle(request: NextRequest, context: Context) {
  try {
    const { action } = await context.params;
    if (
      (request.method === "GET" &&
        !["me", "mfa-status", "passkey-config", "passkey-list"].includes(
          action,
        )) ||
      (request.method === "POST" &&
        ![
          "signup",
          "login",
          "logout",
          "mfa-setup",
          "mfa-verify",
          "mfa-recover",
          "mfa-cancel",
          ...passkeyActions.filter(
            (item) => !["passkey-config", "passkey-list"].includes(item),
          ),
        ].includes(action))
    )
      throw new CustomerBackendError(404, "Page not found.");
    if (request.method === "POST") requireSameOrigin(request);
    const body =
      request.method === "POST" ? await requestBody(request) : undefined;
    if (action === "logout") {
      const response = await completeCustomerLogout(
        Promise.all([
          customerBackend("auth/logout", request.method, body),
          customerBackend(
            "auth/mfa/cancel",
            "POST",
            "{}",
            undefined,
            "mfa",
          ).catch(() => undefined),
        ]).then(([revocation]) => revocation),
      );
      return response;
    }
    if (action === "mfa-cancel")
      return completeCustomerLogout(
        customerBackend("auth/mfa/cancel", "POST", "{}", undefined, "mfa"),
      );
    const mfa = action.startsWith("mfa-");
    const passkey = passkeyActions.includes(action);
    const ceremony =
      action === "passkey-register" || action === "passkey-login";
    const ceremonyCookie = passkeyCookie(action.startsWith("passkey-register"));
    const ceremonyToken = ceremony
      ? (await cookies()).get(ceremonyCookie)?.value
      : undefined;
    if (
      ceremony &&
      (!ceremonyToken || !/^[A-Za-z0-9_-]{43}$/.test(ceremonyToken))
    )
      throw new CustomerBackendError(
        401,
        "Start passkey sign-in again or use your password.",
      );
    const upstream = await customerBackend(
      passkey
        ? `auth/passkeys/${action.slice(8)}`
        : mfa
          ? `auth/mfa/${action.slice(4)}`
          : `auth/${action}`,
      request.method,
      body,
      undefined,
      mfa ? "mfa" : "session",
      20_000,
      ceremonyToken,
    );
    if (!upstream.ok) return forwardResponse(upstream, await upstream.text());
    const data: unknown = await upstream.json();
    if (passkey && action !== "passkey-login") {
      if (action.endsWith("-options")) {
        if (
          typeof data !== "object" ||
          data === null ||
          !("ceremony_token" in data) ||
          typeof data.ceremony_token !== "string" ||
          !/^[A-Za-z0-9_-]{43}$/.test(data.ceremony_token) ||
          !("expires_in" in data) ||
          data.expires_in !== 300 ||
          !("options" in data) ||
          typeof data.options !== "object" ||
          data.options === null
        )
          throw new CustomerBackendError(
            502,
            "Passkey sign-in could not be started.",
          );
        const response = NextResponse.json(
          { options: data.options },
          { headers: { "Cache-Control": "no-store" } },
        );
        response.cookies.set(ceremonyCookie, data.ceremony_token, {
          httpOnly: true,
          secure: process.env.NODE_ENV === "production",
          sameSite: "strict",
          path: "/",
          maxAge: 300,
        });
        return response;
      }
      return NextResponse.json(passkeyResult(action, data), {
        headers: { "Cache-Control": "no-store" },
      });
    }
    if (action === "me")
      return NextResponse.json(parseCustomer(data), {
        headers: { "Cache-Control": "no-store" },
      });
    if (action === "mfa-status" || action === "mfa-setup") {
      return NextResponse.json(data, {
        headers: { "Cache-Control": "no-store" },
      });
    }
    if (
      action === "signup" ||
      action === "login" ||
      action === "mfa-recover" ||
      action === "passkey-login"
    ) {
      if (
        typeof data !== "object" ||
        data === null ||
        !("mfa_required" in data) ||
        data.mfa_required !== true ||
        !("challenge_token" in data) ||
        typeof data.challenge_token !== "string" ||
        !/^[A-Za-z0-9_-]{32,128}$/.test(data.challenge_token) ||
        !("next_action" in data) ||
        !["enroll", "verify"].includes(String(data.next_action)) ||
        !("expires_in" in data) ||
        typeof data.expires_in !== "number" ||
        !Number.isInteger(data.expires_in) ||
        data.expires_in < 1 ||
        data.expires_in > 600 ||
        "session_token" in data
      ) {
        throw new CustomerBackendError(
          502,
          "Authenticator sign-in could not be started. Try again.",
        );
      }
      const response = NextResponse.json(
        { mfa_required: true, next_action: data.next_action },
        { status: upstream.status, headers: { "Cache-Control": "no-store" } },
      );
      response.cookies.set(CUSTOMER_COOKIE, "", {
        httpOnly: true,
        secure: process.env.NODE_ENV === "production",
        sameSite: "lax",
        path: "/",
        maxAge: 0,
      });
      response.cookies.set(CUSTOMER_MFA_COOKIE, data.challenge_token, {
        httpOnly: true,
        secure: process.env.NODE_ENV === "production",
        sameSite: "strict",
        path: "/",
        maxAge: data.expires_in,
      });
      if (action === "passkey-login")
        response.cookies.set(ceremonyCookie, "", {
          httpOnly: true,
          secure: process.env.NODE_ENV === "production",
          sameSite: "strict",
          path: "/",
          maxAge: 0,
        });
      return response;
    }
    if (
      action !== "mfa-verify" ||
      typeof data !== "object" ||
      data === null ||
      !("mfa_verified" in data) ||
      data.mfa_verified !== true ||
      !("user" in data) ||
      !("session_token" in data) ||
      typeof data.session_token !== "string" ||
      data.session_token.length < 32 ||
      data.session_token.length > 128 ||
      /[^A-Za-z0-9_-]/.test(data.session_token) ||
      !("expires_in" in data) ||
      typeof data.expires_in !== "number" ||
      !Number.isInteger(data.expires_in) ||
      data.expires_in < 1 ||
      data.expires_in > 28800
    )
      throw new CustomerBackendError(
        502,
        "We could not finish signing you in. Please try again.",
      );
    const recoveryCodes =
      "recovery_codes" in data ? data.recovery_codes : undefined;
    if (
      recoveryCodes !== undefined &&
      recoveryCodes !== null &&
      (!Array.isArray(recoveryCodes) ||
        recoveryCodes.length !== 10 ||
        !recoveryCodes.every(
          (item: unknown) =>
            typeof item === "string" &&
            /^[a-f0-9]{8}(-[a-f0-9]{8}){3}$/.test(item),
        ))
    ) {
      throw new CustomerBackendError(
        502,
        "Recovery codes could not be read. Sign in again.",
      );
    }
    const response = NextResponse.json(
      { user: parseCustomer(data.user), recovery_codes: recoveryCodes ?? null },
      { status: upstream.status, headers: { "Cache-Control": "no-store" } },
    );
    response.cookies.set(CUSTOMER_COOKIE, data.session_token, {
      httpOnly: true,
      secure: process.env.NODE_ENV === "production",
      sameSite: "lax",
      path: "/",
      maxAge: data.expires_in,
    });
    response.cookies.set(CUSTOMER_MFA_COOKIE, "", {
      httpOnly: true,
      secure: process.env.NODE_ENV === "production",
      sameSite: "strict",
      path: "/",
      maxAge: 0,
    });
    return response;
  } catch (error) {
    return proxyFailure(error);
  }
}

export const GET = handle;
export const POST = handle;
