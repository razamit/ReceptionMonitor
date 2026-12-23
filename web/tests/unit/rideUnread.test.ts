// Ticket 0027 on the ride page: samples whose radio was not read, or whose data state was
// not, are unknown. They are in no share, and a dropout band leaves them out.
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { join } from 'node:path';
import { RideDetails } from '../../src/components/ride/RideDetails.tsx';
import { dropoutRanges } from '../../src/components/ride/useRideViewModel.ts';
import { t } from '../../src/i18n/index.ts';
import { decodeRideSamples, summarizeRide } from '../../src/lib/data/ride.ts';
import type { RouteAxis } from '../../src/lib/data/routeAxis.ts';
import type { RideEvent, RideFile, RideSample } from '../../src/lib/data/types.ts';
import { DATA, readJson } from './helpers.ts';

type State = 'on' | 'off' | 'nodata' | 'unread' | 'nostate';
const RADIO: Record<State, Partial<RideSample>> = {
  on: { rat: 'LTE', in_service: true, data_state: 'connected' },
  off: { rat: 'NONE', in_service: false, data_state: 'disconnected' },
  nodata: { rat: 'LTE', in_service: true, data_state: 'disconnected' },
  nostate: { rat: 'LTE', in_service: true, data_state: 'unknown' },
  unread: {},
};
/** One sample a minute, so x without a route is the index. On a line, the km is the index. */
const samples = (states: State[], line: string | null = null): RideSample[] => states.map((s, i) => ({
  t_offset_s: i * 60, line_id: line, track_km: line ? i : null, segment_id: null, ...RADIO[s],
}));
const dropout = (from: number, to: number): RideEvent[] => [
  { t_offset_s: from * 60, kind: 'dropout_start', line_id: null, track_km: null },
  { t_offset_s: to * 60, kind: 'dropout_end', line_id: null, track_km: null },
];
const FILE = { events: [] as RideEvent[] } as RideFile;

describe('summary of a ride with unread samples', () => {
  it('takes the share of time with data from the samples whose data state is known', () => {
    const share = (states: State[]) => summarizeRide(FILE, samples(states)).connected_share;
    expect(share(['on', 'off', 'unread', 'unread'])).toBe(0.5);
    expect(share(['on', 'nodata', 'nostate', 'nostate'])).toBe(0.5);
    expect(share(['unread', 'nostate'])).toBeNull();
  });

  it('looks at the data state in service only', () => {
    const off = (data_state: string) => ({ ...samples(['off'])[0], data_state });
    const on = samples(['on'])[0];
    expect(summarizeRide(FILE, [on, off('unknown')]).connected_share).toBe(0.5);
    expect(summarizeRide(FILE, [on, off('connected')]).connected_share).toBe(0.5);
  });

  it('has no dropout count when the radio was never read, and 0 when it was read once', () => {
    expect(summarizeRide(FILE, samples(['unread', 'unread'])).dropouts).toBeNull();
    expect(summarizeRide(FILE, samples(['unread', 'on'])).dropouts).toBe(0);
  });

  it('takes the radio mix from the samples that were read, and has none without them', () => {
    expect(summarizeRide(FILE, samples(['on', 'off', 'unread', 'unread'])).rat_share).toEqual({ LTE: 0.5, NONE: 0.5 });
    expect(summarizeRide(FILE, samples(['unread', 'unread'])).rat_share).toEqual({});
  });
});

describe('dropout bands', () => {
  it('runs from the first sample out of service to the next sample', () => {
    expect(dropoutRanges(dropout(1, 3), samples(['on', 'off', 'off', 'on', 'on']), null)).toEqual([[1, 3]]);
    expect(dropoutRanges(dropout(1, 2), samples(['on', 'off', 'off']), null)).toEqual([[1, 2]]);
  });

  it('is cut at samples that were not read, and stays one dropout in the count', () => {
    const s = samples(['on', 'off', 'off', 'unread', 'unread', 'off', 'on']);
    const events = dropout(1, 6);
    expect(dropoutRanges(events, s, null)).toEqual([[1, 3], [5, 6]]);
    expect(summarizeRide({ ...FILE, events }, s).dropouts).toBe(1);
  });

  it('ends at the first sample that was not read when service was not seen again', () => {
    expect(dropoutRanges(dropout(1, 2), samples(['on', 'off', 'unread', 'on']), null)).toEqual([[1, 2]]);
  });

  it('draws two dropouts with an unread data state between them as two bands', () => {
    const s = samples(['off', 'nostate', 'off', 'on']);
    expect(dropoutRanges([...dropout(0, 1), ...dropout(2, 3)], s, null)).toEqual([[0, 1], [2, 3]]);
  });

  it('works on the route axis, in both directions, and skips places off the route', () => {
    const axis = (reversed: boolean): RouteAxis => ({
      route_id: 'r', length_km: 10, parts: [{ line_id: 'l', lo: 0, hi: 10, reversed, route_start: 0 }], slots: [],
    });
    const s = samples(['on', 'off', 'unread', 'off', 'off', 'on'], 'l');
    expect(dropoutRanges(dropout(1, 5), s, axis(false))).toEqual([[1, 2], [3, 5]]);
    expect(dropoutRanges(dropout(1, 5), s, axis(true))).toEqual([[8, 9], [5, 7]]);
    const gone = samples(['on', 'off', 'off', 'on']);
    expect(dropoutRanges(dropout(1, 3), gone, axis(false))).toEqual([]);
  });
});

describe('ride page', () => {
  const rides = readJson(join(DATA, 'rides', 'index.json')).rides;
  const file = readJson<RideFile>(join(DATA, 'rides', `${rides[0].ride_id}.json`));
  const html = (s: RideSample[], lang: 'he' | 'en') => renderToStaticMarkup(createElement(RideDetails, {
    view: {
      file: { ...file, events: [] }, route: null, axis: null, samples: s, summary: summarizeRide(FILE, s), series: [], dropouts: [],
      from: null, to: null,
    },
    lang, s: t(lang), fake: true,
  }));

  for (const lang of ['he', 'en'] as const) {
    it(`says that the radio type was not read instead of an empty bar (${lang})`, () => {
      const unread = html(samples(['unread', 'unread']), lang);
      expect(unread).toContain(t(lang).ride.radioMixNone);
      expect(unread).not.toContain('data-testid="radio-mix"');
      expect(unread).not.toContain('0%');
      const read = html(samples(['on', 'unread']), lang);
      expect(read).not.toContain(t(lang).ride.radioMixNone);
      expect(read).toContain('data-testid="radio-mix"');
    });
  }
});

describe('fixture rides', () => {
  const rides = readJson(join(DATA, 'rides', 'index.json')).rides;
  const all = rides.map((r: { ride_id: string }) => {
    const file = readJson<RideFile>(join(DATA, 'rides', `${r.ride_id}.json`));
    return { file, samples: decodeRideSamples(file) };
  }) as { file: RideFile; samples: RideSample[] }[];
  const GROUP = ['rat', 'in_service', 'data_state'];

  it('hold unread samples without any radio value, and unread data states in service', () => {
    for (const { samples: s } of all) {
      const unread = s.filter((x) => x.rat === undefined);
      expect(unread.length).toBeGreaterThan(0);
      for (const x of unread) for (const k of [...GROUP, 'display_override', 'rsrp', 'rsrq', 'sinr', 'band']) expect(x[k]).toBeUndefined();
      for (const x of s) if (x.rat !== undefined) for (const k of GROUP) expect(x[k]).toBeDefined();
    }
    expect(all.some(({ samples: s }) => s.some((x) => x.in_service === true && x.data_state === 'unknown'))).toBe(true);
  });

  it('have events that fit their samples, one of them over unread samples', () => {
    let cut = 0;
    for (const { file, samples: s } of all) {
      const at = new Map(s.map((x) => [x.t_offset_s, x]));
      const starts = file.events.filter((e) => e.kind === 'dropout_start');
      const ends = file.events.filter((e) => e.kind === 'dropout_end');
      expect(ends).toHaveLength(starts.length);
      starts.forEach((e, i) => {
        expect(at.get(e.t_offset_s)!.in_service).toBe(false);
        const inside = s.filter((x) => x.t_offset_s >= e.t_offset_s && x.t_offset_s < ends[i].t_offset_s);
        expect(inside.every((x) => x.in_service !== true)).toBe(true);
        if (inside.some((x) => x.in_service === undefined)) cut++;
      });
      for (const e of file.events) if (e.kind === 'rat_change') expect(at.get(e.t_offset_s)!.in_service).toBe(true);
    }
    expect(cut).toBeGreaterThan(0);
  });
});
