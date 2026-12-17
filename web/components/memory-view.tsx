"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";

import { ErrorMessage, GROUPS, type Kind, type Pending, PendingStatus } from "@/components/memory-panel";
import { ApiError, apiFetch, toApiError } from "@/lib/api";

type Remembered = {
  id: number;
  text: string;
  kind: Kind | null;
  learned_at: string | null;
  source: { title: string; from: "note" | "chat" };
};
/** GET /memory. A pending item has no id when it is a correction that was made just now. */
type Everything = { enabled: boolean; memories: Remembered[]; pending: (Pending & { id?: string })[]; truncated: boolean };

const POLL_MS = 4_000;
const pill = "rounded-full bg-surface-2 px-4 py-2 text-sm disabled:opacity-60";

/** "What do you remember about me?": everything there is, each with where it came from, to correct or delete. */
export function MemoryView({ onChanged, onFailed, onOff }: {
  onChanged: (id?: number | string) => void; // the memory or note that was corrected or deleted
  onFailed: (error: ApiError) => void; // for the page behind this, which is all there is once this is closed
  onOff: () => void;
}) {
  const [data, setData] = useState<Everything | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [said, setSaid] = useState("");
  const status = useRef<HTMLParagraphElement>(null);
  const asked = useRef(0);

  const load = useCallback(() => {
    const id = ++asked.current;
    return apiFetch<Everything>("/memory").catch(toApiError).then((result) => {
      if (id !== asked.current) return; // the user changed something since, so this is how it was before
      if (result instanceof ApiError) return setError(result);
      if (!result.enabled) return onOff(); // "Forget me" was pressed in another tab
      setError(null);
      setData(result);
    });
  }, [onOff]);

  useEffect(() => {
    load();
  }, [load]);

  // Geniffy learns in the background, so look again for as long as this is open and something is being learned.
  const learning = data?.pending.some((p) => p.status === "reading") ?? false;
  useEffect(() => {
    if (!learning) return;
    const timer = setTimeout(load, POLL_MS);
    return () => clearTimeout(timer);
  }, [data, learning, load]);

  function changed(message: string, change: (before: Everything) => Partial<Everything>, id?: number | string) {
    asked.current++;
    setData((d) => d && { ...d, ...change(d) });
    setSaid(message);
    status.current?.focus(); // the button that was pressed goes away with its item
    onChanged(id);
  }

  const failed = (e: ApiError) => (e.status === 409 ? onOff() : onFailed(e));

  const empty = data && data.memories.length + data.pending.length === 0;
  return (
    <div className="flex flex-col gap-4">
      <p className="text-muted">
        These are the facts Geniffy remembers about you, newest first. It also keeps your notes and saved chats themselves,
        and may sum them up in ways that are not listed here. Deleting the last fact from a note or chat deletes that too, and
        &ldquo;Forget me&rdquo; deletes everything.
      </p>
      <p ref={status} tabIndex={-1} role="status" className="text-sm text-accent outline-none">
        {!data && !error ? "Loading…" : `${said}${learning ? " Mnemo is still learning what is marked so below." : ""}`}
      </p>
      {error && <ErrorMessage error={error} />}
      {error && <button onClick={load} className={`self-start ${pill}`}>Try again</button>}
      {empty && <p>No memories yet. Add a note, or ask something in the chat.</p>}
      <ul className="flex flex-col gap-3">
        {data?.pending.map((p, i) => (
          <Item
            key={p.id ?? `new-${i}`}
            text={p.text}
            deletes={p.id && `/memory/sources/${encodeURIComponent(p.id)}`}
            deleteLabel={p.kind === "chat" ? "Delete this chat" : "Delete"}
            onDeleted={() => {
              changed("Deleted.", (d) => ({ pending: d.pending.filter((x) => x.id !== p.id) }), p.id);
              load(); // what was learned from the same chat went with it
            }}
            onFailed={failed}
          >
            {p.kind === "chat" && "From a chat. "}
            {p.status === "merged" ? (
              <>{GROUPS.find((g) => g.kind === p.kind)?.title}. Your note. Geniffy merged what it says into another memory, so delete both to forget it.</>
            ) : (
              <PendingStatus status={p.status} />
            )}
          </Item>
        ))}
        {data?.memories.map((m) => (
          <Item
            key={m.id}
            text={m.text}
            corrects={`/memory/${m.id}`}
            deletes={`/memory/${m.id}`}
            onCorrected={(p) =>
              changed("Corrected.", (d) => ({ memories: d.memories.filter((x) => x.id !== m.id), pending: [p, ...d.pending] }), m.id)
            }
            onDeleted={() => changed("Deleted.", (d) => ({ memories: d.memories.filter((x) => x.id !== m.id) }), m.id)}
            onFailed={failed}
          >
            {m.kind && `${GROUPS.find((g) => g.kind === m.kind)!.title}. `}
            From {m.source.from === "note" ? "your note" : "a chat"}
            {m.source.title && m.source.title !== m.text && <> “{m.source.title}”</>}
            {m.learned_at && (
              <>, <time dateTime={m.learned_at}>{new Date(m.learned_at).toLocaleDateString(undefined, { dateStyle: "medium" })}</time></>
            )}
          </Item>
        ))}
      </ul>
      {data?.truncated && (
        <p className="text-sm text-muted">There is more than fits here: these are the newest. &ldquo;Forget me&rdquo; deletes the older ones too.</p>
      )}
      <form method="dialog" className="sticky bottom-0 self-end">
        <button className="rounded-full bg-accent px-5 py-2 font-medium text-accent-ink">Close</button>
      </form>
    </div>
  );
}

/** One memory, or one pending note or chat. `corrects` and `deletes` are the API paths that do so, if it can be done. */
function Item({ text, corrects, deletes, deleteLabel = "Delete", onCorrected, onDeleted, onFailed, children }: {
  text: string;
  corrects?: string;
  deletes?: string;
  deleteLabel?: string;
  onCorrected?: (pending: Pending) => void;
  onDeleted: () => void;
  onFailed: (error: ApiError) => void;
  children: ReactNode;
}) {
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const item = useRef<HTMLLIElement>(null);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      const failure = toApiError(e);
      setError(failure);
      item.current?.focus(); // the button that was pressed lost it while it was disabled
      onFailed(failure);
    } finally {
      setBusy(false);
    }
  }

  const remove = () =>
    run(async () => {
      await apiFetch(deletes!, { method: "DELETE" }).catch((e) => {
        if (toApiError(e).status !== 404) throw e; // 404: it is gone already
      });
      onDeleted();
    });

  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const right = String(new FormData(e.currentTarget).get("text")).trim();
    if (!right || right === text) return close();
    run(async () => onCorrected!(await apiFetch<Pending>(corrects!, { method: "PATCH", body: JSON.stringify({ text: right }) })));
  }

  function close() {
    setEditing(false);
    setError(null);
    item.current?.focus();
  }

  return (
    <li ref={item} tabIndex={-1} className="flex flex-col gap-2 rounded-2xl bg-surface-2 px-4 py-3 break-words outline-none">
      {editing ? (
        <form onSubmit={save} className="flex flex-col gap-3">
          <label className="flex flex-col gap-1 text-sm text-muted">
            What is right?
            <textarea
              name="text"
              required
              autoFocus
              maxLength={1000}
              rows={3}
              defaultValue={text}
              readOnly={busy}
              className="w-full rounded-2xl bg-surface px-4 py-3 text-base text-foreground outline-none focus:ring-2 focus:ring-accent"
            />
          </label>
          <div className="flex gap-3">
            <button disabled={busy} className="rounded-full bg-accent px-4 py-2 text-sm font-medium text-accent-ink disabled:opacity-60">
              {busy ? "Saving…" : "Save"}
            </button>
            <button type="button" onClick={close} disabled={busy} className="rounded-full bg-surface px-4 py-2 text-sm disabled:opacity-60">
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <>
          <p>{text}</p>
          <div className="text-xs text-muted">{children}</div>
          <div className="flex gap-4 text-sm empty:hidden">
            {corrects && <button onClick={() => setEditing(true)} disabled={busy} aria-label={`Correct: ${text}`} className="underline disabled:opacity-60">Correct</button>}
            {deletes && (
              <button onClick={remove} disabled={busy} aria-label={`${deleteLabel}: ${text}`} className="underline disabled:opacity-60">
                {busy ? "Deleting…" : deleteLabel}
              </button>
            )}
          </div>
        </>
      )}
      {error && <ErrorMessage error={error} />}
    </li>
  );
}
