"use client";

import { useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";

/**
 * A button that opens a modal <dialog> with its children. The browser keeps the focus inside, closes it on Escape and
 * gives the focus back to the button. Inside it, <form method="dialog"><button>…</button></form> closes it.
 */
export function DialogButton({ label, title, className, children }: {
  label: string;
  title: string;
  className: string;
  children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const titleId = useId();

  // Next hides this page instead of removing it when the user goes to another one: don't leave the dialog open then.
  useLayoutEffect(() => {
    const el = dialog.current;
    return () => el?.close();
  }, []);

  function show() {
    setOpen(true);
    dialog.current!.showModal();
  }

  return (
    <>
      <button onClick={show} aria-haspopup="dialog" className={className}>{label}</button>
      <dialog
        ref={dialog}
        aria-labelledby={titleId}
        onClose={() => setOpen(false)}
        className="m-auto max-h-[85dvh] w-[min(42rem,calc(100vw-2rem))] overflow-y-auto overscroll-contain rounded-3xl bg-surface p-6 text-foreground outline-none backdrop:bg-black/70"
      >
        <h2 id={titleId} className="mb-4 text-2xl font-light">{title}</h2>
        {open && children}
      </dialog>
    </>
  );
}
