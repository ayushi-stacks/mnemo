"use client";

import { useState, type FormEvent } from "react";

import { ApiError, apiFetch, toApiError } from "@/lib/api";

export type Kind = "stack" | "attempt" | "blocker";
/** One memory. Or a note, with its string id, that Geniffy folded into another memory. */
type Note = { id: number | string; text: string; learned_at: string | null };
/** A saved note or chat that is not a memory: not learned yet (reading, waiting), or it won't be (failed, or learned nothing). */
export type Pending = { kind: Kind | "chat"; text: string; status: string };
/** GET /memory/session */
export type MemorySession = {
  enabled: boolean;
  returning: boolean;
  stack: Note[];
  attempts: Note[];
  blockers: Note[];
  pending: Pending[];
  /** The newest learned blocker, in the user's own words. */
  stuck_on: string | null;
};

export const GROUPS = [
  { kind: "stack", list: "stack", title: "Your stack" },
  { kind: "attempt", list: "attempts", title: "What you tried" },
  { kind: "blocker", list: "blockers", title: "Open blockers" },
] as const;

const STATUS: Record<string, string> = {
  waiting: "Saved. Memory is full for this month, so this is learned later.",
  failed: "Couldn't be learned. Try saving it in other words.",
  learned: "Nothing new was learned from this. Try a full sentence.",
};

export function PendingStatus({ status }: { status: string }) {
  return (
    <span className={`block text-xs ${status === "reading" || status === "waiting" ? "text-accent" : "text-red-400"}`}>
      {STATUS[status] ?? "Learning…"}
    </span>
  );
}

/** What went wrong, with the way out when the session is over. */
export function ErrorMessage({ error }: { error: ApiError }) {
  return (
    <p role="alert" className="text-sm text-red-400">
      {error.message}{" "}
      {error.status === 401 && <a href="/auth/sign-in" className="text-foreground underline">Sign in again</a>}
    </p>
  );
}

/** What Mnemo remembers, in three lists, and the form that adds to them. */
export function MemoryPanel({ memory, onSaved, onOff }: {
  memory: MemorySession;
  onSaved: (note: Pending) => void;
  onOff: () => void;
}) {
  return (
    <>
      {GROUPS.map(({ kind, list, title }) => {
        const pending = memory.pending.filter((p) => p.kind === kind);
        return (
          <section key={kind} className="flex flex-col gap-2">
            <h3 className="text-sm text-muted">{title}</h3>
            {pending.length + memory[list].length === 0 && <p className="text-sm">Nothing yet.</p>}
            <ul className="flex max-h-80 flex-col gap-2 overflow-y-auto">
              {pending.map((p, i) => (
                <li key={`pending-${i}`} className="rounded-2xl border border-dashed border-border px-4 py-3 break-words">
                  {p.text}
                  <PendingStatus status={p.status} />
                </li>
              ))}
              {memory[list].map((n) => (
                <li key={n.id} className="rounded-2xl bg-surface-2 px-4 py-3 break-words">
                  {n.text}
                  {n.learned_at && (
                    <time dateTime={n.learned_at} className="block text-xs text-muted">
                      {new Date(n.learned_at).toLocaleDateString()}
                    </time>
                  )}
                </li>
              ))}
            </ul>
          </section>
        );
      })}
      <NoteForm onSaved={onSaved} onOff={onOff} />
    </>
  );
}

function NoteForm({ onSaved, onOff }: { onSaved: (note: Pending) => void; onOff: () => void }) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const box = e.currentTarget.elements.namedItem("text") as HTMLTextAreaElement;
    const text = box.value.trim();
    if (!text) return setError(new ApiError("Write a note first."));
    setSaving(true);
    setError(null);
    try {
      onSaved(await apiFetch<Pending>("/memory/notes", { method: "POST", body: JSON.stringify({ kind: form.get("kind"), text }) }));
      box.value = ""; // only now: a note that failed to save stays in the box
      box.focus();
    } catch (err) {
      const failure = toApiError(err);
      setError(failure);
      if (failure.status === 409) onOff();
    } finally {
      setSaving(false);
    }
  }

  const input = "w-full rounded-2xl bg-surface-2 px-4 py-3 outline-none focus:ring-2 focus:ring-accent";
  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-3 border-t border-border pt-5">
      <label className="flex flex-col gap-1 text-sm text-muted">
        Add a note about
        <select name="kind" className={`${input} text-base text-foreground`}>
          <option value="stack">my stack</option>
          <option value="attempt">something I tried</option>
          <option value="blocker">where I&apos;m stuck</option>
        </select>
      </label>
      <label className="flex flex-col gap-1 text-sm text-muted">
        Note
        <textarea
          name="text"
          required
          maxLength={1000}
          rows={3}
          readOnly={saving}
          placeholder="I'm building a FastAPI app on Neon with psycopg 3."
          className={`${input} text-base text-foreground`}
        />
      </label>
      {error && <ErrorMessage error={error} />}
      <button disabled={saving} className="self-start rounded-full bg-accent px-5 py-2 font-medium text-accent-ink disabled:opacity-60">
        {saving ? "Saving…" : "Save note"}
      </button>
    </form>
  );
}
