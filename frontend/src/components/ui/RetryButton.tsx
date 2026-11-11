"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";

/** Refresh the current route without dropping its query string or filter state. */
export function RetryButton({ label, pendingLabel }: { label: string; pendingLabel: string }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  return (
    <button className="c-btn c-btn--secondary" type="button" disabled={pending}
      onClick={() => startTransition(() => router.refresh())}>
      {pending ? pendingLabel : label}
    </button>
  );
}
