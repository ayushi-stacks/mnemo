"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { Chat } from "@/components/chat";
import { DialogButton } from "@/components/dialog-button";
import { ErrorMessage, MemoryPanel, type MemorySession, type Pending } from "@/components/memory-panel";
import { MemoryView } from "@/components/memory-view";
import { ConsentNote, ForgetMe } from "@/components/privacy";
import { ApiError, apiFetch, toApiError } from "@/lib/api";
import { authClient } from "@/lib/auth/client";

const POLL_MS = 4_000;
const POLL_FOR_MS = 120_000;
const MEMORY_OFF: MemorySession = { enabled: false, returning: false, stack: [], attempts: [], blockers: [], pending: [], stuck_on: null };

export default function WorkspacePage() {
  const { data: session, isPending, error: sessionError, refetch } = authClient.useSession();
  const [signedOut, setSignedOut] = useState(false);
  const [signOutFailed, setSignOutFailed] = useState(false);

  async function signOut() {
    setSignOutFailed(false);
    try {
      const { error } = await authClient.signOut();
      if (error) throw error;
      // Next keeps this page's state alive across client navigations, and the browser's Back button can bring the
      // whole page back. So take the user's data off it, then leave with a full page load.
      setSignedOut(true);
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- see above
      window.location.assign("/");
    } catch {
      setSignOutFailed(true);
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 p-6 sm:p-8">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-4xl font-light">
          Mnem<span className="text-accent">o</span>
        </h1>
        {signOutFailed && <p role="alert" className="text-sm text-red-400">Couldn&apos;t sign you out. Try again.</p>}
        <button onClick={signOut} className="rounded-full bg-surface-2 px-4 py-2 text-sm">
          Sign out
        </button>
      </header>
      {isPending || signedOut ? (
        <p role="status" className="text-muted">{signedOut ? "You are signed out." : "Loading…"}</p>
      ) : sessionError && !session ? (
        // Not the workspace yet: it would start over, chat included, once the session does load (see the key).
        <p role="alert" className="text-sm text-red-400">
          Can&apos;t reach sign-in right now.{" "}
          <button onClick={() => refetch()} className="text-foreground underline">Try again</button>
        </p>
      ) : (
        // The key drops everything below when the session turns out to be another user's.
        <Workspace key={session?.user.id} name={session?.user.name || session?.user.email} />
      )}
    </main>
  );
}

/** One user's workspace: the main column, and their memory next to it. */
function Workspace({ name }: { name?: string }) {
  const [memory, setMemory] = useState<MemorySession | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [turningOn, setTurningOn] = useState(false);
  const [gaveUp, setGaveUp] = useState(false);
  const [forgets, setForgets] = useState(0); // how often "Forget me" was used
  // Requests are numbered, so a slow old answer never replaces a newer one.
  const started = useRef(0);
  const applied = useRef(0);

  const load = useCallback(() => {
    const id = ++started.current;
    return apiFetch<MemorySession>("/memory/session").catch(toApiError).then((result) => {
      if (id < applied.current) return;
      applied.current = id;
      if (result instanceof ApiError) return setError(result);
      setError(null);
      // "returning" is about how this visit began, so saving a first note doesn't turn it into "Welcome back".
      setMemory((prev) => ({ ...result, returning: prev?.enabled ? prev.returning : result.returning }));
    });
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Geniffy learns in the background, so check on it while a note is pending, for a couple of minutes at most.
  // The count restarts the clock when a note is added or learned.
  const learning = memory?.pending.filter((p) => p.status === "reading").length ?? 0;
  useEffect(() => {
    if (!learning || gaveUp) return;
    const stopAt = Date.now() + POLL_FOR_MS;
    let stopped = false;
    let timer = setTimeout(check, POLL_MS);
    async function check() {
      await load();
      if (stopped) return;
      if (Date.now() < stopAt) timer = setTimeout(check, POLL_MS);
      else setGaveUp(true);
    }
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [learning, gaveUp, load]);

  const retry = useCallback(() => {
    setError(null);
    setMemory(null);
    load();
  }, [load]);

  async function turnOn() {
    setTurningOn(true);
    try {
      await apiFetch("/memory/consent", { method: "POST" });
      retry();
    } catch (e) {
      setError(toApiError(e));
    } finally {
      setTurningOn(false);
    }
  }

  function onSaved(note: Pending) {
    applied.current = ++started.current; // an answer still on its way was read before this note was saved
    setMemory((m) => m && { ...m, pending: [note, ...m.pending] });
    setGaveUp(false);
  }

  /** The memory or note with this id was corrected or deleted, so it goes at once: reading the lists again could fail. */
  function onChanged(id?: number | string) {
    applied.current = ++started.current; // an answer still on its way was read before that
    const rest = (notes: MemorySession["stack"]) => notes.filter((n) => n.id !== id);
    setMemory((m) => {
      if (!m) return m;
      const blockers = rest(m.blockers);
      const stuck_on = blockers.length < m.blockers.length ? null : m.stuck_on; // it may be the one that went
      return { ...m, stack: rest(m.stack), attempts: rest(m.attempts), blockers, stuck_on };
    });
    setGaveUp(false);
    load();
  }

  /** The API confirmed that all is forgotten, so nothing of it may stay on the page either. */
  function onForgotten() {
    applied.current = ++started.current; // an answer still on its way was read before that
    setMemory(MEMORY_OFF);
    setError(null);
    setForgets((n) => n + 1); // the key that makes the chat start over
  }

  // A note that is still being learned counts too: it is the newest, and learning can take longer than coming back does.
  const blocker =
    memory?.pending.find((p) => p.kind === "blocker" && (p.status === "reading" || p.status === "waiting"))?.text ??
    memory?.stuck_on;
  const hello = name ? `, ${name}` : "";
  return (
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_24rem]">
      <div className="flex min-w-0 flex-col gap-6">
        <section className="flex flex-col gap-2 rounded-3xl bg-surface p-6">
          <h2 className="text-2xl font-light break-words">
            {memory?.returning ? `Welcome back${hello}.` : `Hi${hello}.`}
          </h2>
          {memory && (
            <p className="text-muted">
              {memory.returning
                ? "Mnemo remembers what you told it, so you can continue where you left off."
                : memory.enabled
                  ? "Tell Mnemo what you are building with, what you tried and where you got stuck. It will be here when you come back."
                  : "Ask how to connect your app to Neon. Tell Mnemo what you are building with, and the answers fit better."}
            </p>
          )}
        </section>
        <Chat key={forgets} blocker={(memory?.returning && blocker) || undefined} onAnswered={load} />
      </div>

      <aside aria-labelledby="memory-title" className="flex min-w-0 flex-col gap-5 rounded-3xl bg-surface p-6">
        <h2 id="memory-title" className="text-xl">Your memory</h2>
        {!memory && !error && <p role="status" className="text-muted">Loading your memory…</p>}

        {memory && !memory.enabled && (
          <ConsentNote forgotten={forgets > 0} turningOn={turningOn} onTurnOn={turnOn} />
        )}

        {error && <ErrorMessage error={error} />}
        {error && (
          <button onClick={memory ? load : retry} className="self-start rounded-full bg-surface-2 px-4 py-2 text-sm">
            {memory ? "Reload memory" : "Try again"}
          </button>
        )}

        {memory?.enabled && (
          <>
            <p role="status" className="text-sm text-muted">
              {!learning ? "Memory is on. Your chats are remembered too." : gaveUp ? "Still learning. This is taking longer than usual." : "Learning your latest notes…"}
            </p>
            {learning > 0 && gaveUp && (
              <button onClick={() => setGaveUp(false)} className="self-start rounded-full bg-surface-2 px-4 py-2 text-sm">
                Check again
              </button>
            )}
            <DialogButton
              label="What do you remember about me?"
              title="What Mnemo remembers about you"
              className="self-start rounded-full bg-surface-2 px-4 py-2 text-sm"
            >
              <MemoryView onChanged={onChanged} onFailed={setError} onOff={retry} />
            </DialogButton>
            <MemoryPanel memory={memory} onSaved={onSaved} onOff={retry} />
            <ForgetMe onForgotten={onForgotten} />
          </>
        )}
      </aside>
    </div>
  );
}
