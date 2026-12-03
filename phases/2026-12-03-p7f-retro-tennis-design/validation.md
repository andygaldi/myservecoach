# Phase P7f — Validation (piece 1)

- `scripts/verify.sh ios`
- Home screenshots, day and night, on the iPhone 17 Pro simulator.
- Captain checks Home on an iPhone.

## Run notes

`scripts/verify.sh ios` passes, including `ThemeTests`. Home checked in day and night on the iPhone 17 Pro simulator and matches the approved drafts. Departure: the native iOS 26 tab bar already draws the floating pill, so it is themed, not rebuilt.

### Piece 2

`scripts/verify.sh ios` passes, including the new severity and scoreboard contrast test (breaking one value makes it fail). Assessment, Choose a Goal, History and error screens checked in day and night on the iPhone 17 Pro simulator. Camera screens cannot run in the simulator; the captain checks them on an iPhone. Skeleton strokes over video stay white/black for contrast on any photo.
