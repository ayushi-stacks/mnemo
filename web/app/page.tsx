import Link from "next/link";

export default function Home() {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-8 p-8 text-center">
      <h1 className="text-6xl font-light tracking-tight">
        Mnem<span className="text-accent">o</span>
      </h1>
      <p className="max-w-md text-lg text-muted">Docs that remember where you got stuck.</p>
      <div className="flex gap-3">
        <Link href="/auth/sign-in" className="rounded-full bg-accent px-6 py-3 font-medium text-accent-ink">
          Sign in
        </Link>
        <Link href="/auth/sign-up" className="rounded-full bg-surface-2 px-6 py-3 font-medium">
          Create account
        </Link>
      </div>
    </main>
  );
}
