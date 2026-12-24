"""Review W11, S1: the reference model with F6 as the amended text asks (amended.py) on every
stored case of schema/fixtures/privacy/cases: does the amendment change a stored result?"""
import pathlib

import amended
from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import SCHEMA, bundle_path, load_params
from gen.codec import decode_case

amended.use()
params = load_params()
bundles = {}
n = changed = 0
for f in sorted((SCHEMA / "fixtures/privacy/cases").glob("*.json")):
    case = decode_case(f.read_text())
    name = case["case"]["geometry"]
    if name not in bundles:
        bundles[name] = Bundle.load(SCHEMA / "fixtures/privacy/geometry" / f"{name}.json" if name.startswith("synthetic.") else bundle_path(name))
    n += 1
    if filter_recording(case["recording"], bundles[name], params) != case["expected"]:
        changed += 1
        print("changed:", f.stem)
print(f"{n} stored cases, {changed} changed by the amended F6")
