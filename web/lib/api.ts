"use client";

import { authClient } from "@/lib/auth/client";

// Trailing slashes are stripped so "https://host/" + "/me" can't become "https://host//me" (a 404).
const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/+$/, "");

/** Short-lived Neon Auth JWT for calling the FastAPI backend. */
async function getApiToken(): Promise<string | null> {
  // The Neon Auth SDK puts the JWT from the `set-auth-jwt` header on session.token.
  const { data } = await authClient.getSession();
  if (data?.session?.token) return data.session.token;
  // Fallback: Better Auth's JWT plugin endpoint.
  const res = await authClient.$fetch<{ token: string }>("/token", { method: "GET" });
  return res.data?.token ?? null;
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
