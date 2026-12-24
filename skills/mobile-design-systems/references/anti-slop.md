# Mobile Native-Slop Audit

Use this file when a mobile UI looks generated, web-like, or vaguely artificial. These are recurring failure modes in mobile apps produced by copying web/design-system habits onto native platforms.

## How to audit

1. Identify the source and theme directories first. Expo templates often have no `src/`; Flutter has `lib/`; Android projects often use `ui/theme/`; iOS often uses asset catalogs and semantic colors.
2. Search for hard-coded values before judging components:

```bash
# approximate searches; adapt to project language
rg -n "#[0-9a-fA-F]{3,8}|Color\(0x|UIColor\(red|ARGB|rgb\(" .
rg -n "fontSize:|Font\.system\(size|sp\b|dp\b" .
rg -n "padding:|EdgeInsets|Modifier\.padding|SafeArea|edge-to-edge" .
rg -n "borderRadius|cornerRadius|RoundedCornerShape|Radius\.circular" .
rg -n "shadow|elevation|boxShadow|dropShadow" .
```

3. Treat each finding as a question, not an automatic rewrite: sometimes a deliberate brand system or platform exception is correct.

## The 20 tells

| # | Tell | What it looks like | Correct direction |
|---|---|---|---|
| 1 | Web Modal | Centered desktop-style dialog with dimmed backdrop on a phone | Use native sheets, action sheets, full-screen flows, or contextual inline UI |
| 2 | X-Button Sheet | Hand-built sheet whose only close affordance is a custom X | Use platform sheet dismissal, swipe down, cancel/done semantics, grabber, back gesture |
| 3 | Emoji Iconography | Emoji in place of icons in tabs, buttons, menus, empty states | SF Symbols, Material Symbols, or a coherent icon family with accessibility labels |
| 4 | Purple-Gradient Hero | Generic purple/blue gradient hero card as visual identity | Establish product-specific art direction and semantic color roles |
| 5 | Floating Pill Tab Bar | Detached floating pill tab bar copied from design shots | Use platform tab bar/bottom bar unless the floating control is truly product-defining |
| 6 | Inter Everywhere | Inter/Roboto-like default applied on iOS without regard to platform type | Prefer platform typeface unless brand typography is a deliberate commitment |
| 7 | Everything Is a Card | Every row/section wrapped in cards, nested cards inside cards | Use grouped lists, separators, spacing, and hierarchy; reserve cards for independently meaningful objects |
| 8 | Shadowboxing | Heavy shadows on every component, especially in dark mode | Use platform elevation/materials; shadows sparingly and consistently |
| 9 | Wireframe Borders | 1px gray outlines around every control | Use fills, separators, semantic colors, and states; borders only when they add meaning |
| 10 | `alert()` Confirmation | Browser-like alert for ordinary destructive/confirm flows | Design inline confirmation, undo, action sheet, or contextual sheet |
| 11 | Hand-Rolled Header | Custom fake navigation bar with inconsistent back/title/safe-area behavior | Use native navigation headers or platform-primitive customizations |
| 12 | 16-Everything | One font size/spacing unit repeated everywhere | Use a real type ramp and spacing scale |
| 13 | Squish Reflex | Every touchable only scales or fades as interaction feedback | Use platform-native pressed/highlight/ripple states plus semantic feedback; `Pressable` over opacity-only hacks |
| 14 | Grand Entrance | Every screen and element animates in dramatically | Calm by default; motion proportional to frequency and importance |
| 15 | Onboarding Carousel | Multi-page swipe marketing carousel before value is proven | Use progressive disclosure, contextual setup, and one useful first-run moment |
| 16 | Cross-Platform Costume | Android app wearing iOS controls, or iOS app wearing Material ripples/cards without reason | Adopt the host platform's chrome and interaction conventions |
| 17 | Safe-Area Collision | Controls under notch, status bar, gesture area, home indicator, keyboard, or system nav | Respect safe areas/insets and test edge-to-edge behavior |
| 18 | Dark-Mode Amnesia | Hardcoded white surfaces, illegible images/logos, black text on dark, shadows copied to dark | Design dark tokens and asset variants alongside light |
| 19 | Spinner Blink | Spinner flashes for every fetch; loading and empty states collapse into one | Use skeleton/placeholder for predictable layouts; distinguish first-load, refreshing, offline, empty, and error |
| 20 | Keyboard Blindness | Form hidden behind keyboard, inputAccessory behavior wrong, focus jumps lost | Use platform keyboard avoidance/controller; test focus order, return keys, scroll visibility, and dismissal |

## Additional generated-app tells

- Chat/conversation skeleton copied into every product regardless of domain.
- Neobank/finance home template reused for unrelated apps.
- Paywall or sign-in wall appearing before any value or trust is established.
- A bottom sheet used as a universal replacement for navigation design.
- Cards, gradients, and blur stacked together because each individually looked premium.
- No governing visual asset or motif repeated across icon, launch screen, empty state, and key surfaces.

## When not to fix a tell

Do not flatten a deliberate, coherent brand merely because it uses gradients, custom type, or a distinctive tab bar. The problem is unexamined defaulting, not expressive design. Require a reason, repeat the motif consistently, and keep platform interaction semantics intact.
