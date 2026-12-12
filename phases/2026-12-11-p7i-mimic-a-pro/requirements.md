# Phase P7i — Requirements (Mimic a Pro, 2D)

Source: the P7i section of `specs/roadmap.md`, and the approved movement plan that split it into parts 2 to 7 and P7k. This triad is written with part 2 (Linear MYS-72); each later part adds to `plan.md` and `validation.md` when it starts.

## Goal

Let a Pro 2D player pick a professional to mimic. Each pro is a profile of target bands measured from their footage. Results show how far the player's serve is from that pro at each checkpoint, and later how each stretch of movement compares. Standard (today's rules, no pro) stays the default. Lite does not change.

## Decisions from the captain

- Skeleton points and numbers only ship; pro footage never enters git.
- Pros first: Carlos Alcaraz (right-handed) and Ben Shelton (left-handed, footage mirrored). Pros are offered from court-level footage; US Open pros join in part 7, from the toss release on, behind view only.
- Only Alcaraz's 2026 motion counts.
- Distances are in torso lengths.
- Bands are never narrower than the measuring error (one sampled frame early or late).
- Grades read the session median, not a single serve.
- Behind the server comes first; the open side joins each part when side-on footage arrives (MYS-76).
- Careful review for parts 2, 3, 6 and P7k part 2.
- Part 2 stops before any app screen if fewer than 2 checkpoints separate the pros. That stop covers checkpoint positions only; part 6 has its own check.

## Part 2 scope (MYS-72)

- `backend/tools/pro_profile.py`, reusing `analyze_angles.py`'s metric code and its labeled-frame lookup (`nearest_frame`).
- `backend/pros/<pro_id>.json` per pro: name, source handedness, mirrored flag, footage dates; per view and rule id the sample size, median, spread, match band, close band and an included flag; per phase a median skeleton in torso units.
- Two serves per pro per view are held out of every fit (the labels' `held_out` flag).
- Step-zero report: each pro's median and band per checkpoint and which checkpoints separate the pros.
- Tests with realistic fixtures, each shown failing against broken code.

## Out of scope for part 2

Any rule change, engine or API change, iOS change, open-side profiles (no side-on footage with 10 serves per pro), movement curves (part 6), pro video.
