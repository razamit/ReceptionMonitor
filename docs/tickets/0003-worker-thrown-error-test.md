# 0003 No Worker test for the thrown-error path

Status: open. Filed 2026-12-21 from review W01-W08, note 13.

## Symptom

`worker/src/index.ts` catches any error in `route` and returns an empty 500. No test
drives that path.

## Evidence

Review `docs/reviews/W01-W08-review.md`, note 13. `worker/test/routes.test.ts` has no
case that makes a handler throw.

## Why it matters

A change that leaks error detail or a stack trace in the 500 body, or logs it, would
pass the tests. Low risk: not reachable in a harmful way on Cloudflare today.

## Scope to decide

Add a test that makes a handler throw (for example a body stream that errors) and
asserts an empty 500 with no extra headers, or accept the gap.
