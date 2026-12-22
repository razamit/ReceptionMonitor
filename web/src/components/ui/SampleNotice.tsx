// Marks generated sample data. Islands render these from the files' own "fake" flag, so a
// build that points at fixture files without the build flag still says so, and a
// screenshot of one card carries the mark too.
import { FlaskConical } from 'lucide-react';
import { Badge } from './Badge.tsx';
import type { Strings } from '../../i18n/index.ts';

/** The page-level note. Skipped when the layout already shows the build's banner. */
export function SampleNotice({ fake, pageBanner, s }: { fake: boolean; pageBanner: boolean; s: Strings }) {
  if (!fake || pageBanner) return null;
  return (
    <div role="note" data-sample-notice className="rounded-2xl border border-notice-border bg-notice px-4 py-3 text-sm text-notice-foreground">
      <p className="flex items-start gap-2">
        <FlaskConical aria-hidden className="mt-0.5 size-4 shrink-0" />
        <span><strong className="font-semibold">{s.fake.title}.</strong> {s.fake.body}</span>
      </p>
    </div>
  );
}

/** The mark inside a data card. Shown whenever the data is fake. */
export function SampleBadge({ fake, s }: { fake: boolean; s: Strings }) {
  if (!fake) return null;
  return <span data-sample-badge><Badge tone="notice"><FlaskConical aria-hidden className="size-3.5" />{s.fake.badge}</Badge></span>;
}
