# Owner checklist for the consoles

Draft for W29 S1. Nothing here was done. Each step needs the owner (decision 16: existing accounts). Order follows plan section 9 and the work package order: the consent text (W31), the privacy page and deletion must be live before any outside tester gets a build.

## Before either console

- [ ] W00 final check of the package and bundle ID `com.rzailabs.receptionmonitor` and the app name. IDs cannot change after the first upload.
- [ ] Hostnames fixed (decision 14), so the privacy, deletion and support URLs below exist.
- [ ] Privacy contact mailbox exists (`privacy@rzailabs.com` is a placeholder in `docs/store/privacy/en.md`).
- [ ] Privacy page live in Hebrew and English (W31, `docs/store/privacy/`).
- [ ] Decide the lawyer revisit before the public store release (decision 15); it sits before W29 S3.
- [ ] Re-read `data-safety.md` and `apple-privacy-label.md` against the final `schema/disclosure.json`.

## Google Play Console

- [ ] Create the app: name, default language (Hebrew or English; the listing has both), App, Free. Countries: Israel only.
- [ ] Store listing: paste from `listing/en.md` and `listing/he.md` (add Hebrew as a translation). Upload icon, feature graphic and phone screenshots (W25).
- [ ] App content, Privacy policy: the site privacy page URL.
- [ ] App content, Data safety: answer from `data-safety.md`. Add the data deletion URL.
- [ ] App content, Foreground service permissions: type Location, paste `play-foreground-service.md`, upload the video from its shot list.
- [ ] App content, Location permissions declaration (fine location, category Network diagnostics): paste `play-location-declaration.md`. Read the live form first. If the category is missing or reads differently, stop and tell the planner.
- [ ] App content: Ads (none), Target audience (18 and over), Content rating questionnaire, News app (no), Government app (no), Financial features (none), Health (none).
- [ ] Check that the closed test rule (12 testers for 14 days) does not apply to the existing account (plan section 9, W00).
- [ ] A closed test with outside testers is real collection. Only after the consent text, privacy page and deletion are live.
- [ ] Sign the release with Play App Signing; upload the AAB (W29 S2 build).

## Apple Developer and App Store Connect

- [ ] Register the bundle ID with the Background Modes capability, location updates.
- [ ] Create the app record: name, primary language, SKU, bundle ID. Availability: Israel only.
- [ ] Listing: paste from `listing/en.md` and `listing/he.md` (App Store section): subtitle, promotional text, description, keywords, support and marketing URLs.
- [ ] App Privacy: answer from `apple-privacy-label.md`. It must match the privacy manifest in the build.
- [ ] Age rating questionnaire. Set 18+ if the form allows it, or the lowest rating that fits and rely on the in-app 18 or older checkbox.
- [ ] Privacy policy URL.
- [ ] App Review Information: paste `app-review-notes.md`, fill the contact name, phone and email, sign-in not required.
- [ ] Decide whether a reviewer outside Israel needs a demo (a short video, or a debug demo mode). Without it the app uploads nothing from outside the rail line, which a reviewer may read as broken.
- [ ] Upload the build (W29 S2, needs the Mac and Xcode), choose it for the version, submit. TestFlight external testers need the same consent, privacy and deletion readiness as the Play closed test.
- [ ] Screenshots at the sizes the console lists.

## After submission

- [ ] Record the result and any reviewer questions in `docs/PROGRESS.md`.
- [ ] If a store rejects the background or location use, do not add background location to get around it. Report to the planner (decision 2).
