// Ride page island: lookup by ride ID, the ride itself, and the list of released rides.
import { useEffect, useState, type FormEvent } from 'react';
import { Search } from 'lucide-react';
import { useRideViewModel } from './useRideViewModel.ts';
import { RideDetails } from './RideDetails.tsx';
import { RideList } from './RideList.tsx';
import { Card, CardBody } from '../ui/Card.tsx';
import { SampleNotice } from '../ui/SampleNotice.tsx';
import { ErrorNote, Loading } from '../ui/Status.tsx';
import { t } from '../../i18n/index.ts';
import type { Lang } from '../../lib/data/types.ts';

export default function RideIsland({ lang, base, pageBanner }: { lang: Lang; base: string; pageBanner: boolean }) {
  const s = t(lang);
  const vm = useRideViewModel(base);
  const fake = Boolean(vm.list?.index.fake || vm.view?.file.fake);
  const [input, setInput] = useState('');
  useEffect(() => setInput(vm.id ?? ''), [vm.id]);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (input.trim()) vm.open(input);
  };
  const status = vm.listStatus === 'error' ? 'error' : vm.listStatus === 'ready' && vm.load.state !== 'loading' ? 'ready' : 'loading';
  return (
    <div className="space-y-8" data-testid="ride-page" data-status={status} data-ride={vm.load.state}>
      <SampleNotice fake={fake} pageBanner={pageBanner} s={s} />
      <Card>
        <CardBody>
          <form onSubmit={submit} className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <label htmlFor="ride-id" className="flex flex-1 flex-col gap-1.5">
              <span className="text-sm font-medium text-muted-foreground">{s.ride.lookup}</span>
              <input id="ride-id" value={input} onChange={(e) => setInput(e.target.value)} placeholder={s.ride.lookupPlaceholder}
                dir="ltr" autoComplete="off" spellCheck={false}
                className="h-10 rounded-lg border border-border bg-background px-3 text-sm transition-colors hover:border-border-strong focus:border-accent focus:outline-none" />
            </label>
            <button type="submit" className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-accent px-4 text-sm font-medium text-accent-foreground transition-colors hover:bg-accent-hover">
              <Search aria-hidden className="size-4" /> {s.ride.open}
            </button>
          </form>
        </CardBody>
      </Card>
      {vm.listStatus === 'error' ? <ErrorNote text={s.common.error} /> : null}
      {vm.load.state === 'loading' ? <Loading text={s.common.loading} /> : null}
      {vm.load.state === 'invalid' ? <ErrorNote text={s.ride.invalid} /> : null}
      {vm.load.state === 'not_found' ? <ErrorNote text={s.ride.notFound} /> : null}
      {vm.load.state === 'deleted' ? <ErrorNote text={s.ride.deleted} /> : null}
      {vm.load.state === 'error' ? <ErrorNote text={s.common.error} /> : null}
      {vm.view ? <Card><CardBody><RideDetails view={vm.view} lang={lang} s={s} fake={fake} /></CardBody></Card> : null}
      {vm.list ? <RideList list={vm.list} lang={lang} s={s} onOpen={vm.open} /> : null}
    </div>
  );
}
