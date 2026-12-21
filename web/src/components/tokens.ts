// Reads colour tokens from tokens.css at runtime, so canvas and map colours follow it.
const FALLBACK: Record<string, string> = {
  '--color-data-0': '#bfdbfe', '--color-data-1': '#93c5fd', '--color-data-2': '#60a5fa',
  '--color-data-3': '#2563eb', '--color-data-4': '#1e3a8a', '--color-data-none': '#a1a1aa',
  '--color-foreground': '#18181b', '--color-accent': '#2563eb', '--color-background': '#ffffff',
};

export function token(name: string): string {
  if (typeof document === 'undefined') return FALLBACK[name] ?? '#000000';
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || FALLBACK[name] || '#000000';
}

export const dataColors = (): string[] => [0, 1, 2, 3, 4].map((i) => token(`--color-data-${i}`));
