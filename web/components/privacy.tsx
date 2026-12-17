"use client";

import { useEffect, useRef, useState } from "react";

import { DialogButton } from "@/components/dialog-button";
import { ErrorMessage } from "@/components/memory-panel";
import { type ApiError, apiFetch, toApiError } from "@/lib/api";

const pill = "rounded-full bg-surface-2 px-5 py-2 disabled:opacity-60";
const choice = "rounded-full border border-accent px-3 py-2 disabled:opacity-60"; // both look the same, on purpose

/** Shown while memory is off, so before anything is saved: what turning it on means, and two equal choices. */
export function ConsentNote({ forgotten, turningOn, onTurnOn }: {
  forgotten: boolean; // the user just pressed "Forget me"
  turningOn: boolean;
  onTurnOn: () => void;
}) {
  const [declined, setDeclined] = useState(false);
  const top = useRef<HTMLDivElement>(null);

  // The button that was pressed is gone, so the focus moves to what came in its place.
  useEffect(() => {
    if (forgotten) top.current?.focus();
  }, [forgotten]);
  function decline(value: boolean) {
    setDeclined(value);
    top.current?.focus();
  }

  return (
    <div ref={top} tabIndex={-1} className="flex flex-col gap-4 outline-none">
      {forgotten && <p className="text-accent">Done. Everything Mnemo remembered about you is deleted, and memory is off. You still have your account.</p>}
      {declined ? (
        <>
          <p className="text-muted">Memory is off, so nothing is saved. The chat works without it.</p>
          <button onClick={() => decline(false)} className={`self-start ${pill}`}>About memory</button>
        </>
      ) : (
        <>
          <h3 className="text-lg">Should Mnemo remember you?</h3>
          <p className="text-muted">
            Memory is off. Nothing is saved until you turn it on, and the chat works fully without it.
          </p>
          <dl className="flex flex-col gap-3 text-sm [&_dd]:text-muted">
            <div>
              <dt>What is saved</dt>
              <dd>
                The notes you add about your stack, what you tried and where you are stuck. Also what you write in the chat
                from then on, with the answers.
              </dd>
            </div>
            <div>
              <dt>Where</dt>
              <dd>
                Geniffy, a memory service, stores all of it under a random ID and learns short facts from it. Our own database,
                at Neon, only links that ID to your account, with the date you turned memory on.
              </dd>
            </div>
            <div>
              <dt>What for</dt>
              <dd>
                Answers that fit your stack and skip what already failed. Claude, by Anthropic, writes the answers. It gets your
                chat either way, and with memory on also what Mnemo remembers that can help.
              </dd>
            </div>
            <div>
              <dt>What to leave out</dt>
              <dd>Don&apos;t paste passwords, API keys or connection strings, in notes or in the chat.</dd>
            </div>
            <div>
              <dt>Your control</dt>
              <dd>At any time, see, correct or delete the facts Geniffy learned, or have everything forgotten.</dd>
            </div>
          </dl>
          <div className="grid grid-cols-2 gap-3">
            <button onClick={onTurnOn} disabled={turningOn} className={choice}>{turningOn ? "Turning on…" : "Turn on memory"}</button>
            <button onClick={() => decline(true)} disabled={turningOn} className={choice}>Continue without it</button>
          </div>
        </>
      )}
    </div>
  );
}

/** "Forget me", with the question whether the user is sure. onForgotten runs only once the API confirmed it. */
export function ForgetMe({ onForgotten }: { onForgotten: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function forget() {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await apiFetch("/memory", { method: "DELETE" });
      onForgotten();
    } catch (e) {
      setError(toApiError(e));
    } finally {
      setBusy(false);
    }
  }

  const label = busy ? "Forgetting…" : "Forget me";
  const failure = error && (
    <div className="text-sm">
      <ErrorMessage error={error} />
      <p className="text-muted">Your memory may not be deleted yet.</p>
    </div>
  );
  return (
    <>
      <DialogButton label={label} title="Forget everything about you?" className="self-start text-sm text-red-400 underline">
        <div className="flex flex-col gap-4">
          <p>This can&apos;t be undone. It deletes:</p>
          <ul className="list-disc pl-6">
            <li>every note you saved,</li>
            <li>every chat that was saved, and the one on this page,</li>
            <li>everything Mnemo learned from them,</li>
            <li>the link between your account and that memory.</li>
          </ul>
          <p>
            Memory is off after that. Your sign-in account stays, with your name and email, and you can turn memory on again with
            nothing in it.
          </p>
          {failure}
          <form method="dialog" className="flex flex-wrap gap-3">
            <button disabled={busy} className={pill}>Cancel</button>
            {/* aria-disabled, because "disabled" would take the focus away from it. */}
            <button type="button" onClick={forget} aria-disabled={busy} className="rounded-full bg-red-400 px-5 py-2 font-medium text-accent-ink aria-disabled:opacity-60">
              {label}
            </button>
          </form>
        </div>
      </DialogButton>
      {failure /* here too: the dialog may have been closed before the answer came */}
    </>
  );
}
