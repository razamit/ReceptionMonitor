// Language helpers. Hebrew is the default at "/", English lives under "/en/".
import type { Lang } from '../lib/data/types.ts';
import { en, type Strings } from './en.ts';
import { he } from './he.ts';

export const LANGS: Lang[] = ['he', 'en'];
const STRINGS: Record<Lang, Strings> = { he, en };

export function t(lang: Lang): Strings {
  return STRINGS[lang];
}

/** Site path in a language: localize('en', '/operators') is "/en/operators". */
export function localize(lang: Lang, path: string): string {
  const clean = path.startsWith('/') ? path : `/${path}`;
  if (lang === 'he') return clean;
  return clean === '/' ? '/en/' : `/en${clean}`;
}

/** The same page in the other language. */
export function otherLangPath(lang: Lang, path: string): string {
  return localize(lang === 'he' ? 'en' : 'he', path);
}

export type { Strings };
