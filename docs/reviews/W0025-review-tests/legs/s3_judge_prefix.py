"""S3: the verdict of older_filters.judge on made-up answers, and what it does when its inputs are wrong.
No database: judge() is a pure function of the ride's name, the predicates and the outcome."""
import os, pathlib, sys
REPO = os.environ.get("RM_REPO") or str(pathlib.Path(__file__).resolve().parents[4])
sys.path.insert(0, f"{REPO}/supabase/harness")
import older_filters as o
ride = {"case": "g0001", "ride": 0}
known = {"case": "g0278", "ride": 0}
stay = {"stay": {"x": 200}}
zone = {"slow into a zone": [(30.0, "zone", 1.0, (5, 9))]}
rows = [
  ("a condemned ride that is taken", o.judge("2205a57^", ride, stay, "accept"), "FAIL"),
  ("a condemned ride that is quarantined", o.judge("2205a57^", ride, stay, "soft"), "FAIL"),
  ("a condemned ride that is refused", o.judge("2205a57^", ride, stay, "hard"), "refused"),
  ("a listed ride, taken, with its listed fault", o.judge("2205a57^", known, zone, "accept"), "allowed"),
  ("a listed ride with a second fault", o.judge("2205a57^", known, {**zone, **stay}, "accept"), "FAIL"),
  ("a listed ride under the third filter, which lists nothing", o.judge("f7648b7", known, zone, "accept"), "FAIL"),
  ("a listed ride that is quarantined", o.judge("2205a57^", known, zone, "soft"), "FAIL"),
  ("a slow end as the only fault, taken", o.judge("2205a57^", ride, zone, "accept", 10), "allowed"),
  ("a slow end, quarantined", o.judge("2205a57^", ride, zone, "soft", 10), "FAIL"),
]
for name, got, want in rows:
    print(f"{'ok  ' if got == want else 'DIFF'} {name}: {got}")
