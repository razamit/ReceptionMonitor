// Ride deletion form on the privacy page. Posts straight to the ingest delete call.
import type { FormEvent } from 'react';
import { CircleCheck, Trash2, TriangleAlert } from 'lucide-react';
import { useDeleteViewModel } from './useDeleteViewModel.ts';
import { Card, CardBody, CardHeader } from '../ui/Card.tsx';
import { t, type Strings } from '../../i18n/index.ts';
import type { DeleteResult } from '../../lib/delete/DeleteRideManager.ts';
import type { Lang } from '../../lib/data/types.ts';

function resultText(r: DeleteResult, s: Strings): string {
  switch (r.kind) {
    case 'deleted': return s.del.deleted;
    case 'wrong_code': return s.del.wrongCode;
    case 'busy': return r.retryAfterS ? s.del.busyFor(Math.max(1, Math.ceil(r.retryAfterS / 60))) : s.del.busy;
    case 'upgrade': return s.del.upgrade;
    case 'not_found': return s.del.notFound;
    case 'rejected': return s.del.rejected;
    default: return s.del.failed;
  }
}

const inputClass = 'h-10 rounded-lg border bg-background px-3 text-sm transition-colors hover:border-border-strong focus:border-accent focus:outline-none';

export default function DeleteIsland({ lang, ingestBase }: { lang: Lang; ingestBase: string }) {
  const s = t(lang);
  const vm = useDeleteViewModel(ingestBase);
  const badId = vm.errors.includes('bad_id');
  const badCode = vm.errors.includes('bad_code');
  const sending = vm.state.phase === 'sending';
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void vm.submit();
  };
  const result = vm.state.phase === 'done' ? vm.state.result : null;
  return (
    <Card>
      <CardHeader title={<span id="delete-title">{s.del.title}</span>} description={s.del.intro} />
      <CardBody>
        <form onSubmit={onSubmit} noValidate aria-labelledby="delete-title" data-testid="delete-form"
          data-state={result ? result.kind : vm.state.phase} className="space-y-4">
          <label htmlFor="del-ride-id" className="flex flex-col gap-1.5">
            <span className="text-sm font-medium text-muted-foreground">{s.del.rideId}</span>
            <input id="del-ride-id" name="ride_id" value={vm.rideId} onChange={(e) => vm.setRideId(e.target.value)}
              dir="ltr" autoComplete="off" spellCheck={false} aria-invalid={badId || undefined}
              aria-describedby={badId ? 'del-ride-id-error' : undefined}
              className={`${inputClass} ${badId ? 'border-foreground' : 'border-border'}`} />
            {badId ? <span id="del-ride-id-error" className="text-sm text-foreground">{s.del.badId}</span> : null}
          </label>
          <label htmlFor="del-code" className="flex flex-col gap-1.5">
            <span className="text-sm font-medium text-muted-foreground">{s.del.code}</span>
            <input id="del-code" name="ride_secret" type="text" value={vm.code} onChange={(e) => vm.setCode(e.target.value)}
              dir="ltr" autoComplete="off" spellCheck={false} aria-invalid={badCode || undefined}
              aria-describedby={badCode ? 'del-code-hint del-code-error' : 'del-code-hint'}
              className={`${inputClass} ${badCode ? 'border-foreground' : 'border-border'}`} />
            <span id="del-code-hint" className="text-sm text-subtle-foreground">{s.del.codeHint}</span>
            {badCode ? <span id="del-code-error" className="text-sm text-foreground">{s.del.badCode}</span> : null}
          </label>
          <button type="submit" disabled={sending}
            className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-accent px-4 text-sm font-medium text-accent-foreground transition-colors hover:bg-accent-hover disabled:opacity-60">
            <Trash2 aria-hidden className="size-4" /> {sending ? s.del.sending : s.del.submit}
          </button>
          <div aria-live="polite" role="status">
            {result ? (
              <p data-testid="delete-result" className="flex items-start gap-2 rounded-lg border border-border bg-surface px-4 py-3 text-sm">
                {result.kind === 'deleted'
                  ? <CircleCheck aria-hidden className="mt-0.5 size-4 shrink-0 text-accent" />
                  : <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-muted-foreground" />}
                <span>{resultText(result, s)}</span>
              </p>
            ) : null}
          </div>
        </form>
      </CardBody>
    </Card>
  );
}
