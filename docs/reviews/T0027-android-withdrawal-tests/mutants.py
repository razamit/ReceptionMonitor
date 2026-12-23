#!/usr/bin/env python3
"""T0027 Android withdrawal review: one break of the change at a time, then the tests.

Run from the repo root after copying the Review*.kt files of this folder into
android/app/src/test/kotlin/com/rzailabs/receptionmonitor/upload/. Each break is put in,
tested and taken out again with git checkout. Gradle runs under the shared lock.
"""
import glob, os, re, subprocess, sys

MAIN = "android/app/src/main/java/com/rzailabs/receptionmonitor/"
S, C, A = MAIN + "upload/UploadSettings.kt", MAIN + "upload/UploadCoordinator.kt", MAIN + "ui/MainActivity.kt"
M, V = MAIN + "consent/ConsentManager.kt", MAIN + "ui/UploadsViewModel.kt"

MUTANTS = {
    "m01-note-result-dropped": (S, "putBoolean(KEY_WITHDRAWN, true).commitOrThrow()", "putBoolean(KEY_WITHDRAWN, true).commit()"),
    "m02-no-run-asked-after-failed-switch": (C, "        try {\n            settings.setEnabled(on)\n        } finally {\n            schedule()\n        }\n", "        settings.setEnabled(on)\n        schedule()\n"),
    "m03-settings-lock-removed": (S, "    @Synchronized\n    fun ", "    fun "),
    "m04-switch-not-held-during-unsaved-withdrawal": (A, "if (!on || consentViewModel.mayEnableUploads()) uploadsViewModel.setEnabled(on)", "uploadsViewModel.setEnabled(on)"),
    "m05-flag-set-after-the-note": (M, "        withdrawalUnsaved = true\n        first()\n", "        first()\n        withdrawalUnsaved = true\n"),
    "m06-always-the-dialog-for-on": (V, "if (switchOffUnsaved()) SwitchNotSaved.OFF else SwitchNotSaved.ON", "SwitchNotSaved.ON"),
    "m07-retry-flag-cleared-before-write": (S, "        store.setEnabledSince(null)\n        switchOffUnsaved = false\n", "        switchOffUnsaved = false\n        store.setEnabledSince(null)\n"),
    "m08-failed-note-removal-not-reported": (S, "            prefs.edit().putBoolean(KEY_WITHDRAWN, true).commit()\n            throw e\n", "            prefs.edit().putBoolean(KEY_WITHDRAWN, true).commit()\n"),
    "m09-store-lock-removed": (S, "    @Synchronized\n    override fun ", "    override fun "),
    "m10-consent-screen-before-the-write": (M, "        store.setAcceptedVersion(null)\n        _granted.value = false\n", "        _granted.value = false\n        store.setAcceptedVersion(null)\n"),
}
TESTS = ["WithdrawalNotSavedTest", "SwitchNotSavedTest", "WithdrawFailedScreenTest", "SwitchFailedScreenTest",
         "ConsentViewModelTest", "UploadSettingsTest", "WithdrawalTest", "RecheckWithdrawalTest", "Review*"]
RESULTS = "android/app/build/test-results/testDebugUnitTest"


def run(name):
    for f in glob.glob(RESULTS + "/*.xml"):
        os.remove(f)
    cmd = ["flock", "/tmp/rm-heavy.lock", "./gradlew", "--no-daemon", "--max-workers=2", ":app:testDebugUnitTest"]
    for t in TESTS:
        cmd += ["--tests", "*." + t]
    env = dict(os.environ, REVIEW_DEPTH=os.environ.get("REVIEW_DEPTH", "4"))
    log = subprocess.run(cmd, cwd="android", env=env, capture_output=True, text=True)
    open("/tmp/t0027rev-%s.log" % name, "w").write(log.stdout + log.stderr)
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
    return "%d tests, caught by the change's tests: %d %s, by the review's: %d %s" % (total, len(theirs), theirs[:3], len(mine), mine[:3])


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
