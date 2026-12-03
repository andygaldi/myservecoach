# Phase P7f — Retro Tennis App Design — Requirements

## Scope

Give the app a retro tennis look: court colors, a vintage display font and a few tennis details, in a day and a night-court version that follows the phone. The captain asked for "more of a retro tennis theme with tennis colors and fonts".

## In Scope (piece 1 of 3)

- `Theme` color tokens (Grass court palette, day/night pairs), bundled Fraunces display font, court-card border, stripe divider and ball emblem in `App/Theme/`.
- App accent color and tab bar, segmented controls and navigation title themed once at launch.
- Home (`VideoSourceSelectionView`) restyled to the approved Claude Design draft.

## Out of Scope

- Other screens and overlay colors (piece 2), app icon and launch screen (piece 3).
- Any change to behavior, wording or saved data.

## Key Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Palette | Grass court | Captain's pick from the MYSE-32 preview. |
| Display font | Fraunces, heavy, soft axis on | Captain's pick; one open-license variable file. |
| Dark mode | Night-court version following the phone | Captain's pick. |
| Icon | Idea A, ball and stripes | Captain's pick on the drafts card. |
| Lite files | Look changes only | Explicit exception to the Pro-leaves-Lite-alone rule. |
| Tab bar | Native tab bar, themed | The draft's floating pill is not available with `TabView`; a custom bar would change navigation behavior. |
