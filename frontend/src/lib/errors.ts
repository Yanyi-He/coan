export interface ErrorBody {
  code: string;
  message: string;
  fields?: Record<string, string[] | string>;
  extra?: Record<string, unknown>;
  retry_after?: number;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fields: Record<string, string[] | string>;
  readonly extra: Record<string, unknown>;

  constructor(status: number, body?: ErrorBody) {
    super(body?.message ?? `Request failed (${status})`);
    this.status = status;
    this.code = body?.code ?? "error";
    this.fields = body?.fields ?? {};
    this.extra = body?.extra ?? {};
  }

  fieldError(name: string): string | undefined {
    const value = this.fields[name];
    return Array.isArray(value) ? value[0] : value;
  }
}

/** Shape returned by server actions to `useActionState`. */
export interface FormState {
  ok: boolean;
  message?: string;
  code?: string;
  fields?: Record<string, string>;
  data?: unknown;
}

export const initialFormState: FormState = { ok: false };

export function toFormState(err: unknown): FormState {
  if (err instanceof ApiError) {
    const fields: Record<string, string> = {};
    for (const [name, value] of Object.entries(err.fields)) {
      fields[name] = Array.isArray(value) ? String(value[0]) : String(value);
    }
    return { ok: false, code: err.code, message: err.message, fields };
  }
  return { ok: false, code: "network", message: "network" };
}
