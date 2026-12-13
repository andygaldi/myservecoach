# Phase P7k part 1 — Requirements (pro timing standards)

## Goal

Numbers for how pros time a serve, so part 2 can grade a player's timing in Assessment. Part 1 adds a tool and a numbers file and changes no app or rule behavior (Linear MYS-86).

## Scope

- A tool, `backend/tools/pro_timing_standards.py`, reads the 2024 US Open 3D serves (git-ignored, read by `us_open_serves.py`) with the body-placed events of MYSE-74, and writes `backend/pros/standards/timing.json`.
- Standards are split by tour (men, women) and gather style. Pinpoint: the back foot's ankle comes within 0.35 torso lengths of the front's in the behind image 0.3 s or more before contact. Late: it arrives later than that.
- Six measures, in seconds: back foot arrival before contact, toss release to trophy pose, trophy pose to racket drop, toss release to contact, shoulders starting to turn before contact, and shoulders start minus leg drive start.
- Each band is the 10th to 90th percentile of pro medians (pros with 10 or more serves in that group), widened to at least one pose (0.067 s, the app samples 15 poses a second).
- The file holds numbers only and credits the dataset's authors (Wang et al., University of Virginia) under CC BY 4.0.
- Step zero: each measure's error against hand labels on the 20 labeled pro serves and the 18 labeled behind-server serves, and whether the tours differ by more than that error.

## Decisions from the captain (MYSE-81)

- Standards start at the toss release: US Open clips cover the 0.4 s before release in only 117 of 3,336 serves.
- Bands are never narrower than the measuring error (one pose).
- No app or rule change; the numbers file is not read by the app until part 2.

## Interpretation calls

- Leg drive start is the trophy pose, as in MYSE-81's measuring. Shoulders start turning where the shoulder line is most turned away from the net between release and contact.
- A serve whose feet are already within 0.35 torso lengths 0.4 s before release, or never come within it, has no back foot arrival. It joins neither style and is counted in the file's `left_out`.

## Out of scope

Reading the file in the engine, the `timing_comparison` response, iOS (part 2); the open-side view; open-side pro standards.
