import type { ReactNode } from "react";

/** Label + control + help/error wiring with the right ARIA attributes. */
export function Field({
  id,
  label,
  help,
  error,
  optional,
  optionalLabel,
  children,
}: {
  id: string;
  label: string;
  help?: string;
  error?: string;
  optional?: boolean;
  optionalLabel?: string;
  children: (props: { id: string; "aria-invalid"?: boolean; "aria-describedby"?: string }) => ReactNode;
}) {
  const describedBy = [help ? `${id}-help` : null, error ? `${id}-error` : null].filter(Boolean).join(" ");
  return (
    <div className="c-field">
      <label className="c-label" htmlFor={id}>
        {label} {optional ? <span className="optional">{optionalLabel}</span> : null}
      </label>
      {children({ id, "aria-invalid": error ? true : undefined, "aria-describedby": describedBy || undefined })}
      {help ? (
        <p className="c-help" id={`${id}-help`}>
          {help}
        </p>
      ) : null}
      {error ? (
        <p className="c-error" id={`${id}-error`} role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
