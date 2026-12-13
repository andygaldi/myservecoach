---
name: release
description: Merge develop into main and cut a versioned release tag. Use when ready to ship a stable release.
---

# Release

## 1. Determine the version

If a version tag was passed as an argument (e.g. `/release v0.2.0`), use it. Otherwise, show the user the last few tags and ask what the next version should be:

```bash
git tag --sort=-version:refname | head -10
```

Follow semantic versioning:
- **Patch** (`v0.x.y+1`): bug fixes only
- **Minor** (`v0.x+1.0`): new features, backwards-compatible
- **Major** (`v1.0.0`): breaking changes or major milestone

## 2. Verify the working tree and show what will ship

```bash
git status                        # must be clean
git log --oneline main..develop   # commits being released
```

Summarize the commits for the user before proceeding. If the working tree is dirty, stop and ask them to commit or stash first.

## 3. Set the app version

The iOS app's version lives in `MyServeCoach/MyServeCoach.xcodeproj/project.pbxproj`. Check the current values:

```bash
git checkout develop
grep -n "MARKETING_VERSION\|CURRENT_PROJECT_VERSION" MyServeCoach/MyServeCoach.xcodeproj/project.pbxproj
```

In every build configuration, set `MARKETING_VERSION` to the release version without the `v` (for example `0.3.0`), and raise `CURRENT_PROJECT_VERSION` by one. The first release that runs this step, `v0.3.0`, sets `0.3.0` and raises the build from `1` to `2`. Commit on develop before merging, so the release commit on main carries the version:

```bash
git commit -am "chore: set the app version to <version>"
git push origin develop
```

## 3b. Refresh the walkthrough video

Skip this step when no app code changed since the last video. The README's video line carries a comment naming the release the video was filmed for, `<!-- walkthrough: vX.Y.Z -->`:

```bash
git diff --quiet <that release>..HEAD -- MyServeCoach/MyServeCoach && echo "no app changes: skip"
```

Otherwise, on the version branch (the one whose pull request sets the app version into develop), with the Simulator's iOS 26.4 runtime, Homebrew ffmpeg and gh 2.99 or later (`brew upgrade gh`) installed, and `BackendConfig.swift` pointing at this Mac's address:

```bash
scripts/walkthrough.sh --pr <version pull request number>
```

The script films the app, edits the video and attaches it to the pull request. Open the pull request's description and copy the `https://github.com/user-attachments/assets/...` link it now holds. In the README, replace the existing video link line with the new link on a line of its own. Replace the existing `<!-- walkthrough: ... -->` comment with `<!-- walkthrough: <version> -->`; keep only that one comment, never add a second. Update the version in the sentence `This walkthrough shows vX.Y.Z in the iOS Simulator` to `<version>`. Commit the README change on the version branch. Watch the video once before merging: it shows the captain's serve, and it must be a behind-the-server clip.

## 4. Merge develop → main

```bash
git checkout main
git pull origin main
git merge --no-ff develop -m "Release <version>"
```

## 5. Tag the release

```bash
git tag -a <version> -m "Release <version>"
```

## 6. Push main and the tag

```bash
git push origin main
git push origin <version>
```

## 7. Return to develop and sync with main

```bash
git checkout develop
git merge main --no-edit
```

This fast-forwards develop to include the release merge commit so both branches stay at the same point.
