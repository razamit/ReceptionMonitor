# 0049: one gps fix that jumps along the track keeps the whole ride from being published

Status: open. Owner: the server checks (C4), after the first real recordings.
Source: docs/reports/W0025.md, section S7b, "The 85 quarantined honest rides of seed 7001".

## Symptom
A phone delivers one fix that lies some hundred metres farther along the track, with a good accuracy. The
privacy filter keeps it, because it is on the track. The step to it, or from it, is faster than 60 m/s,
so the server check C4 quarantines the ride: it is stored and not published.

## Evidence
- 1,000 generated honest rides (`run_model_cases.py honest`, seed 7001): 85 quarantined, all by C4 and all for a
  step above 60 m/s. In 81 of them the cause is the generator's fault "outlier": 1 to 3 fixes moved 300 to
  3,000 m along the track (79 rides), or sideways onto another stretch of track (2 rides).
- The other 4 come from a gap in the generator's route (ticket 0009), not from a phone.
- The generator puts outliers into 35 percent of its recordings by choice. So 81 of 1,000 is no forecast for
  real rides. How often a real phone does this is not known.
- At 40 m/s and a sample every 5 s, an error of about 100 m along the track is enough.

## Why it matters
An honest ride is missing from the public data because of one bad fix.

## Scope to decide
Look at real recordings first: how often does a step above 60 m/s occur? If it does, choose where to act: the
privacy filter drops such a fix, or C4 allows a small number of them, or it stays as it is. Nothing is
changed by W0025.
