"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { apiFetch } from "@/lib/api";
import { authClient } from "@/lib/auth/client";

type Me = { id: string; email: string | null; name: string | null };

// Phase 0 check: the signed-in user, as seen by the browser and as verified by FastAPI.
export default function WorkspacePage() {
  const router = useRouter();
  const { data: session, isPending } = authClient.useSession();
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function checkApi() {
    setError(null);
    try {
      setMe(await apiFetch<Me>("/me"));
    } catch (e) {
      setMe(null);
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  async function signOut() {
    await authClient.signOut();
    router.push("/");
    router.refresh();
  }

  if (isPending) return <main className="p-8 text-muted">Loading…</main>;

  return (
    <main className="mx-auto flex w-full max-w-2xl flex-col gap-6 p-8">
      <header className="flex items-center justify-between">
        <h1 className="text-4xl font-light">
          Mnem<span className="text-accent">o</span>
        </h1>
        <button onClick={signOut} className="rounded-full bg-surface-2 px-4 py-2 text-sm">
          Sign out
        </button>
      </header>

      <section className="rounded-3xl bg-surface p-6">
        <p className="text-sm text-muted">Signed in (browser session)</p>
        <p className="text-2xl">{session?.user.name || session?.user.email}</p>
        <p className="font-mono text-xs text-muted">{session?.user.id}</p>
      </section>

      <section className="flex flex-col gap-3 rounded-3xl bg-surface p-6">
        <p className="text-sm text-muted">FastAPI sees you as</p>
        <button onClick={checkApi} className="self-start rounded-full bg-accent px-5 py-2 font-medium text-accent-ink">
          Call GET /me
        </button>
        {me && <pre className="overflow-x-auto rounded-2xl bg-surface-2 p-4 font-mono text-sm">{JSON.stringify(me, null, 2)}</pre>}
        {error && <p className="text-sm text-red-400">{error}</p>}
      </section>
    </main>
  );
}
