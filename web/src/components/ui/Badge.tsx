import type { ReactNode } from 'react';
import { cn } from './cn.ts';

export function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'neutral' | 'accent' | 'notice' }) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-sm',
        tone === 'neutral' && 'border-border bg-muted text-muted-foreground',
        tone === 'accent' && 'border-accent-soft bg-accent-soft text-accent',
        tone === 'notice' && 'border-notice-border bg-notice text-notice-foreground',
      )}
    >
      {children}
    </span>
  );
}
