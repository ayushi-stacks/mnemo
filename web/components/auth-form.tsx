"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { authClient } from "@/lib/auth/client";

/** Email + password sign-in / sign-up form backed by Neon Auth. */
export function AuthForm({ mode }: { mode: "sign-in" | "sign-up" }) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const isSignUp = mode === "sign-up";

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setPending(true);
    setError(null);
    const form = new FormData(e.currentTarget);
    const email = String(form.get("email"));
    const password = String(form.get("password"));
    try {
      // The Neon Auth SDK can either return { error } or throw on HTTP errors (e.g. 403 Invalid origin).
      const { error } = isSignUp
        ? await authClient.signUp.email({ email, password, name: String(form.get("name") || email) })
        : await authClient.signIn.email({ email, password });
      if (error) return setError(error.message ?? "Something went wrong");
      router.push("/workspace");
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setPending(false);
    }
  }

  const input = "w-full rounded-2xl bg-surface-2 px-4 py-3 outline-none focus:ring-2 focus:ring-accent";
  return (
    <form onSubmit={onSubmit} className="flex w-full max-w-sm flex-col gap-3 rounded-3xl bg-surface p-8">
      <h1 className="mb-2 text-3xl font-light">{isSignUp ? "Create account" : "Sign in"}</h1>
      {isSignUp && <input name="name" placeholder="Name" className={input} />}
      <input name="email" type="email" required placeholder="Email" className={input} />
      <input name="password" type="password" required minLength={8} placeholder="Password" className={input} />
      {error && <p className="text-sm text-red-400">{error}</p>}
      <button disabled={pending} className="mt-2 rounded-full bg-accent py-3 font-medium text-accent-ink disabled:opacity-60">
        {pending ? "…" : isSignUp ? "Create account" : "Sign in"}
      </button>
      <Link href={isSignUp ? "/auth/sign-in" : "/auth/sign-up"} className="text-center text-sm text-muted">
        {isSignUp ? "Have an account? Sign in" : "New here? Create an account"}
      </Link>
    </form>
  );
}
