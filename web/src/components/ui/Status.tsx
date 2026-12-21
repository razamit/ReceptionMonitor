// Loading and error states shared by the islands.
import { LoaderCircle, TriangleAlert } from 'lucide-react';

export function Loading({ text }: { text: string }) {
  return (
    <p role="status" className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
      <LoaderCircle aria-hidden className="size-4 animate-spin" /> {text}
    </p>
  );
}

export function ErrorNote({ text }: { text: string }) {
  return (
    <p role="alert" className="flex items-center gap-2 rounded-lg border border-border bg-surface px-4 py-3 text-sm text-muted-foreground">
      <TriangleAlert aria-hidden className="size-4 shrink-0" /> {text}
    </p>
  );
}
