# 0002 ASN map holds fixed-line ASNs that can hide a Wi-Fi leak

Status: open. Filed 2026-12-21 from review W01-W08, note 10.

## Symptom

`worker/src/asn-groups.ts` maps 1680 (Netvision, Cellcom fixed line) to `cellcom` and
9116 (Golden Lines, Partner fixed line) to `partner_hot`. 47956 (XFone 018) is left to
`other` for now.

## Evidence

Review `docs/reviews/W01-W08-review.md`, note 10. Holders read on RIPEstat on
2026-12-21; which ASNs carry mobile data was not verified.

## Why it matters

If binding the probe to the cellular network fails and the request leaves through home
or station Wi-Fi on one of those ISPs, `asn_group` still agrees with the operator, so
check C5 cannot spot the leak.

## Scope to decide

In the field rides (W14, W23), record `X-Asn-Group` per operator on mobile data with
Wi-Fi off. Keep only ASNs that mobile traffic uses; drop the fixed-line ones or keep
them with a separate group. Decide whether 47956 belongs to `cellcom` (We4G).
