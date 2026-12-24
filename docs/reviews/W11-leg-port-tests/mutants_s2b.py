"""Review S2b: eight mutants of the port behind a switch, in a copy of android/ (never in the repo).

  python3 mutants_s2b.py apply <copy of android>    # adds Mut.kt, the switches and the tasks mut0..mut8
  python3 mutants_s2b.py report <copy of android>   # after the Gradle run: failures per mutant

Run in the copy (mut0 has every switch off):
  flock /tmp/rm-heavy.lock ./gradlew --no-daemon --max-workers=2 --continue \
    :core-privacy:mut0 --tests '*Test' :core-privacy:mut1 --tests '*Test' ... :core-privacy:mut8 --tests '*Test'
Each task runs the 836 stored cases and the unit tests (not PropertyTest, not the probes).
"""
import glob, os, re, sys
import xml.etree.ElementTree as ET

SRC = "core-privacy/src/main/kotlin/com/rzailabs/receptionmonitor/privacy/"
NAMES = {
    1: "F6 start: S1 named by F7 does not move inward when the next tick is over 300 m away (one_station)",
    2: "F6 end: Sn named by F7 does not move inward (one_station)",
    3: "shortest path: a path of equal length replaces the one found first",
    4: "track stop without the test that the groups on both sides have one direction",
    5: "track stop without the test of the gap between its on fixes",
    6: "track stop without the test that every on fix is on one line",
    7: "train step inside a station without the limit of the F4 fix gap",
    8: "train steps: the two moving fixes as one step, not every step between them",
}
EDITS = {
    "StationClipper.kt": [
        ("        var s1 = touchedByF7(start, start?.ticks?.first()) ?: touch.firstOrNull { it != null } ?: return null\n",
         "        val f7s = touchedByF7(start, start?.ticks?.first())\n        var s1 = f7s ?: touch.firstOrNull { it != null } ?: return null\n"),
        ("            val next = (a + 1 until n).firstOrNull { touch[it] != null } ?: return null\n",
         "            if (Mut.on == 1 && f7s != null) return null\n            val next = (a + 1 until n).firstOrNull { touch[it] != null } ?: return null\n"),
        ("        var sn = touchedByF7(end, end?.ticks?.last())\n            ?: (n - 1 downTo a + 1)",
         "        val f7e = touchedByF7(end, end?.ticks?.last())\n        var sn = f7e\n            ?: (n - 1 downTo a + 1)"),
        ("            sn = (b - 1 downTo a + 1).firstNotNullOfOrNull { touch[it] } ?: return null\n",
         "            if (Mut.on == 2 && f7e != null) return null\n            sn = (b - 1 downTo a + 1).firstNotNullOfOrNull { touch[it] } ?: return null\n"),
    ],
    "TrackGraph.kt": [
        ("                if (du + w < dist[v]) {", "                if (du + w < dist[v] || (Mut.on == 3 && du + w == dist[v] && !done[v])) {"),
    ],
    "TrainStretches.kt": [
        ("                    ofA.last().direction == ofB.first().direction && trackStop(",
         "                    (Mut.on == 4 || ofA.last().direction == ofB.first().direction) && trackStop("),
        ("        if (between.zipWithNext().any {", "        if (Mut.on != 5 && between.zipWithNext().any {"),
        ("            if (f.pos.line != line || f.d > limit) return false", "            if ((Mut.on != 6 && f.pos.line != line) || f.d > limit) return false"),
        ("        if (seconds > p.f4MaxFixGapS) return false", "        if (Mut.on != 7 && seconds > p.f4MaxFixGapS) return false"),
        ("(a until b).all { trainStep(fx[it], fx[it + 1]) }",
         "(if (Mut.on == 8) trainStep(fx[a], fx[b]) else (a until b).all { trainStep(fx[it], fx[it + 1]) })"),
    ],
}
TASKS = '''
for (m in 0..8) tasks.register<Test>("mut$m") {
    testClassesDirs = sourceSets["test"].output.classesDirs
    classpath = sourceSets["test"].runtimeClasspath
    systemProperty("mut", m.toString())
    ignoreFailures = true
    filter { excludeTestsMatching("*PropertyTest*"); excludeTestsMatching("*ProbeTest*") }
    val dir = layout.buildDirectory.dir("mut$m").get().asFile
    workingDir = dir
    doFirst { File(dir, "build").mkdirs() }
}
'''

def apply(root):
    with open(os.path.join(root, SRC, "Mut.kt"), "w") as f:
        f.write('package com.rzailabs.receptionmonitor.privacy\n\n/** Review switch: the number of the mutant that is on, 0 for none. */\n'
                'internal object Mut {\n    val on: Int = System.getProperty("mut")?.toIntOrNull() ?: 0\n}\n')
    for name, edits in EDITS.items():
        path = os.path.join(root, SRC, name)
        text = open(path).read()
        for old, new in edits:
            assert text.count(old) == 1, (name, old)
            text = text.replace(old, new)
        open(path, "w").write(text)
    build = os.path.join(root, "core-privacy/build.gradle.kts")
    text = open(build).read()
    if "mut$m" not in text:
        open(build, "w").write(text + TASKS)

def report(root):
    for m in range(9):
        failed, total = [], 0
        for x in sorted(glob.glob(os.path.join(root, f"core-privacy/build/test-results/mut{m}/TEST-*.xml"))):
            for case in ET.parse(x).getroot().iter("testcase"):
                total += 1
                if case.find("failure") is not None or case.find("error") is not None:
                    failed.append(case.get("classname").split(".")[-1] + "." + case.get("name"))
        ff = os.path.join(root, f"core-privacy/build/mut{m}/build/fixture-failures.txt")
        ids = [l.split(":")[0] for l in open(ff).read().splitlines() if l.strip()] if os.path.exists(ff) else None
        fam = {}
        for i in ids or []:
            k = re.sub(r"[-_]?\d+$", "", i)
            fam[k] = fam.get(k, 0) + 1
        print(f"mut{m}: {total} tests, stored cases failing: {'?' if ids is None else len(ids)} {fam if fam else ''}")
        print("   failing tests:", ", ".join(failed) or "none", "|", NAMES.get(m, "all switches off"))

if __name__ == "__main__":
    {"apply": apply, "report": report}[sys.argv[1]](sys.argv[2])
