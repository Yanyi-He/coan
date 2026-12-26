"use client";

import { useTranslations } from "next-intl";
import { type ComponentProps, useEffect, useRef, useState } from "react";

/**
 * A native file input under our own label. The browser writes "Choose File" in its own language, whatever the
 * page's, so the control is drawn here and the real input lies over it, unseen: clicking, dropping a file, the
 * keyboard and screen readers all still reach the native one.
 */
export function FileInput({ className = "", onChange, multiple, ...input }: Omit<ComponentProps<"input">, "type" | "ref">) {
  const t = useTranslations("common");
  const [names, setNames] = useState<string[]>([]);
  const native = useRef<HTMLInputElement>(null);

  // Resetting a form (React does so after a form action) empties the native input without a change event
  useEffect(() => {
    const form = native.current?.form;
    const clear = () => setNames([]);
    form?.addEventListener("reset", clear);
    return () => form?.removeEventListener("reset", clear);
  }, []);

  return (
    <span className={`c-file ${className}`}>
      <input
        {...input}
        ref={native}
        type="file"
        multiple={multiple}
        onChange={(event) => {
          setNames(Array.from(event.target.files ?? [], (f) => f.name));
          onChange?.(event);
        }}
      />
      <span className="c-file__face" aria-hidden="true">
        <span className="c-file__button">{multiple ? t("chooseFiles") : t("chooseFile")}</span>
        <span className="c-file__name" translate={names.length ? "no" : undefined}>{names.join(", ") || t("noFile")}</span>
      </span>
    </span>
  );
}
