# SwiftUI Performance, Lists & Rendering

Measure before optimizing. SwiftUI performance problems are usually invalidation, identity, expensive layout, image decode, or main-thread work — not magic slowness.

## Diagnosis workflow

1. Reproduce on a release or profiling configuration.
2. Capture evidence: Instruments SwiftUI/Time Profiler/Hangs, os_signpost windows, Xcode view-update diagnostics, memory graph.
3. Identify whether the bottleneck is:
   - excessive view invalidation
   - expensive body/layout computation
   - image decode/rasterization
   - main-thread IO/CPU
   - large list identity churn
   - animation/layout feedback loop
4. Fix the narrowest structural cause and re-measure.

## Invalidation boundaries

- Treat each `View` type as an invalidation boundary. Pass only the data it reads.
- Keep frequently changing dependencies close to the smallest affected subtree.
- Extract subviews early when a large body reads mixed fast/slow state.
- Consider `Equatable` view conformance only when parameter comparison is cheap and skipping is measurably useful.
- Do not add wrappers or memorization without evidence; extra type-erasure/indirection can cost more than it saves.

## Lists and scrolling

- Use stable identity for dynamic rows.
- Use `List`, `LazyVStack`, or collection-specific containers according to platform behavior; do not assume every lazy container has identical recycling semantics.
- Avoid expensive work in row bodies: formatting dates, resizing images, filtering collections, sorting, cryptographic work.
- Precompute row view models/data outside the row body when expensive.
- Use row identity that does not change when display text changes, or editing invalidates and recreates rows.
- Use scroll-position APIs rather than geometry hacks where available.

## Images and rendering

- Decode/downsample large images to display size. `UIImage(data:)` at camera resolution inside a small thumbnail is a classic memory/CPU problem.
- Read `@Environment(\.displayScale)` when sizing generated bitmaps.
- Prefer asset catalogs/SF Symbols/vector rendering where appropriate.
- Avoid accidental repeated rasterization from shadows, blurs, masks, and opacity over large subtrees.
- Use `drawingGroup` only with measurement; it can trade CPU layout cost for GPU memory/raster cost.

## Concurrency and CPU work

- Keep parsing, transformation, image processing, and cryptographic work off the main actor when non-trivial.
- Use structured concurrency and cancellation.
- Batch state updates; high-frequency event streams can otherwise cause one invalidation per event.
- Do not perform blocking file/network/database IO in view bodies or main-thread initializers.

## Instruments interpretation hints

- High CPU coverage during a hitch suggests CPU-bound layout/work.
- Low main-thread running coverage during a hang suggests blocking/waiting.
- Repeated upstream invalidation sources matter more than one expensive leaf; fix the source driving many updates.
- Correlate user-visible gestures/navigation with signposts rather than optimizing the largest unrelated symbol.

## Performance review checklist

- [ ] Stable identity verified.
- [ ] No expensive work in row bodies.
- [ ] Images decoded at target size.
- [ ] High-frequency state scoped narrowly.
- [ ] Main-thread blocking work removed or justified.
- [ ] Release/profile evidence captured before and after.
- [ ] Optimization did not add complexity without measured benefit.
