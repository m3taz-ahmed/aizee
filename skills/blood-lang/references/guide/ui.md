# Native UI

`pkg/ui` builds desktop, iOS, Android and Wasm windows; shares `pkg/ui/tokens` and `pkg/ui/doc` with `pkg/tui` (terminal UIs: `blood guide tui`).

| Target | Entry |
|---|---|
| Desktop | `ui.app.run` (1 window), `ui.app.Runner` (multi-window); `ui.Scene`, `ui.Window` |
| iOS / Android / Web | `ui.App<Msg>` via `ui.ios.Surface<Msg>`, `ui.android.Surface<Msg>`, `ui.web.Surface<Msg>` |
| Kit / OS / Pane | `ui.kit`; `ui.desktop.{Host,CredentialHost}` (`.Live`/`.Memory`); `ui.terminal` |

## App, groups, and leaves

`ui.app.run` (`pkg/ui/app`): `draw: (S, mut ui.View<Msg>) -> ()`, `on: (mut S, move Msg, mut ui.Cmds<Msg>) -> ()` (closure or bare `fn`; use inline closure for `needs` calls, as callback types cannot write `needs`). iOS/Android/Web/manual loops: `ui.App<Msg>` + `ui.dispatch(mut w, mut app, msg)`.

Groups (`defer`-scoped): `v.col`/`row`/`stack`/`scroll(key, ui.Box{..}) { v => ... }`, `row_ix`/`col_ix`/`stack_ix`, `vstack`/`hstack`/`zstack` (`*_box`), `*_ctx`, `grid`, `list`, memoized `col_rev`/`row_rev` (`v.memo`). Keep manual `open_*`/`end(move g)` in primitives with immediate `defer` and direct `body(mut v)`.

Leaves: `v.text`, `text_box`, `label`, `button`, `button_box`, `action`, `toggle`, `field`/`text_field`, `editor`, `image`, `icon`, `canvas`/`canvas_static`, `rect`, `spacer`/`space`, `surface` (unstyled leaves add `*_styled`, except `text`/`*_box`/`rect`/`space`/`field`/`text_field`/`editor`). `v.on_click(move msg)`, `on_right_click`, `on_drag`, `on_input`, `v.key(key, mods, msg)`, `ui.key("a").child("b")`.

Minimal app (below `namespace app`):

```blood
@derive(Copy, Eq) pub enum Msg { Flip }
@derive(Copy) pub struct Prefs { checked: bool = false }
fn draw(s: Prefs, mut v: ui.View<Msg>) {
    v.col("s", ui.Box { gap: 8.0 }) { v => ui.kit.switch(mut v, "s", "On", s.checked, Msg.Flip, .Dark) }
}
fn on(mut s: Prefs, move msg: Msg, mut _cmds: ui.Cmds<Msg>) { match move msg { Msg.Flip => s.checked = !s.checked } }
pub fn main() -> u8 { provide { ui.WindowHost } { ui.app.run("Prefs", 320.0, 200.0, Prefs {}, draw, on) } }
```

`ui.Cmds`: `push`, `send`, `after`, `focus`, `animate`, `quit`, `fullscreen`, `scope`, `set_enabled`, `revoke`, `retire`. Motion: `Style.animate`, `transition`, `fade_enter`/`fade_exit`, `snap_children`, `v.spring_size()`, `v.spring(name, target, token)`, `slide_text`, `shared(tag)`; `w.prefer(.Full|.Reduced|.Instant)`.

## Layout, style, and responsive sizing

`ui.Box` (layout-only): `w: .Fill, h: .Hug, gap: 0.0, align: .Start, justify: .Start, pad: ui.Insets.unset()`, `min_w`/`max_w`/`min_h`/`max_h`, `style` (`Box.fill`/`hug`, `with_pad{,_all,_xy}`). Set `Box.pad` overrides `Style.pad`; `h: .Fill` fills vertically (contrast `tui.Box`: `.Hug`/`.Hug`/`.Stretch`).

`ui.Style` (`@derive(Eq, Hash, Copy)`): `pad`, `bg`/`hover_bg`/`pressed_bg`, `border_w`, `border`/`hover_border`/`pressed_border`, `color`/`hover_color`/`pressed_color`, `font`, `radius`/`radii`/`corners`, `opacity`/`hover_opacity`/`pressed_opacity`, `inherit_hover`, `clip_children`, `transition`, `overlay`/`blocks_input`. Paint-only: `pressed_*` wins when pressed or keyboard-focused, else `hover_*`; explicit `bg: .Some(c)` disables auto-tinting. Derive via `with_*` or `ui.Style { ..., ..base }`; inline `v.style(...)` once, hoist out of loops (no post-hoc setters; `Scene.intern_style` outside `draw`).

`ui.Color` is linear RGBA: blend in sRGB via `Color.over_srgb`/`mix_srgb` (`with_alpha`/`scale_alpha`). `ui.tokens.TextOverflow.FadeEnd { width }` sets `RichLine.fade_width` in raw `Pt64` (`1/64` pt) only on overflow.

Responsive: prefer `ui.Sizing` (`.Fill`, `.Hug`, `.Fixed`), `min_*`/`max_*`, `v.flex`, and `grid` `ui.GridTrack` (`.Fr`, `.Fixed`, `.Auto`). Avoid `v.width()`/`v.height()` in `draw` except breakpoints: they (and `v.list()`) set `Scene.reads_viewport()`, disabling live resize and tripping `LayoutRule.ViewportRead` (with `check_viewport_read: true`).

## Text fields

- `v.field(key, label, value, spec, send)` (`ui.FieldSpec`, keyed by `ui.Id`); full: `ui.TextField`, `v.text_field(key, label, f, spec, send)`, `f.apply_change(change)`.
- Multiline: `v.editor(key, label, s, owner, spec, send)` (`SharedDocument`, `EditorSpec`), `s.apply_change`; keys/clip/IME and `edit_field`, 2D chrome/Up-Down/hit (no `PageUp`/`PageDown` or wheel); `Scene.{edit,mark,reconcile}_document`.

## `ui.kit` (26 public files, `namespace ui.kit`)

- **Actions/inputs:** `button`/`icon_button`, `checkbox`, `switch`/`switch_compact`, `radio_row`/`radio_group`, `slider`/`range_slider`, `segments`/`field`, `segments_of`, `select`/`menu`, `NumberInput`/`number_field`/`number_scrub`.
- **Surfaces/nav:** `card`/`panel`/`section_heading`/`divider_h`/`divider_v`, `card_toned`/`card_titled`, `divider_oriented`, `tabs`, `AccordionState`/`accordion_section`, `skeleton`/`skeleton_lines`/`accordion`.
- **Overlays/feedback/display:** `dialog`, `drawer`, `PopoverState`/`popover`, `MenuState`/`menu_with`, `TooltipState`/`tooltip_with`, `callout`/`toast`/`empty_state`/`tooltip`, `ToastQueue`/`toast_stack`, `progress_bar`/`meter`/`spinner`, `badge`/`kbd`, `avatar_initials`/`avatar_image`, `rolling_number`/`NumberType`.

## Draw-purity and redraw traps

- `draw` replays on event probes and `v.measure_text`/`measure_bytes` misses (up to `ui.engine.MAX_MEASURE_PASSES` = 4): no I/O, mutation or RNG; `return` exits only the block.
- Never cache `StyleId` across frames. `v.hovered()`/`is_hovered`/`hover_within` rebuild `draw` instead of paint-only `hover_*`.
- `col_rev`/`row_rev` skip capture around `v.canvas` (use `canvas_static` if pure), `v.spring` and live fields/`v.editor`; `rev` must cover `b`, style and children.
- Outside `on`, call `w.invalidate()` (`Runner.invalidate`/`invalidate_all`). `Style.overlay: true` defaults `blocks_input: true`.
- `Input.Down` blurs before `Input.Up` fires `on_click` (keep an outer draft for cancel). Never write `Window.core.fb`/`sh.a11y_*`.

## Loop, tests, and `pkg/ui/inspect`

`ui.app.run(title, w, h, move state, draw, on) -> u8` (`0` clean, `2` open failed; dark window). Multi-window: `ui.app.Runner.open<WinId, Msg>()` (`open_headless`), `defer r.close()`, `r.next(mut state, shell, draw, update) -> bool`. Manifest: `Dep { name: "ui", source: .Blood, allow_ffi: true, allow_callbacks: ["blood_ui_live_relayout_cb"] }`, `Dep { name: "ui.app", source: .Blood, allow_ffi: true }` (`.Dark` skips `ui.tokens`). Low-level: `ui.Scene.open`, `ui.Window.open`, `sh.run_app`, `sh.poll_inputs`, `w.step_host`.

Tests (`namespace ui`): `FakeShell {}`, `Window.headless(.Dark)`, `OutlineText {}`/`TestText`, `Tape.run`/`run_with`; warm twice + `invalidate()` before `std.perf.heap_allocs() == before`.

Lints (`namespace ui`): `lint_layout`/`lint_layout_frame` (`LayoutLintConfig.strict()`, 18 `LayoutRule`s incl. `TinyHitTarget`, `ClipSlice`, `SiblingOverlap`, `DuplicateSiblingKey`, `ViewportRead`, `LowContrast`, `HoverLayoutShift`, `AuditDefect`), `lint_viewport_read`, `lint_contrast`/`lint_contrast_pixels`, `snapshot_rects` + `lint_layout_invariance`, `audit_frame_panes` (9 `AuditKind`s).

See also: `pkg/ui/README.md`, `blood guide tui`, `blood guide std`, `blood guide style`
