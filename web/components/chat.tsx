"use client";

import { memo, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import Markdown from "react-markdown";

import { ErrorMessage } from "@/components/memory-panel";
import { ApiError, apiStream, toApiError } from "@/lib/api";

/** One question with its answer, which is incomplete while streaming, when stopped, and when there is an error. */
type Turn = { question: string; answer: string; state: "streaming" | "done" | "stopped"; error?: ApiError };

const STARTERS = [
  "Should I use the pooled or the direct connection string?",
  "How do I connect a Next.js app to Neon?",
  "Why does the first query after a quiet hour time out?",
];

/** The docs assistant. `blocker` is what a returning user was stuck on, to offer going on from there. */
export function Chat({ blocker, onAnswered }: { blocker?: string; onAnswered: () => void }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const chatId = useRef<string>(undefined); // one memory per chat in Geniffy
  const running = useRef<AbortController>(undefined);
  const scroller = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);
  const box = useRef<HTMLTextAreaElement>(null);
  const last = turns.at(-1);
  const streaming = last?.state === "streaming";

  // Nobody reads the answer once this is gone (another user, or another page).
  useEffect(() => () => running.current?.abort(), []);

  // Keep the newest words in view, unless the user scrolled up to read something.
  useEffect(() => {
    if (atBottom.current) scroller.current?.scrollTo({ top: scroller.current.scrollHeight });
  }, [turns]);

  async function ask(question: string, before: Turn[]) {
    const controller = new AbortController();
    const change = (to: Partial<Turn>) => setTurns((all) => [...all.slice(0, -1), { ...all[all.length - 1], ...to }]);
    const update = (to: Partial<Turn>) => controller.signal.aborted || change(to); // what arrives after Stop is too late
    controller.signal.addEventListener("abort", () => change({ state: "stopped" })); // at once, whatever is still loading
    running.current = controller;
    chatId.current ??= crypto.randomUUID();
    atBottom.current = true;
    setTurns([...before, { question, answer: "", state: "streaming" }]);
    box.current?.focus(); // the button that was clicked may be gone now
    const messages = before
      .filter((t) => t.answer)
      .slice(-19) // the API takes 40 messages
      .flatMap((t) => [{ role: "user", content: t.question }, { role: "assistant", content: t.answer }]);
    try {
      await apiStream(
        "/chat",
        { chat_id: chatId.current, messages: [...messages, { role: "user", content: question }] },
        controller.signal,
        (answer) => update({ answer }),
      );
      update({ state: "done" });
      onAnswered();
    } catch (e) {
      update({ state: "done", error: toApiError(e) });
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    const question = box.current!.value.trim();
    if (!question || streaming) return; // Enter works while streaming too: the draft stays in the box
    box.current!.value = "";
    ask(question, turns);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    // isComposing: Enter also picks a word in Japanese, Chinese and Korean keyboards.
    if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
    e.preventDefault();
    e.currentTarget.form!.requestSubmit();
  }

  function stop() {
    running.current?.abort();
    box.current?.focus();
  }

  function newChat() {
    setTurns([]);
    chatId.current = undefined;
    box.current?.focus();
  }

  const pill = "rounded-full bg-surface-2 px-4 py-2 text-sm disabled:opacity-60";
  const starter = "rounded-2xl bg-surface-2 px-4 py-3 text-left break-words";
  return (
    <section aria-labelledby="chat-title" className="flex min-w-0 flex-col gap-4 rounded-3xl bg-surface p-6">
      <div className="flex items-center justify-between gap-3">
        <h2 id="chat-title" className="text-xl">Ask Neon&apos;s docs</h2>
        {last && <button onClick={newChat} disabled={streaming} className={pill}>New chat</button>}
      </div>

      {!last && (
        <div className="flex flex-col gap-2">
          {blocker && (
            <button
              onClick={() => ask(`Last time I was stuck on this: ${blocker}\n\nWhat should I try next?`, [])}
              className={`${starter} border border-accent`}
            >
              <span className="block text-sm text-accent">Continue where you got stuck</span>
              <span className="line-clamp-3">{blocker}</span>
            </button>
          )}
          {STARTERS.map((question) => (
            <button key={question} onClick={() => ask(question, [])} className={starter}>{question}</button>
          ))}
        </div>
      )}

      {/* aria-busy: a screen reader reads the answer once, when it is complete, not word by word. */}
      <div
        ref={scroller}
        role="log"
        aria-label="Conversation"
        aria-busy={streaming}
        tabIndex={last ? 0 : undefined}
        onScroll={(e) => {
          const el = e.currentTarget;
          atBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
        }}
        className="flex max-h-[60dvh] flex-col gap-4 overflow-y-auto"
      >
        {turns.map((turn, i) => (
          <div key={i} className="flex flex-col items-start gap-3">
            <p className="max-w-[85%] self-end rounded-2xl bg-surface-2 px-4 py-3 break-words whitespace-pre-wrap">
              <span className="sr-only">You: </span>
              {turn.question}
            </p>
            {turn.answer && <Answer text={turn.answer} />}
            {turn.state === "stopped" && <p className="text-sm text-muted">You stopped this answer.</p>}
            {turn.error && <ErrorMessage error={turn.error} />}
            {turn === last && (turn.state === "stopped" || turn.error) && (
              <button onClick={() => ask(turn.question, turns.slice(0, -1))} className={pill}>Try again</button>
            )}
          </div>
        ))}
      </div>

      <form onSubmit={onSubmit} className="flex flex-col gap-3">
        <label className="flex flex-col gap-1 text-sm text-muted">
          Your question
          <textarea
            ref={box}
            required
            maxLength={8000}
            rows={2}
            onKeyDown={onKeyDown}
            placeholder="Paste an error, or ask about connecting your app."
            className="field-sizing-content max-h-60 w-full rounded-2xl bg-surface-2 px-4 py-3 text-base text-foreground outline-none focus:ring-2 focus:ring-accent"
          />
        </label>
        <div className="flex items-center gap-3">
          <button disabled={streaming} className="rounded-full bg-accent px-5 py-2 font-medium text-accent-ink disabled:opacity-60">
            Send
          </button>
          {streaming && <button type="button" onClick={stop} className={pill}>Stop</button>}
          <p role="status" className="text-sm text-muted">{streaming && (last.answer ? "Answering…" : "Reading the docs…")}</p>
        </div>
      </form>

      <p className="text-xs text-muted">
        Answers grounded in the Neon documentation (
        <a href="https://neon.com/docs" target="_blank" rel="noopener noreferrer" className="underline">neon.com/docs</a>
        ). © Neon. Mnemo is not affiliated with Neon.
      </p>
    </section>
  );
}

/** An answer in Markdown. Raw HTML stays text, and images are left out: loading one could send data to its address. */
const Answer = memo(function Answer({ text }: { text: string }) {
  return (
    <div className="answer w-full min-w-0 break-words">
      <Markdown
        disallowedElements={["img"]}
        components={{ a: ({ href, children }) => <a href={href} target="_blank" rel="noopener noreferrer">{children}</a> }}
      >
        {text}
      </Markdown>
    </div>
  );
});
