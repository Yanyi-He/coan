"use client";

import { useFormStatus } from "react-dom";

export function SubmitButton({
  children,
  pendingLabel,
  variant = "primary",
  block,
}: {
  children: string;
  pendingLabel: string;
  variant?: "primary" | "ink" | "secondary" | "danger";
  block?: boolean;
}) {
  const { pending } = useFormStatus();
  const cls = ["c-btn", "c-btn--lg", variant === "ink" ? "" : `c-btn--${variant}`, block ? "c-btn--block" : ""]
    .filter(Boolean)
    .join(" ");
  return (
    <button type="submit" className={cls} disabled={pending} aria-busy={pending}>
      {pending ? pendingLabel : children}
    </button>
  );
}
