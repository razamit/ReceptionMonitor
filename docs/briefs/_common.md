# Common rules for every ReceptionMonitor helper

- Repo: the git worktree you were started in (a branch of
  /home/razamit/Projects/Utilities/ReceptionMonitor). Work and commit only there, on your
  own branch. Never push. Never touch the main checkout.
- Read first: README.md, docs/DECISIONS.md, the plan docs/plans/2026-12-21-v1-plan.md
  (read section 0, the sections your package names, and your row in section 10; do not
  read the whole plan unless needed). The plan wins over your own ideas; if it is
  wrong or impossible, say so in the report rather than silently deviating.
- Tools on this machine (Linux, no sudo): run `. ~/tools/env.sh` first. It gives JDK 21,
  Android SDK (platforms 36 and 37.0, build-tools 37.0.0, platform-tools), the Supabase
  CLI (`supabase`), node 22 and npm. Docker works. There is NO KVM, so no Android
  emulator: test Android with JVM unit tests and Robolectric. Swift runs only in Docker:
  `docker run --rm -u $(id -u):$(id -g) -e HOME=/tmp -v "$PWD":/src -w /src swift:6.4 swift test`.
  Xcode and iOS frameworks are not available; keep iOS logic in a Swift package whose
  core targets build on Linux, with Apple-only code behind `#if canImport(...)`.
- Local Supabase only (`supabase start` in the repo's `supabase/`). Only one local stack
  can run at a time on the default ports; if ports are busy, another helper owns them:
  wait a few minutes and retry, or use `supabase start` with a different project id and
  ports in your worktree's config. Stop your stack when done.
- Never create accounts, sign up, deploy, publish, or push. No Cloudflare, Netlify,
  Supabase cloud, Play or App Store actions. Local servers only.
- Never print or commit secrets. Local Supabase demo keys stay out of git.
- Writing rules for code comments, docs and reports: no em dashes, plain sentences.
- Keep files to about 500 lines; split by responsibility. Name by role: ViewModel,
  Manager, Coordinator. No views mixed with business logic.
- Commit at each stopping point with a clear message ending with:
  Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
- Report: write docs/reports/<your package id>.md in your worktree and commit it: what
  you did, the exact test commands and their results (pass counts), what failed, what
  you skipped and why, deviations from the plan, and open items. Update it at each
  stopping point. Never claim a check you did not run.
- Context: if your context passes about 60 percent, finish the current stopping point,
  update the report with "done" and "next exact step", commit, and stop.
