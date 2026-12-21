// Labelled native select in the shadcn look. Native keeps it accessible on phones.
import { ChevronDown } from 'lucide-react';

export interface Option<T extends string> {
  value: T;
  label: string;
}

export function Select<T extends string>({
  id, label, value, options, onChange,
}: { id: string; label: string; value: T; options: Option<T>[]; onChange: (v: T) => void }) {
  return (
    <label htmlFor={id} className="flex min-w-0 flex-col gap-1.5">
      <span className="text-sm font-medium text-muted-foreground">{label}</span>
      <span className="relative">
        <select
          id={id}
          value={value}
          onChange={(e) => onChange(e.target.value as T)}
          className="h-10 w-full appearance-none rounded-lg border border-border bg-background ps-3 pe-9 text-sm transition-colors hover:border-border-strong focus:border-accent focus:outline-none"
        >
          {options.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>
        <ChevronDown aria-hidden className="pointer-events-none absolute end-3 top-1/2 size-4 -translate-y-1/2 text-subtle-foreground" />
      </span>
    </label>
  );
}
