// Released rides, newest period first, each linking to the ride page.
import type { RideViewModel } from './useRideViewModel.ts';
import type { Lang } from '../../lib/data/types.ts';
import type { Strings } from '../../i18n/index.ts';
import { localize } from '../../i18n/index.ts';
import { SampleBadge } from '../ui/SampleNotice.tsx';

export function RideList({ list, lang, s, onOpen }: { list: NonNullable<RideViewModel['list']>; lang: Lang; s: Strings; onOpen: (id: string) => void }) {
  const station = (id: string) => {
    const p = list.geometry.stations.features.find((f) => f.properties.station_id === id)?.properties;
    return p ? (lang === 'he' ? p.name_he : p.name_en) : id;
  };
  const rides = [...list.rides].sort((a, b) => b.period.localeCompare(a.period) || a.ride_id.localeCompare(b.ride_id));
  return (
    <section className="space-y-3" data-testid="ride-list">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-semibold tracking-tight">{s.ride.recent}</h2>
        <SampleBadge fake={list.index.fake} s={s} />
      </div>
      <div className="overflow-x-auto rounded-2xl border border-border">
        <table className="w-full min-w-[640px] text-sm">
          <thead>
            <tr className="text-muted-foreground">
              <th scope="col" className="px-4 py-2.5 text-start font-medium">{s.ride.from}</th>
              <th scope="col" className="px-4 py-2.5 text-start font-medium">{s.ride.to}</th>
              <th scope="col" className="px-4 py-2.5 text-start font-medium">{s.ride.week}</th>
              <th scope="col" className="px-4 py-2.5 text-start font-medium">{s.common.network}</th>
            </tr>
          </thead>
          <tbody>
            {rides.map((r) => (
              <tr key={r.ride_id} className="border-t border-border transition-colors hover:bg-surface">
                <td className="px-4 py-2.5">
                  <a href={`${localize(lang, '/ride')}?id=${r.ride_id}`} className="font-medium text-accent hover:underline"
                    onClick={(e) => { e.preventDefault(); onOpen(r.ride_id); window.scrollTo({ top: 0, behavior: 'smooth' }); }}>
                    {station(r.from_station)}
                  </a>
                </td>
                <td className="px-4 py-2.5">{station(r.to_station)}</td>
                <td className="px-4 py-2.5"><bdi>{r.period}</bdi></td>
                <td className="px-4 py-2.5">{s.groups[r.network_group]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
