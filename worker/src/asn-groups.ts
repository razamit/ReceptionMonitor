// Maps the ASN that carried a request to a network group, so the app can store
// which network carried the probe without the raw ASN ever being kept (plan
// section 2, `asn_group`). Anything not listed is "other".
//
// Group names must match `network_group` in schema/operators.json (W01). Holders
// were checked on RIPEstat (as-overview) on 2026-12-21. Whether each network's
// mobile data really leaves through these ASNs is not verified; the field rides
// (W14, W23) check it. Not found: Golan Telecom (now part of Cellcom) and
// Ooredoo Palestine.

export const OTHER_GROUP = "other";

// Partner and HOT Mobile share one radio network, so both map to partner_hot.
// 47956 (XFone 018) is left to "other" until a field ride shows that We4G mobile
// data leaves through it; operators.json puts We4G under cellcom.
export const ASN_TO_GROUP: ReadonlyMap<number, string> = new Map([
  [1680, "cellcom"], // NV-ASN, Cellcom Fixed Line Communication L.P
  [12400, "partner_hot"], // PARTNER-AS, Partner Communications Ltd.
  [9116, "partner_hot"], // GOLDENLINES-ASN, Partner Communications Ltd.
  [16116, "pelephone"], // Pelephone Communications Ltd.
  [21450, "partner_hot"], // MIRS-AS, HOT Mobile Ltd.
  [29310, "jawwal"], // JAWWAL
]);

export function asnGroup(asn: unknown): string {
  if (typeof asn !== "number" || !Number.isInteger(asn)) return OTHER_GROUP;
  return ASN_TO_GROUP.get(asn) ?? OTHER_GROUP;
}
