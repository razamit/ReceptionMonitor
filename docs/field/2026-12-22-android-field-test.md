# Android field test, first ride (2026-12-22)

Build: debug APK from branch `w17a-android-field` (W17a). Phone: the owner's Android on
Cellcom (decision 11). No server is deployed, so nothing is uploaded. The ride stays on
the phone until you export it.

## 1. Install the APK

The file is `android/app/build/outputs/apk/debug/app-debug.apk` (about 34 MB).

With a cable (adb):

1. On the phone: Settings, About phone, tap Build number seven times. Then Settings,
   System, Developer options, turn on USB debugging.
2. Connect the cable, accept the "Allow USB debugging" prompt.
3. On the computer: `adb install -r android/app/build/outputs/apk/debug/app-debug.apk`

Without a cable (file transfer):

1. Send the APK to yourself (Drive, Telegram, email) and open it on the phone.
2. Android asks to allow installs from that app ("Install unknown apps"). Allow it for
   that app only, go back and tap Install. Play Protect may warn about an unknown
   developer: tap "Install anyway". You can turn the permission off again afterwards.

## 2. First open

1. The consent screen comes first, in Hebrew (English when the phone is in English; per
   app language is in Settings, Apps, ReceptionMonitor, Language). Read it, tick the box,
   tap Continue. Without the tick nothing records.
2. Tap "Start ride". A short note explains location, then Android asks. Choose
   **Precise** and **While using the app**. If you pick Approximate, the app asks again
   for Precise. If you denied twice, the app sends you to its settings page.
3. A second note explains the notification; allow it so the Stop button shows in the
   notification. Denying it does not stop the ride.

## 3. On the train

- Tap Start when you board, Stop after you get off. Before Jerusalem the last stretch is
  long: press Stop only on the platform, not before.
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

## 4. Device checks (from docs/reports/W10.md, W13.md and ticket 0014)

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

## 5. Export and send the ride

1. Open the "My rides" tab. Each finished recording shows its length, ticks, how it
   ended, and what the privacy filter kept: rides, km, samples and stations. "No
   station-to-station ride found" means nothing would have been uploaded.
2. Tap "Export (debug)" on the ride. The share sheet opens with a zip
   `ride-xxxxxxxx.zip`. Send it to yourself only (Saved Messages, your own email, Drive).
   It holds your raw GPS trace.
3. Inside the zip: `raw_ticks.jsonl` (every tick as stored), `filter_result.json` (what
   the filter decided per leg), `upload/ride_N.json` (the exact samples and header that
   the upload would send, without the ride ID and code that the upload adds later) and
   `recording.json`.
4. Raw ticks are deleted from the phone 7 days after the ride. Export before that.
   "Delete" removes a recording from the phone at once.

## 6. If something goes wrong

- The notification disappears and the ride stops by itself: note the time and the
  "Ended" reason in My rides. "Stopped by the system" means the phone killed the service.
- The app crashes: with a cable, `adb logcat -d > crash.txt` right after, and send it.
- Withdraw consent in Settings stops a running recording and blocks new ones until you
  agree again.
