"use client";

import { authClient } from "@/lib/auth/client";

// Trailing slashes are stripped so "https://host/" + "/me" can't become "https://host//me" (a 404).
const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/+$/, "");

const isJwt = (t: unknown): t is string => typeof t === "string" && t.split(".").length === 3;

/** A failed API call. The message is a sentence for the user; status is missing when nothing answered. */
export class ApiError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message);
  }
}

export const toApiError = (e: unknown) => (e instanceof ApiError ? e : new ApiError("Something went wrong. Try again."));

/** Short-lived Neon Auth JWT for calling the FastAPI backend. */
async function getApiToken(): Promise<string | null> {
  // Better Auth's JWT plugin endpoint (GET /api/auth/token) issues a signed EdDSA JWT for the session.
  // The SDK throws on HTTP errors rather than returning { error }, so catch it or the fallback never runs.
  let failure: { status?: number } | null = null;
  const onError = (e: { status?: number }) => {
    failure = e;
    return null;
  };
  // X-Force-Fetch skips the SDK's session cache. Without it the SDK answers /token with a cached session that has
  // no JWT in it, so for a minute after each session check a signed-in user looked signed out.
  const res = await authClient
    .$fetch<{ token: string }>("/token", { method: "GET", headers: { "X-Force-Fetch": "true" } })
    .catch(onError);
  if (isJwt(res?.data?.token)) return res.data.token;
  // Fallback: the SDK copies a `set-auth-jwt` header onto session.token, but a cached
  // session holds the opaque session id there instead, so only use it if it's a JWT.
  const session = await authClient.getSession().catch(onError);
  if (isJwt(session?.data?.session?.token)) return session.data.session.token;
  // 401 means signed out; anything else is an outage and must not be reported as "sign in again".
  if (failure && (failure as { status?: number }).status !== 401) throw new ApiError("Can't reach sign-in right now. Try again.");
  return null;
}

/** The user id a JWT was issued to. */
const userOf = (jwt: string): string => JSON.parse(atob(jwt.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))).sub;

let pageUser: string | undefined; // whose page this is: set by its first API call, gone with the next full page load

/** fetch() against the FastAPI backend with the signed-in user's JWT attached. Anything but a success throws an ApiError. */
async function call(path: string, init: RequestInit): Promise<Response> {
  const token = await getApiToken();
  if (!token) throw new ApiError("Your session has expired.", 401);
  // Someone else may have signed in from another tab. The token is theirs then, so what was typed on this page would
  // be saved in their memory, and their memory shown here. Start over as them instead.
  pageUser ??= userOf(token);
  if (pageUser !== userOf(token)) {
    window.location.reload();
    throw new ApiError("Someone else signed in from another tab. Reloading…");
  }
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    cache: "no-store",
    headers: { ...init.headers, Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
  }).catch(() => {
    throw new ApiError("Can't reach Mnemo right now. Check your connection and try again.");
  });
  if (!res.ok) {
    // FastAPI puts its message in "detail": a sentence, or a list of problems when the input was invalid.
    const detail = (await res.json().catch(() => null))?.detail;
    const message = Array.isArray(detail) ? detail.map((d) => d.msg).join(". ") : detail;
    throw new ApiError(message || "Something went wrong. Try again.", res.status);
  }
  return res;
}

/** A call that answers with JSON. */
export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  return (await call(path, init)).json() as Promise<T>;
}

const END = "\x04"; // the same as in api/app/chat.py

/** A POST that answers with text bit by bit. onText gets all the text so far. Throws if the answer isn't complete. */
export async function apiStream(path: string, body: unknown, signal: AbortSignal, onText: (text: string) => void) {
  const res = await call(path, { method: "POST", body: JSON.stringify(body), signal });
  const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
  let all = "";
  try {
    for (let part = await reader.read(); !part.done; part = await reader.read()) {
      all += part.value;
      onText(all.split(END)[0]);
    }
  } catch {
    // The connection broke. Then there is no END either, which is what the next lines look for.
  }
  // A finished answer ends with END, followed by what was wrong with it, if anything was.
  const problem = all.split(END)[1];
  if (problem !== "") throw new ApiError(problem ?? "This answer was cut off. Try again.");
}
