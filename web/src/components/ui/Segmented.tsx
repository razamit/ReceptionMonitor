// A small radio group drawn as joined buttons, for two to four choices.
import { cn } from './cn.ts';
import type { Option } from './Select.tsx';

export function Segmented<T extends string>({
  label, value, options, onChange, name,
}: { label: string; name: string; value: T; options: Option<T>[]; onChange: (v: T) => void }) {
  return (
    <fieldset className="flex min-w-0 flex-col gap-1.5">
      <legend className="mb-1.5 text-sm font-medium text-muted-foreground">{label}</legend>
      <div className="inline-flex h-10 rounded-lg border border-border bg-muted p-1">
        {options.map((o) => (
          <label
            key={o.value}
            className={cn(
              'flex flex-1 cursor-pointer items-center justify-center rounded-md px-3 text-sm whitespace-nowrap transition-colors',
              // The radio is sr-only, so the label carries the keyboard focus ring.
              'has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-accent',
              value === o.value ? 'bg-background font-medium text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
            )}
          >
            <input type="radio" name={name} value={o.value} checked={value === o.value} onChange={() => onChange(o.value)} className="sr-only" />
            {o.label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
