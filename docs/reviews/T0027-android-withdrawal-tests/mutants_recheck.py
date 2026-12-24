#!/usr/bin/env python3
"""T0027 Android withdrawal review, re-check of the fix round (57027dd).

One break at a time, then the tests of the change and the review's. Run from the repo root
after copying the Review*.kt files of this folder into
android/app/src/test/kotlin/com/rzailabs/receptionmonitor/upload/. Each break is put in,
tested and taken out again with git checkout. Gradle runs under the shared lock.

The first four are the breaks of the first round that no test of the change caught
(findings 2 to 4). The rest are new, about the retry inside the app.
"""
import glob, os, re, subprocess, sys

MAIN = "android/app/src/main/java/com/rzailabs/receptionmonitor/"
S, C, R = MAIN + "upload/UploadSettings.kt", MAIN + "upload/UploadCoordinator.kt", MAIN + "upload/UnsavedRetry.kt"

MUTANTS = {
    "m01-note-result-dropped": (S, "putBoolean(KEY_WITHDRAWN, true).commitOrThrow()", "putBoolean(KEY_WITHDRAWN, true).commit()"),
    "m02-no-run-asked-after-failed-switch": (C, "            settings.setEnabled(on)\n        } finally {\n            retry.ask()\n            schedule()\n        }\n", "            settings.setEnabled(on)\n        } finally {\n            retry.ask()\n        }\n        schedule()\n"),
    "m03-settings-lock-removed": (S, "    @Synchronized\n    fun ", "    fun "),
    "m09-store-lock-removed": (S, "    @Synchronized\n    override fun ", "    override fun "),
    "m11-retry-writes-off-without-asking-the-flag": (S, "        if (!switchOffUnsaved) return\n        store.setEnabledSince(null)\n", "        store.setEnabledSince(null)\n"),
    "m12-retry-does-not-look-at-the-withdrawal-note": (C, "unsaved = { settings.switchOffUnsaved || settings.withdrawalPending }", "unsaved = { settings.switchOffUnsaved }"),
    "m13-first-failure-ends-the-loop": (R, "            } catch (e: Exception) {\n                // Still unsaved: the loop goes on.\n            }\n", "            } finally {\n            }\n"),
    "m14-retry-saves-the-switch-and-drops-no-rides": (C, "            finishSwitchingOff()\n            // For the owed deletes", "            settings.saveSwitchOff()\n            // For the owed deletes"),
    "m17-saved-on-leaves-the-old-off-waiting": (S, "            store.setEnabledSince(wallMs())\n            switchOffUnsaved = false\n", "            store.setEnabledSince(wallMs())\n"),
}
TESTS = ["WithdrawalNotSavedTest", "SwitchNotSavedTest", "WithdrawFailedScreenTest", "SwitchFailedScreenTest",
         "ConsentViewModelTest", "UploadSettingsTest", "UploadSettingsLockTest", "UnsavedRetryTest", "UnsavedRetryAppTest",
         "WithdrawalTest", "RecheckWithdrawalTest", "Review*"]
RESULTS = "android/app/build/test-results/testDebugUnitTest"


def run(name):
    for f in glob.glob(RESULTS + "/*.xml"):
        os.remove(f)
    cmd = ["flock", "/tmp/rm-heavy.lock", "./gradlew", "--no-daemon", "--max-workers=2", ":app:testDebugUnitTest"]
    for t in TESTS:
        cmd += ["--tests", "*." + t]
    env = dict(os.environ, REVIEW_DEPTH=os.environ.get("REVIEW_DEPTH", "4"), REVIEW_ROUNDS=os.environ.get("REVIEW_ROUNDS", "200"))
    log = subprocess.run(cmd, cwd="android", env=env, capture_output=True, text=True)
    open("/tmp/t0027rc-%s.log" % name, "w").write(log.stdout + log.stderr)
    xmls = glob.glob(RESULTS + "/*.xml")
    if not xmls:
        return "NO RESULTS (does it compile? see the log)"
    theirs, mine, total = [], [], 0
    for f in xmls:
        text = open(f).read()
        cls = re.search(r'testsuite name="[\w.]*\.(\w+)"', text).group(1)
        for case in re.finditer(r'<testcase name="([^"]+)"[^>]*?(/>|>(.*?)</testcase>)', text, re.S):
            total += 1
            if case.group(3) and ("<failure" in case.group(3) or "<error" in case.group(3)):
                (mine if cls.startswith("Review") else theirs).append(cls + "." + case.group(1))
    return "%d tests, caught by the change's tests: %d %s, by the review's: %d %s" % (total, len(theirs), theirs, len(mine), mine)


for name in sys.argv[1:] or ["clean"] + list(MUTANTS):
    if name == "clean":
        print(name, "->", run(name), flush=True)
        continue
    path, old, new = MUTANTS[name]
    text = open(path).read()
    if old not in text:
        print(name, "-> NOT APPLIED, the text is not there", flush=True)
        continue
    try:
        open(path, "w").write(text.replace(old, new))
        print(name, "->", run(name), flush=True)
    finally:
        subprocess.run(["git", "checkout", "--", path], check=True)
