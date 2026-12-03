# Phase P7f — Plan (piece 1)

1. Add `App/Theme/Theme.swift` and the bundled font under `App/Resources/Fonts/` with its license.
2. Register the font and apply the appearance in `MyServeCoachApp.init`.
3. Set the asset accent color (day and dark) and the `.tint` on `ContentView`.
4. Restyle `VideoSourceSelectionView` with the new pieces.
5. Add `ThemeTests` (contrast of the approved pairs, font resolves).
6. Roadmap text and this folder.

## Piece 2

7. Add `themedScreen`, `themedRow` and `scoreboard` helpers to `Theme`; restyle the remaining 23 view files (lists, history, assessment, comparison, camera controls, banners, empty/error/loading states).
8. Severity and ideal-indicator overlay colors now come from `Theme` (`major`, `minor`, `good`).
