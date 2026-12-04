import { randomBytes } from "node:crypto";
import { NextRequest, NextResponse } from "next/server";
import { CustomerBackendError } from "@/features/customer/server";
import {
  forwardResponse,
  proxyFailure,
  requestBody,
  requireSameOrigin,
} from "@/features/customer/proxy";

export const TRIAL_COOKIE =
  process.env.NODE_ENV === "production"
    ? "__Host-hvacline-google-trial"
    : "hvacline-google-trial";
const TOKEN = /^[A-Za-z0-9_-]{43}$/;
const allowedGet = new Set(["status", "calendars"]);
const allowedPost = new Set([
  "session",
  "authorize",
  "availability",
  "booking",
  "booking/status",
  "disconnect",
  "completed",
]);

async function upstream(
  token: string,
  path: string,
  method: string,
  body?: string,
) {
  const secret = process.env.GOOGLE_TRIAL_PORTAL_SECRET;
  const raw = process.env.NEXT_PUBLIC_API_BASE_URL;
  if (
    !raw ||
    !secret ||
    secret.length < 32 ||
    secret.trim() !== secret ||
    /[\r\n]/.test(secret)
  )
    throw new CustomerBackendError(
      503,
      "The Google Calendar demo is not available yet.",
    );
  const url = new URL(raw);
  if (
    !["http:", "https:"].includes(url.protocol) ||
    url.username ||
    url.password ||
    url.search ||
    url.hash ||
    (process.env.NODE_ENV === "production" && url.protocol !== "https:")
  )
    throw new CustomerBackendError(
      503,
      "The Google Calendar demo is not available yet.",
    );
  return fetch(
    `${url.toString().replace(/\/$/, "")}/api/v1/google-trial/${path}`,
    {
      method,
      body,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(30_000),
      headers: {
        "Content-Type": "application/json",
        "X-Google-Trial-Key": secret,
        "X-Google-Trial-Visitor": token,
      },
    },
  );
}

export async function handleTrial(request: NextRequest, path: string) {
  try {
    const method = request.method;
    if (
      !(
        method === "GET"
          ? allowedGet
          : method === "POST"
            ? allowedPost
            : new Set()
      ).has(path)
    )
      throw new CustomerBackendError(404, "This demo action is unavailable.");
    if (method === "POST") requireSameOrigin(request);
    else if (request.headers.get("sec-fetch-site") === "cross-site")
      throw new CustomerBackendError(
        403,
        "Please use the Google Calendar demo on this website.",
      );
    const existing = request.cookies.get(TRIAL_COOKIE)?.value;
    const token =
      existing && TOKEN.test(existing)
        ? existing
        : method === "POST" && path === "session"
          ? randomBytes(32).toString("base64url")
          : null;
    if (!token)
      throw new CustomerBackendError(
        401,
        "Open the demo to start a private session.",
      );
    let body: string | undefined;
    if (method === "POST") body = await requestBody(request);
    const result = await upstream(token, path, method, body);
    const response = forwardResponse(result, await result.text());
    if (token !== existing && result.ok)
      response.cookies.set(TRIAL_COOKIE, token, {
        httpOnly: true,
        secure: process.env.NODE_ENV === "production",
        sameSite: "lax",
        path: "/",
        maxAge: 1800,
      });
    return response;
  } catch (error) {
    return proxyFailure(error);
  }
}

function callbackPage(
  request: NextRequest,
  outcome: "approved" | "denied" | "failed",
) {
  const nonce = randomBytes(24).toString("base64");
  const origin = JSON.stringify(request.nextUrl.origin).replace(
    /</g,
    "\\u003c",
  );
  const next = `/try-google-calendar?approval=${outcome}`;
  const script = `try{if(window.opener&&!window.opener.closed){window.opener.postMessage({type:"google-trial-approval",outcome:${JSON.stringify(outcome)}},${origin});window.close();}}catch{}setTimeout(function(){window.location.replace(${JSON.stringify(next)});},100);`;
  return new NextResponse(
    `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Return to your Google Calendar demo</title></head><body><p>Returning to your private Google Calendar demo…</p><a href="${next}">Continue to the demo</a><script nonce="${nonce}">${script}</script></body></html>`,
    {
      headers: {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": `default-src 'none'; script-src 'nonce-${nonce}'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'`,
        "X-Content-Type-Options": "nosniff",
      },
    },
  );
}

export async function handleTrialCallback(request: NextRequest) {
  let outcome: "approved" | "denied" | "failed" = "failed";
  try {
    const configured = process.env.GOOGLE_TRIAL_REDIRECT_URI;
    const callback = configured ? new URL(configured) : null;
    if (
      !callback ||
      callback.origin !== request.nextUrl.origin ||
      callback.pathname !== "/api/integrations/google-calendar/callback" ||
      callback.pathname !== request.nextUrl.pathname ||
      callback.search ||
      callback.hash ||
      callback.username ||
      callback.password ||
      !["http:", "https:"].includes(callback.protocol) ||
      (process.env.NODE_ENV === "production" && callback.protocol !== "https:")
    )
      throw new Error("Invalid callback origin");
    const token = request.cookies.get(TRIAL_COOKIE)?.value;
    const state = request.nextUrl.searchParams.get("state");
    const code = request.nextUrl.searchParams.get("code");
    const denied = request.nextUrl.searchParams.has("error");
    if (
      !token ||
      !TOKEN.test(token) ||
      !state ||
      !TOKEN.test(state) ||
      (!denied && (!code || code.length > 4096))
    )
      throw new Error("Invalid callback");
    const result = await upstream(
      token,
      "callback",
      "POST",
      JSON.stringify({ state, code: denied ? null : code, denied }),
    );
    if (result.ok) outcome = denied ? "denied" : "approved";
    await result.body?.cancel();
  } catch {
    outcome = "failed";
  }
  return callbackPage(request, outcome);
}
