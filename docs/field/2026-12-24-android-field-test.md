# Android field test, second build (2026-12-24)

Build: `dist/ReceptionMonitor-field-2026-12-24-4debeb5.apk`, a debug APK of main at 4debeb5. Phone: the
owner's Android on Cellcom (decision 11). This build has no server address, so nothing is uploaded and the
upload switch does not show. The ride stays on the phone until you export it. This note replaces the one
of 2026-12-22.

## 0. What is new since the build of 2026-12-22

- **New privacy filter** (decisions 30 and 34, geometry 2026-12-20.3): turning trains, stops on the open
  track, underground stations and airport rides are cut better. My rides shows what it would publish.
- **A radio that was not read is "not read"**, and no longer counts as "no service".
- **No two ticks within one second** (ticket 0041), after the phone froze for a moment.
- **A recording that runs to the 5 hour limit** is no longer lost when the phone stalls at the last moment.
- **Withdrawing consent** says so when it could not be saved, such as on a full phone.
- To check on this ride: does the phone say "no service" in a tunnel (section 5, item 11)?

## 1. Install the APK

The file is `dist/ReceptionMonitor-field-2026-12-24-4debeb5.apk` (about 34 MB). It installs over the build of
2026-12-22 and keeps the recordings, since both are signed with the same key.

With a cable (adb):

1. On the phone: Settings, About phone, tap Build number seven times. Then Settings,
   System, Developer options, turn on USB debugging.
2. Connect the cable, accept the "Allow USB debugging" prompt.
3. On the computer: `adb install -r dist/ReceptionMonitor-field-2026-12-24-4debeb5.apk`

Without a cable (file transfer):

1. Send the APK to yourself (Drive, Telegram, email) and open it on the phone.
2. Android asks to allow installs from that app ("Install unknown apps"). Allow it for
   that app only, go back and tap Install. Play Protect may warn about an unknown
   developer: tap "Install anyway". You can turn the permission off again afterwards.

Button names below are given in English with the Hebrew label the phone shows in
Hebrew: Start ride (התחלת נסיעה), Stop (עצירה), Export (debug) (ייצוא (דיבאג)), and the
tabs Ride (נסיעה), My rides (הנסיעות שלי), Settings (הגדרות).

If an older ReceptionMonitor build is on the phone and was built on another computer,
Android refuses the update and asks you to uninstall first. Uninstalling deletes all
recordings on the phone (no backup), so export any ride you want to keep first.

## 2. Before you leave home

1. Phone Location on (quick settings tile). If it is off the Ride tab shows a red note
   with an "Open location settings" button, and Start does not record.
2. Battery saver off for the whole ride. Battery saver can switch GPS off while the
   screen is off, and then the recording ends by itself (see section 4).
3. Settings, Apps, ReceptionMonitor, Battery: set it to Unrestricted (the name differs
   by maker: "No restrictions", "Don't optimize"). On Samsung, also make sure the app is
   not in "Sleeping apps".
4. Do not swipe the app away from the recent apps list during a ride. Some phones stop
   the recorder when you do.

## 3. First open

1. The consent screen comes first, in Hebrew (English when the phone is in English; per
   app language is in Settings, Apps, ReceptionMonitor, Language). Read it, tick the box,
   tap Continue. Without the tick nothing records.
2. Tap "Start ride". A short note explains location, then Android asks. Choose
   **Precise** and **While using the app**. If you pick Approximate, the app explains
   once more and asks for Precise. If you close the system dialog with back, tap Start
   again and it asks again. Only when Android no longer shows the dialog at all ("don't
   ask again") does the app send you to its settings page.
3. A second note explains the notification; allow it so the Stop button shows in the
   notification. Denying it does not stop the ride.

## 4. On the train

- Tap Start when you board, Stop after you get off. Before Jerusalem the last stretch is
  long: press Stop only on the platform, not before.
- Sit by a window if you can; GPS inside the carriage is weak.
- **The recording can end by itself.** It stops after 15 minutes with no usable GPS fix
  on the rail line (after it had one), or after 30 minutes from Start with none at all.
  Long tunnels, a weak fix inside the carriage or battery saver can cause this. When it
  happens the phone shows an alerting notification "The recording stopped by itself"
  (ההקלטה נעצרה מעצמה), and the Ride tab shows a red card with the reason. If you are
  still on the train, tap Start ride again: the first part is saved as its own recording.
  Glance at the Ride tab about every 10 minutes, and after every long tunnel.
- You can lock the screen. Keep the phone charged if you can; under 20 percent battery the
  speed tests stop, under 10 percent (not charging) the ride ends.
- The Ride tab shows the live values. Check:
  - Recording time grows and the tick count grows by one every 5 seconds.
  - GPS accuracy and fix age. In tunnels and inside the carriage the fix is lost; that is
    expected and the filter fills those stretches in later.
  - Privacy filter line: "on the rail corridor" most of the time on the train. Off the
    corridor near home or in the station is fine. "Rail map missing" is a bug: report it.
  - Network: operator Cellcom 42502, radio (LTE or NR), display override (LTE_CA, NR_NSA).
    Compare with the status bar icon (4G, 4G+, 5G).
  - Signal: LTE RSRP, RSRQ, SINR and the 5G SS values, cell ID, PCI, band, channel, and
    the cell info age.
  - Tests: the test endpoint `rm-test.rzailabs.com` is not deployed yet, so every latency
    test shows "failed (dns)" and there are no speed results. That is expected for this
    ride; the radio values are what we test.

## 5. Device checks (from docs/reports/W10.md, W13.md and ticket 0014)

Note what you see; the export holds the numbers.

1. Every tick has radio values, also with the screen off (W10 check 1).
2. Cell info age with the screen on and off: the median and the worst. Above about 10 s
   with the screen off is a finding (W10 check 2, plan risk 1).
3. Radio and override against the status bar icon. On 5G NSA: radio NR, override NR_NSA,
   and both LTE RSRP and 5G SS-RSRP present? (W10 check 3, ticket 0014 items 1 and 2.)
4. If you have a field test app or the service menu, compare RSRP, RSRQ, SINR, PCI, band
   and channel at the same moment (W10 check 4).
5. Operator 42502, SIM operator, roaming no. With a second SIM or eSIM, switch the data
   SIM during a recording and check the values follow (W10 check 5).
6. Default network with Wi-Fi on and off, such as station Wi-Fi (W10 check 6).
7. Airplane mode for a minute: in service "no", radio NONE, ticks keep coming (W10
   check 7).
8. How often signal values go missing with the screen off: ticks with a radio but no
   RSRP, or no 5G SS values on a steady 5G signal (ticket 0014 item 4 and the re-check
   note).
9. Mobile data off for a minute: tests become `no_network`. With a VPN app on, note what
   the tests show (W13 device checks).
10. With a cable, after the ride: `adb logcat -d | grep -iE "telephony|RadioSampler"`
    shows no SecurityException (W10 check 8).
11. A long tunnel, such as before Jerusalem: note the time you go in and out, and whether the status bar
    shows no signal. Then the same with the train's Wi-Fi on and Wi-Fi calling on, if the phone has it. The
    export should say `in_service: false` for those ticks. If the radio is missing there, or it stays in
    service, that is ticket 0044.

## 6. Export and send the ride

1. Open the "My rides" tab. Each finished recording shows its length, ticks, how it
   ended, and what the privacy filter kept: rides, km, samples and stations. "No
   station-to-station ride found" means nothing would have been uploaded.
2. Stop the ride first; then tap "Export (debug)" on it. You can export the outbound ride
   while the return ride records: a failed export shows a message and never stops the
   recording. The share sheet opens with a zip
   `ride-xxxxxxxx.zip`. Send it to yourself only (Saved Messages, your own email, Drive).
   It holds your raw GPS trace.
3. Inside the zip: `raw_ticks.jsonl` (every tick as stored), `recording.json` (summary,
   end reason, Android SDK level and the recording thresholds), `filter_result.json`
   (what the filter decided per leg), `filter_trace.json` (per tick: on, off or no_fix,
   and whether the fix was usable), and `upload/ride_N.json` (the exact samples and
   header that the upload would send, without the ride ID and code that the upload adds
   later). The raw files are written even when the filter fails; then
   `filter_error.txt` holds the error text instead of the filter files.
4. Raw ticks are deleted from the phone 7 days after the ride. Export before that.
   "Delete" removes a recording from the phone at once.

## 7. If something goes wrong

- The ride stops by itself: note the time and the reason (notification, Ride tab, and
  "Ended" in My rides), then tap Start ride again if you are still on the train.
  "Stopped by the system" means the phone killed the service: check section 2 again.
- No notification at all when a ride stops: the notification permission was denied.
  The Ride tab still shows the red card.
- The app crashes: with a cable, `adb logcat -d > crash.txt` right after, and send it.
- Withdraw consent in Settings stops a running recording and blocks new ones until you
  agree again.
