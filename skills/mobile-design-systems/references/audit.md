# Design-System Audit & Migration

Use this when inheriting a mobile codebase or converting ad-hoc screens into a real design system.

## Locate the system before judging it

Look for the real sources of truth:

- Expo/RN: `src/theme`, `theme/`, `global.css`, NativeWind/Unistyles config, component library.
- Flutter: `lib/config/theme`, `core/theme`, `ThemeData`, `ThemeExtension`.
- Android: `ui/theme`, Compose `Color.kt`, `Type.kt`, `Theme.kt`, Material3 theme builder output.
- iOS: asset catalogs, semantic color sets, `Font` helpers, design tokens module/package.
- Shared packages: `core/designsystem`, `core/ui`, design-system module.

The default template may not have a `src/` directory. Do not assume absence of `src/` means absence of tokens.

## Token coverage audit

Approximate commands:

```bash
# Hard-coded colors
rg -n "#[0-9a-fA-F]{3,8}|Color\(0x|UIColor\(red|Color\(red|ARGB|rgb\(" .

# Raw typography sizes
rg -n "fontSize\s*:|Font\.system\(size|fontSize\s*=|\.sp\b|textScaler" .

# Magic spacing
rg -n "padding\s*[:=]|EdgeInsets\.|Modifier\.padding|insets|margin\s*[:=]" .

# Radius/shape duplication
rg -n "borderRadius|cornerRadius|RoundedCornerShape|Radius\.circular|clipShape" .

# Legacy or ad-hoc shadows
rg -n "elevation|shadowColor|boxShadow|dropShadow|\.shadow\(" .
```

Measure coverage as percentages, not vibes:

- `token colors / total color usages`
- `token type styles / total text usages`
- `scale spacing / total spacing usages`
- `component-library usage / total interactive controls`

## Component completeness checklist

A reusable mobile component is not production-complete until it has:

- variants (`primary`, `secondary`, `destructive`, etc. as appropriate)
- sizes/density where relevant
- pressed/highlighted/ripple state
- disabled state
- loading state where relevant
- error state where relevant
- dark-mode rendering
- accessibility role/label/focus/semantics
- minimum target size
- style merging order where custom caller styles are allowed and intentionally last
- test coverage or preview/storybook coverage

## Migration order

Do not rewrite the app in one pass.

1. **Tokens first:** colors, typography, spacing, radii, motion, elevation.
2. **Typography second:** replace raw sizes with named type styles.
3. **Spacing third:** normalize layout rhythm using tokens.
4. **Colors fourth:** semantic roles first, brand accents second.
5. **One worst file completely:** prove the target pattern end-to-end.
6. **Then per-screen migration:** highest-traffic or highest-risk screens before long-tail screens.
7. **Component consolidation:** replace repeated hand-built controls with the audited component API.

Preserve behavior while migrating. Visual redesign and token migration are separate changes unless intentionally combined.

## Design QA evidence

Before accepting migration:

- screenshots in light and dark
- smallest and largest supported text sizes where feasible
- phone and wide/foldable/tablet form factor if supported
- RTL sample if localized
- keyboard-open state for forms
- release-build or high-fidelity device pass for motion/pressed states
