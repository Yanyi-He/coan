"use client";

import { type FormEvent, useEffect, useRef } from "react";

import type { FormState } from "./errors";

/**
 * React 19 resets a <form action={...}> after every submission, which would wipe what the
 * person typed when the server answers with a validation error. This hook remembers the
 * submitted values and puts them back when the action fails. Passwords and files are
 * never restored.
 *
 *   const keep = useKeepValues(state);
 *   <form ref={keep.ref} onSubmit={keep.onSubmit} action={action}>
 */
export function useKeepValues(state: FormState) {
  const ref = useRef<HTMLFormElement>(null);
  const submitted = useRef<FormData | null>(null);

  useEffect(() => {
    const form = ref.current;
    const data = submitted.current;
    if (state.ok || !form || !data) return;
    // The reset runs when the action settles; restore on the following frame.
    const frame = requestAnimationFrame(() => restore(form, data));
    return () => cancelAnimationFrame(frame);
  }, [state]);

  return {
    ref,
    onSubmit: (e: FormEvent<HTMLFormElement>) => {
      submitted.current = new FormData(e.currentTarget);
    },
  };
}

function restore(form: HTMLFormElement, data: FormData): void {
  for (const el of Array.from(form.elements)) {
    if (!(el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement || el instanceof HTMLSelectElement)) continue;
    if (!el.name || el.type === "password" || el.type === "file" || el.type === "hidden") continue;
    const values = data.getAll(el.name).map(String);
    if (el instanceof HTMLInputElement && (el.type === "checkbox" || el.type === "radio")) {
      el.checked = values.includes(el.value);
    } else {
      el.value = values[0] ?? "";
    }
  }
}
