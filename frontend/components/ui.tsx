import Link from "next/link";
import { useId } from "react";

type Tone = "info" | "success" | "warn" | "error";

const TONES: Record<Tone, string> = {
  info: "border-teal-700/30 bg-teal-100 text-navy-800",
  success: "border-mint-700/30 bg-mint-100 text-mint-700",
  warn: "border-warn-800/20 bg-warn-100 text-warn-800",
  error: "border-error-700/30 bg-white text-error-700",
};

export function Notice({
  tone = "info",
  title,
  children,
}: {
  tone?: Tone;
  title?: string;
  children: React.ReactNode;
}) {
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`rounded-xl border px-4 py-3 text-sm leading-relaxed ${TONES[tone]}`}
    >
      {title && <p className="font-semibold">{title}</p>}
      <div>{children}</div>
    </div>
  );
}

const BUTTON_BASE =
  "inline-flex items-center justify-center gap-2 rounded-xl px-5 py-2.5 text-sm font-semibold " +
  "transition-colors disabled:cursor-not-allowed disabled:opacity-60";
const BUTTON_VARIANTS = {
  primary: "bg-teal-700 text-white hover:bg-teal-800",
  secondary: "border border-teal-700 bg-white text-teal-800 hover:bg-teal-100",
  quiet: "text-teal-800 underline-offset-4 hover:underline",
  danger: "border border-error-700 bg-white text-error-700 hover:bg-red-50",
};

export function Button({
  variant = "primary",
  busy = false,
  className = "",
  children,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: keyof typeof BUTTON_VARIANTS;
  busy?: boolean;
}) {
  return (
    <button
      type="button"
      {...props}
      disabled={props.disabled || busy}
      aria-busy={busy || undefined}
      className={`${BUTTON_BASE} ${BUTTON_VARIANTS[variant]} ${className}`}
    >
      {children}
    </button>
  );
}

export function ButtonLink({
  href,
  variant = "primary",
  children,
}: {
  href: string;
  variant?: keyof typeof BUTTON_VARIANTS;
  children: React.ReactNode;
}) {
  return (
    <Link href={href} className={`${BUTTON_BASE} ${BUTTON_VARIANTS[variant]}`}>
      {children}
    </Link>
  );
}

export function Card({
  children,
  className = "",
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-2xl border border-line bg-white p-6 shadow-sm ${className}`}>
      {children}
    </section>
  );
}

const INPUT =
  "w-full rounded-xl border border-line bg-white px-3 py-2.5 text-base text-navy-800 " +
  "placeholder:text-navy-600/70 aria-[invalid=true]:border-error-700";

/** A labelled field. Errors are announced and linked with aria-describedby. */
export function Field({
  label,
  hint,
  errors,
  children,
}: {
  label: string;
  hint?: string;
  errors?: string[];
  children: (props: {
    id: string;
    "aria-invalid": boolean;
    "aria-describedby"?: string;
    className: string;
  }) => React.ReactNode;
}) {
  const id = useId();
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = errors?.length ? `${id}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-semibold text-navy-800">
        {label}
      </label>
      {hint && (
        <p id={hintId} className="text-sm text-navy-600">
          {hint}
        </p>
      )}
      {children({
        id,
        "aria-invalid": Boolean(errors?.length),
        "aria-describedby": describedBy,
        className: INPUT,
      })}
      {errorId && (
        <p id={errorId} className="text-sm text-error-700">
          {errors!.join(" ")}
        </p>
      )}
    </div>
  );
}

export function Checkbox({
  label,
  checked,
  onChange,
  errors,
}: {
  label: React.ReactNode;
  checked: boolean;
  onChange: (value: boolean) => void;
  errors?: string[];
}) {
  const id = useId();
  return (
    <div>
      <div className="flex items-start gap-3">
        <input
          id={id}
          type="checkbox"
          checked={checked}
          onChange={(e) => onChange(e.target.checked)}
          aria-invalid={Boolean(errors?.length)}
          className="mt-1 h-5 w-5 accent-teal-700"
        />
        <label htmlFor={id} className="text-sm text-navy-800">
          {label}
        </label>
      </div>
      {errors?.length ? <p className="mt-1 text-sm text-error-700">{errors.join(" ")}</p> : null}
    </div>
  );
}

export function PageTitle({ title, intro }: { title: string; intro?: React.ReactNode }) {
  return (
    <header className="space-y-2">
      <h1 className="text-2xl font-semibold tracking-tight text-navy-900 sm:text-3xl">{title}</h1>
      {intro && <p className="max-w-2xl text-navy-600">{intro}</p>}
    </header>
  );
}

/** A small, calm loading state: the logo mark breathing slowly, never a spinner. */
export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <p role="status" className="flex items-center gap-3 py-8 text-navy-600">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/brand/mark.png" alt="" width={28} height={16} className="mc-breathe h-auto w-7" />
      {label}…
    </p>
  );
}

export function StatusPill({
  children,
  tone = "info",
}: {
  children: React.ReactNode;
  tone?: Tone;
}) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-3 py-0.5 text-xs font-semibold ${TONES[tone]}`}
    >
      {children}
    </span>
  );
}
