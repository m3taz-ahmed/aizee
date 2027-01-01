# Terminal UI

`pkg/tui` builds whole-cell integer retained-frame terminal UIs (`tui`, `tui.kit`, internal `tui.engine`) over slab-free `pkg/terminal`. Zero C sources, no `pkg/ui` dep; shares `ui.tokens`, `ui.doc` (plus `pkg/fuzzy`). Native/web UIs: `blood guide ui`.

## Builders, leaves, and cell layout

- **Builders:** `defer`-scoped `v.col`/`row`/`box`/`scroll`/`overlay`/`rich` with `{ v => ... }`, plus `v.keyed`, `v.with_theme`. `tui.Box` defaults to `width: .Hug, height: .Hug, align: .Stretch` (vs `ui.Box`: `.Fill`/`.Hug`/`.Start`), flat `Copy` options; pass labeled tails (`v.col(gap: 1) { v => ... }`) or omit `tui.Box {}`.
- **Keys (`K: std.Hash` to `ui.tokens.Id`):** `box`/`row`/`col` are keyless and transparent to child `Id` scopes. Unkeyed `focusable: true` or `hover_background` gets a positional auto-`Id`; use `*_keyed` if earlier siblings toggle or reorder. `scroll`, `overlay`, `button`, `canvas`, `input_box`, `tui.text_input` and `keyed` take a `std.Hash` key.
- **Leaves:** `text`, `text_with_suffix`, `text_untrusted` (always for external strings), `span`, `link_span` (OSC 8), `spacer`, `divider`, `button`, `badge`, `progress`, `canvas`, `input_box`, `tui.text_input`/`text_input_themed` (`TextInputState`). In `v.rich`, `span`/`link_span` inherit fg/bg and OR attrs. `v.on_click`, `on_hover`, `on_backdrop_click` (overlay-only) attach inside or after a block.
- **Responsive:** `tui.Sizing` (`.Hug`, `.Fixed`, `.Fill`, `.FillWeight`, `.Percent`), `min_*`/`max_*`. Call `v.width()`/`v.height()` (sets `reads_viewport`) only for compact/wide switches. Text: `std.text.str_width(s)`, `ui.tokens.fit(s, w, .Middle)`, `ui.tokens.wrap_break(s, start, limit, max_cols)` (`{ end, next, cols }`).

## Minimal app and `Runtime`

```blood
@derive(Copy, Eq) pub enum Msg { Inc }
@derive(Copy) pub struct Counter { n: u64 = 0 }
fn draw(s: Counter, mut v: tui.View<Msg>) {
    v.col(width: .Fill, height: .Fill, gap: 1) { v =>
        v.text("Count: ${s.n}")
        v.button("inc", "+1", Msg.Inc)
    }
}
fn on(mut s: Counter, move msg: Msg) -> tui.Action {
    match move msg { Msg.Inc => { s.n += 1; .Redraw } }
}
```

`tui.Runtime.new<Msg>(cols, rows, mode, caps, config)` (`RunConfig`: `alt_screen`, `inline_rows`, `mouse`, `kitty`, `tick_ms`, `title`). Loop: `tui.run(mut rt, mut state, config, wch, rx_ch, { mut s, mut v => draw(s, mut v) }, on, on_event)` (`draw` takes `mut S, mut View<Msg>`; `Action`: `.None`/`.Redraw`/`.Quit`). Custom: `rt.poll_host` (clamps to `keys.wait_deadline`), `step_bytes`, `route_event` (`msg_at`), `render(now_ns, draw)` + `flush(mut h)`. Commands: `ui.tokens.KeyChord`, `chord`, `matches_chord`, `CommandSpec`, `fuzzy_score`, `filter_commands`.

## `tui.kit` (4 files, `namespace tui.kit`)

- chrome: `panel`, `card`, `status_bar`, `key_hints`, `tabs`.
- dialog: `modal`, `confirm_dialog`, `ConfirmOptions`.
- feedback: `toast`, `ToastKind`, `spinner_glyph`, `SpinnerStyle`.
- table: `TableCol`, `TableSort`, `TableState`, `table_resolve_widths`, `table_header`, `table_row`, `table_cell`.

## Traps and `VList`

- Keep `draw` repeatable (no I/O or state drift): settling reruns it up to `RENDER_PASSES` (4) times/frame.
- `v.scope_hovered()` is `false` directly under `keyed`; use `v.is_hovered(v.child_id(k))` or `is_hovered_exact`.
- `to_scroll`/`to_overlay` drop `hover_background`. Unset matching `bg` skips fill; set `background:` on overlaps or overflowing `Row`s.
- `TableCol` `.Hug` resolves per row unless `table_resolve_widths` runs first; `table_cell` uses `v.text` (sanitize untrusted cells).
- `tui.VList.new(cap)` (`push`, `prepend`, `set_height`): `visible_range(viewport_h, overscan)` gives `first..end`, `first_y`, `offset_y`; mount in `v.scroll` with `vr.offset_y - vr.first_y`.

## Tests and `pkg/terminal`

- `TestApp.new`/`new_mono`, `draw`, `press`, `click`, `feed_bytes`, `text`, `tui.golden_diff`; `rt.lint_layout`, `rt.audit_frame`, `audit_focus` (off render path).
- `terminal.Screen.new(look, cols, rows)`; `u.keys_from_start()` before each read; drain `u.read_event(input)` until `Event.None`; `u.wait_deadline(app_deadline)`. `u.present(rev)` fills `u.out` (returns bytes, `0` if unchanged); pass to `h.show(mut u, bytes)` every turn. `terminal.has_term_hazard(s)`, `terminal.sanitize(s)`.

See also: `pkg/tui/README.md`, `pkg/tui/INTERFACE.md`, `blood guide ui`
