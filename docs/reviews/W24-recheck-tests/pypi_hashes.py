"""Compares every --hash of tools/export/requirements.txt with the sha256 digests PyPI lists
for that exact release. Usage: python pypi_hashes.py <requirements.txt>. Exit 1 on a hash
that PyPI does not list for the named release."""
import json, re, sys, urllib.request
text = open(sys.argv[1]).read()
bad = 0
for block in re.split(r"\n(?=\S)", text):
    m = re.match(r"([A-Za-z0-9_.-]+)==([0-9.]+)", block)
    if not m:
        continue
    name, ver = m.groups()
    want = set(re.findall(r"--hash=sha256:([0-9a-f]{64})", block))
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{ver}/json", timeout=30) as r:
        files = json.load(r)["urls"]
    have = {f["digests"]["sha256"]: f["filename"] for f in files}
    unknown = want - set(have)
    sdist = [have[h] for h in want if h in have and not have[h].endswith(".whl")]
    cp312 = [have[h] for h in want if h in have and ("cp312" in have[h] or "py3-none" in have[h]) and ("manylinux" in have[h] or "none-any" in have[h]) and ("x86_64" in have[h] or "none-any" in have[h])]
    print(f"{name}=={ver}: {len(want)} hashes, {len(unknown)} unknown to PyPI, {len(sdist)} sdist, usable on cp312 manylinux x86_64: {len(cp312)}")
    bad += len(unknown)
sys.exit(1 if bad else 0)
