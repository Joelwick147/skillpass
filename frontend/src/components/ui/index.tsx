import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from "react";

type Variant = "primary" | "secondary" | "danger";

const variants: Record<Variant, string> = {
  primary: "bg-blue-700 text-white hover:bg-blue-800 disabled:bg-blue-300",
  secondary: "border border-gray-300 bg-white text-gray-800 hover:bg-gray-50 disabled:opacity-50",
  danger: "bg-red-700 text-white hover:bg-red-800 disabled:bg-red-300",
};

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      {...props}
      className={`inline-flex min-h-10 items-center justify-center rounded-lg px-4 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700 disabled:cursor-not-allowed ${variants[variant]} ${className}`}
    />
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-xl border border-gray-200 bg-white p-5 shadow-sm ${className}`}>
      {children}
    </section>
  );
}

export function PageTitle({ title, subtitle, action }: { title: string; subtitle?: string; action?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-gray-600">{subtitle}</p>}
      </div>
      {action}
    </header>
  );
}

export function Alert({ kind = "error", children }: { kind?: "error" | "warning" | "success" | "info"; children: ReactNode }) {
  const styles = {
    error: "border-red-300 bg-red-50 text-red-900",
    warning: "border-amber-300 bg-amber-50 text-amber-900",
    success: "border-green-300 bg-green-50 text-green-900",
    info: "border-blue-300 bg-blue-50 text-blue-900",
  };
  return (
    <div role={kind === "error" ? "alert" : "status"} className={`rounded-lg border p-3 text-sm ${styles[kind]}`}>
      {children}
    </div>
  );
}

export function Field({
  label,
  hint,
  id,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: string; id: string }) {
  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium text-gray-800">
        {label}
      </label>
      <input
        id={id}
        {...props}
        className="mt-1 block min-h-10 w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-blue-700"
      />
      {hint && <p className="mt-1 text-xs text-gray-600">{hint}</p>}
    </div>
  );
}

export function SelectField({
  label,
  id,
  children,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & { label: string; id: string }) {
  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium text-gray-800">
        {label}
      </label>
      <select
        id={id}
        {...props}
        className="mt-1 block min-h-10 w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-blue-700"
      >
        {children}
      </select>
    </div>
  );
}

const badge: Record<string, [string, string]> = {
  valid: ["bg-green-100 text-green-900 border-green-400", "✔ Valid"],
  accepted: ["bg-green-100 text-green-900 border-green-400", "✔ Accepted"],
  approved: ["bg-green-100 text-green-900 border-green-400", "✔ Approved"],
  active: ["bg-green-100 text-green-900 border-green-400", "✔ Active"],
  pending: ["bg-amber-100 text-amber-900 border-amber-400", "… Pending"],
  expired: ["bg-amber-100 text-amber-900 border-amber-400", "! Expired"],
  revoked: ["bg-red-100 text-red-900 border-red-400", "✖ Revoked"],
  invalid: ["bg-red-100 text-red-900 border-red-400", "✖ Signature invalid"],
  declined: ["bg-gray-100 text-gray-800 border-gray-400", "Declined"],
  rejected: ["bg-gray-100 text-gray-800 border-gray-400", "Rejected"],
  suspended: ["bg-red-100 text-red-900 border-red-400", "✖ Suspended"],
};

export function StatusBadge({ status }: { status: string }) {
  const [css, text] = badge[status] ?? ["bg-gray-100 text-gray-800 border-gray-400", status];
  return (
    <span className={`inline-flex whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-semibold ${css}`}>
      {text}
    </span>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <p role="status" className="py-10 text-center text-sm text-gray-600">
      {label}
    </p>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-gray-300 p-8 text-center">
      <h2 className="text-base font-semibold text-gray-800">{title}</h2>
      {children && <div className="mt-2 text-sm text-gray-600">{children}</div>}
    </div>
  );
}

export function CopyButton({ text, label = "Copy link" }: { text: string; label?: string }) {
  return (
    <Button
      type="button"
      variant="secondary"
      onClick={async (e) => {
        const button = e.currentTarget;
        await navigator.clipboard.writeText(text);
        const original = button.textContent;
        button.textContent = "Copied";
        setTimeout(() => (button.textContent = original), 1500);
      }}
    >
      {label}
    </Button>
  );
}
