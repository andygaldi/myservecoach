# Phase P7k part 1 — Plan

1. `tools/pro_timing_standards.py`: per-serve measures from a serve's behind-image frames and its events (`measure_serve`); 2D body-placed events for clips with no 3D (`body_events_2d`); pro medians, bands and the standards file (`build_standards`); the dataset reader (US Open serves through `us_open_serves.read_dataset`, tour from the metadata's gender column).
2. Step zero (`--check-labels`): each labeled serve measured twice, once on hand-labeled events and once on body-placed events; the difference is the measuring error. Then the tours' difference per measure and style beside that error.
3. `backend/pros/standards/timing.json`: written by the tool, numbers and credit only.
4. `tests/test_pro_timing_standards.py`: band math, arrival and style on real fixture serves, the standards builder end to end, the file's shape and credit.
5. Step-zero report in `validation.md`; roadmap entry for P7k part 1 marked built.
