"use client";

import { authClient } from "@/lib/auth/client";

// Trailing slashes are stripped so "https://host/" + "/me" can't become "https://host//me" (a 404).
const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/+$/, "");

const isJwt = (t: unknown): t is string => typeof t === "string" && t.split(".").length === 3;

/** Short-lived Neon Auth JWT for calling the FastAPI backend. */
async function getApiToken(): Promise<string | null> {
  // Better Auth's JWT plugin endpoint (GET /api/auth/token) issues a signed EdDSA JWT for the session.
  const res = await authClient.$fetch<{ token: string }>("/token", { method: "GET" });
  if (isJwt(res.data?.token)) return res.data.token;
  // Fallback: the SDK copies a `set-auth-jwt` header onto session.token, but a cached
  // session holds the opaque session id there instead, so only use it if it's a JWT.
  const { data } = await authClient.getSession();
  return isJwt(data?.session?.token) ? data.session.token : null;
}

/** fetch() against the FastAPI backend with the signed-in user's JWT attached. */
export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = await getApiToken();
  if (!token) throw new Error("Not signed in");
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { ...init.headers, Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
  });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json() as Promise<T>;
}
