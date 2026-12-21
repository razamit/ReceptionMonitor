# 0004: apps must sanitize device_model and operator_name before upload

Status: open. Packages: W09/W12 (Android), W18/W21 (iOS).

## Symptom
The schema (commit 2372442) rejects device_model and operator_name values with
characters outside the allowed set. Probed: model `AT&T Phone`, operator
`Pelephone | Rami`, and any non-Latin model name each give a final 422 for the ride.

## Evidence
docs/reviews/W01-W08-review.md, re-check section.

## Why it matters
A rider with an unusual phone or operator label would lose every ride, silently.

## Scope to decide
Each app maps the raw value to the allowed set (replace disallowed characters, trim,
cap length) before it enters the model, with a test on these probe values. A shared
fixture list of raw to cleaned values in schema/fixtures/ would keep both apps equal.
