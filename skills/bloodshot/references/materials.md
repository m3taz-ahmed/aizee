# Give the surface a scale

A nick on the outline needs geometry. A dent bends a reflected stripe. A pore below a pixel changes its width. Check a neutral model, then color, then relief under the same moving light. If the highlight stays painted in place, inspect the color map.

## Start with a recipe

The 20 OpenPBR recipes live in `pkg/materials/` after [setup]](https://github.com/anomalyco/bloodshot/blob/dev/docs/setup.md). `materials.all_slugs()` lists names, `materials.catalog()` returns specs and `materials.find` returns an option. Choose the physical family first:

| Surface | Recipe slugs |
|---|---|
| Metal and coating | `brass_brushed`, `steel_brushed`, `cast_iron_painted`, `enamel_rolled_crimson`, `clearcoat_piano_black` |
| Fabric and hide | `linen_natural`, `tweed_herringbone`, `wool_kilim`, `velvet_crimson`, `leather_oxblood` |
| Timber and plaster | `oak_quartersawn`, `walnut_dark`, `timber_weathered`, `plaster_lime`, `terrazzo_waxed` |
| Mineral and other | `stoneware_urn`, `marble_carrara`, `glass_clear`, `snow_powder`, `rubber_matte` |

Pass **metres per scene unit** to the [adapter](../../../src/shading/materials/adapter.blood): `0.1` for Celadon. `to_material3d` converts the scalar finish. Bake detail in the constructor:

```blood
priv fn finish(mut g: bloodshot.Geometry3D, spec: materials.MatSpec)
    -> bloodshot.Material3D fails { bloodshot.Error } {
    let (surface, _) = bloodshot.materials.bake_material(mut g, spec, 256, 256, 0.1, 7u32)?
    surface
}
```

The second result is a `PbrSwatch3D`. Keep it for `project_m` on a planar mesh before insertion. Flat recipes skip the map bake. For repeated launches [bake_material_cached](../../../src/host/io/cache_adapter.blood) takes a cache directory after the bank. An empty directory string selects `target/material-cache`. This [disk cache](../../../src/host/io/material_cache.blood) stores **PbrSwatch3D tiles only**.

## Choose the response

Snow over a clear cockpit interior? Start with [thin glass on wgpu](#clear-thin-glass-on-wgpu).

- **Ceramic:** start with [Celadon's](../examples/celadon.blood) `roughness: 0.4`, `clearcoat: 0.36`, `coat_roughness: 0.215`. A fired lip carries a narrower stripe than a raw foot. Test one lobe at a time.
- **Brushed metal:** shape the reflected room, bevel the edge, then align signed `anisotropy` to the tangent (+) or bitangent (−). Break polished bands where hands touch.
- **Fabric:** [Grain3D](../../../src/shading/materials/material3d.blood) has `Knit`, `WeavePlain`, `WeaveTwill`, **`WeaveSatin`** and `WeaveKilim`. These follow UVs. `texture_scale` counts loops or threads per UV unit. `texture_strength` defaults to **zero**. Try `grain: .WeaveSatin`, `texture_scale: 96.0`, `texture_strength: 0.6`. Check grazing light and seams as the cloth turns. Other grains: `Standard`, `Paper`, `Enamel`, `Pigment`, `Bark`, `Tarnish`, `Agate`.
- **Woven cloth with two highlights (MetalRT, Linux/Windows CPU and `wgpu`):** satin shines once across its warp and once, more softly, across its weft. Set `Material3D.weave` ([`Weave`](../../../src/shading/materials/material_masks.blood), 64 B `Copy`). The material's own `albedo`, `roughness` and positive `anisotropy` describe the warp, which runs along mesh V. `weft_tint`, `weft_roughness` and `weft_anisotropy` describe the weft, along U. Bind `weave.warp` to the `warp` map of `weave_satin`, `weave_plain`, `weave_twill` or `weave_basket`. Intermediate filtered (subpixel) coverage evaluates both warp and weft GGX lobes deterministically with matching MIS sampling (pure warp and pure weft hits stay single-lobe), keeping distant weaves speckle-free and energy-conserving. On both MetalRT and Linux/Windows CPU, OpenPBR `specular_tint` scales the full dielectric Fresnel curve from `F0` through `F90` (so dyed cloth stays tinted at grazing angles), LTC fuzz multiplies by cavity AO (including `guide.albedo`), and GI `probe_albedo` adds back the fuzz reflection to match `1 - fuzz_weight * R` layering. Eight defaulted-off `Weave` fields add silk luster and sheer porosity (**MetalRT, Linux/Windows CPU and `wgpu`**): `cover_warp` and `cover_weft` (angle-dependent straight-through gap transmission on camera, bounce and deterministic shadow rays; both `0.0` = opaque), `forward_g` (`[0, 0.9]`) and `forward_weight` (blends thin-walled `diffuse_transmission` from Lambertian toward a hemisphere-normalized Henyey-Greenstein forward lobe), and `fiber_tt_weight`, `fiber_tt_roughness`, `fiber_r_weight` and `fiber_tint` (dual-lobe microcylinder `R + TT` sheen aligned to warp and weft with exact MIS). See the [silk recipe](#recipes-that-hold-up-beside-a-photograph).
- **Relief finer than a pixel (MetalRT, Linux/Windows CPU, `wgpu` and Vulkan):** set `specular_aa: 1.0` when ripples, yarns or grit turn to plastic as the camera pulls back. Mipmaps average the slopes away, and this puts their variance back into the GGX lobe (`alpha² += 2 × variance`). Bind maps from `upload_normal16`: slope maps carry no variance, and 8-bit normals dull a polished surface that has no relief at all. The default `0.0` keeps an older, much weaker term so that existing films do not change. The widening is the same in every direction, so keep yarn relief gentle or it will wash out `anisotropy`.
- **Reusing a base `Material3D`:** `Material3D` is non-`Copy` (above the 64 B `@derive(Copy)` cap) and structurally implements `std.Clone`. Derive sibling materials with `Material3D { alpha_map: m, ..base.clone() }` to avoid `use_after_move` on `masks`, `medium` and `weather`.
- **Skin and wax:** isolate the lit ear or a thin rim. For opaque diffusion compare `subsurface_radius` in world units with the local response. With positive `subsurface`, the explicit radii are scaled by it. `subsurface_random_walk` opts into random walks on MetalRT, Linux/Windows CPU, `wgpu` and Vulkan. On a thin leaf use `diffuse_transmission` (and optional `diffuse_transmission_color: .Some(v3(...))`, linear RGB in `[0, 1]`, to give the transmitted lobe a separate tint from reflected `albedo`, scaled by `(1 - metallic) * ao` across MetalRT, Linux/Windows CPU, `wgpu` and Vulkan; `.None` reuses `albedo` with backlit chromatic enrichment and emits no `MatExt` record, while out-of-range or non-finite values are rejected). `diffuse_transmission_color` is packed in `MatExt` as 8-bit linear `unorm8` per channel, so very dark linear tints quantize in `1/255` (~`0.0039`) steps. Christensen-Burley `subsurface` / `subsurface_radius` can combine with `diffuse_transmission` (splitting the diffuse base into `1 - diffuse_transmission` reflected/SSS and `diffuse_transmission` transmitted); `subsurface_random_walk: true` remains **mutually exclusive** with `diffuse_transmission > 0` because random walks require a closed solid and share ABI slot 78.
- **Glass:** use `ior > 1` for a closed solid. Keep `ior > 1` and set `thin_thickness` above zero for a thin wall. For rectangular flat windows, prefer `Scene3D.pane` (`Pane3D`) with `Trace3D.split_glass: true`; for **non-rectangular planar glass facets** (triangles, polygons, gabled or octagonal roofs), use `Scene3D.instance` with `thin_thickness > 0`, `transparent_shadows: true`, and `Trace3D.split_glass: true`. On `thin_thickness > 0` glass, `specular_weight` (clamped to `[0, 1]`) scales the two-interface slab Fresnel reflectance while conserving energy (`r_slab + t_slab = 1` when `sigma_a` is zero), letting you dial down reflections without distorting `ior`; thin-wall glass instances also emit `Material3D.emission` additively without needing a dummy `emissive_map` (MetalRT, Linux/Windows CPU and `wgpu`). For a static closed shell aligned along local Z, [optical_shell](../../../src/scene/scene3d.blood) traces both faces. `base_ior` controls the dielectric substrate. Scalar and masked `transmission_roughness` scatters frosted solid glass via isotropic GGX VNDF on MetalRT and Linux/Windows CPU (scalar `transmission_roughness` is also supported on Vulkan). Check a bright line through the thickest and thinnest sections.
- **Minimum roughness (MetalRT):** [GGX lobes](../../../src/mac/shaders/pathtrace_surface_lobes.metal.inc) clamp `alpha` to
  `>= 0.0004`, giving an effective isotropic floor of `sqrt(0.0004) = 0.02` on `roughness` and `coat_roughness` (except
  `roughness: 0` with `metallic: 0`, `clearcoat: 0`, `base_ior: 1`, which disables specular for pure Lambert).
- **Clearcoat darkening (MetalRT and Linux/Windows CPU):** `clearcoat > 0` applies OpenPBR 1.0 internal-reflection
  darkening (`coat_delta` in [pathtrace_openpbr.metal.inc](../../../src/mac/shaders/pathtrace_openpbr.metal.inc),
  `return_path` in [bsdf.c](../../../src/linux/trace/bsdf.c)): trapped internal bounces scale the substrate by
  `(1 - k) / (1 - k * base * coat_color²)`, blended with `1` by `clearcoat` alongside the coat's `(1 - R)` Fresnel
  transmission. At the default `coat_ior: 1.5`, diffuse internal reflectance is `k_r ≈ 0.60`, so a bright diffuse base
  (for example `albedo: 0.72` under `clearcoat: 0.5`) darkens noticeably compared with renderers such as Cycles
  Principled BSDF that omit internal-reflection coat darkening. `Material3D` does not expose a `coat_darkening` field
  yet, so darkening is always on at full strength (`1.0`, scaled by `clearcoat`).
- **Emission (MetalRT and Linux/Windows CPU):** an opaque surface (`ior <= 1`) with `emission > 0` and no `emissive_map` acts as a pure emitter and
  stops the path without shading `albedo` (since `Material3D.albedo` defaults to `0.5`). Bind an `emissive_map` (even a `1×1`
  white texel) to combine emission with BSDF shading; set `albedo: 0, base_ior: 1` for a mapped pure emitter. `verify` emits a non-fatal warning when unmapped opaque `emission > 0` is paired with a non-default surface. Thin-wall glass instances (`ior > 1`, `thin_thickness > 0`) add `Material3D.emission` directly alongside slab transmission even without an `emissive_map`.

**Tint by distance.** On `Material3D`, absorption is `sigma_a` and scattering is `sigma_s`, both RGB per scene unit. [Extinction](../../../src/mac/shaders/pathtrace_msl_transport.metal.inc) is their sum. For pure absorption, a path of length d transmits `T = exp(−sigma_a × d)` per channel. To pass half the green through two units, set the green component to `−ln(0.5)/2 ≈ 0.347`. Account separately for reflections at the interfaces. Homogeneous glass volume scattering (`sigma_s` and Henyey-Greenstein `phase_g`, both achromatic and chromatic RGB) runs on MetalRT, Linux/Windows CPU, `wgpu` and Vulkan.

**Heterogeneous 3D media (MetalRT, Linux/Windows CPU and `wgpu`).** Allocate a [`Vol3D`](../../../src/shading/materials/tex3d.blood) with `Vol3D.new(nx, ny, nz)?` (`u32`, `1..=512` per axis, `((z * ny + y) * nx + x) * 4` order) and populate it with `vol.fill(r, g, b, a)` or `vol.set(x, y, z, (r, g, b, a))` (`u32` coords, `rgba: (f32, f32, f32, f32)` tuple). Upload with `g.volume(v, VolFormat3D.{Rgba8Unorm,Rgba16Float})?` (returns `VolId`, `fails { Error }`; 256 MiB cap, up to 64 volumes in one frame; an animated film can upload a new one for every frame, within 2,048 maps and volumes in all) and bind it on a **dielectric/transmissive** host `Material3D` (`ior > 1`, `transmission > 0`) via `Material3D.medium` (a direct `Medium3D` struct, not `Option`, with `volume: VolId`). Object-space `p` maps to `uvw = (p − center) / (2 × half_extent) + 0.5` (trilinear, clamped; `center`, `half_extent: V3`). Voxel **A** in `[0,1]` masks the other channels (store `1.0` when unmasked): **R** gives `sigma_s = R × A × sigma_s_scale` (`f32`), **G** gives `sigma_a = sigma_a_base + G × A × sigma_a_scale` (both `V3`), and **B** gives `emit = B × A × emit_scale × emit_color` (`emit_scale: f32`, `emit_color: V3`). Set `majorant: f32 >= max(sigma_s + max_c(sigma_a))` for unbiased Woodcock delta tracking; tune `phase_g: f32` (`[-0.99, 0.99]`), `max_steps: u32` (`1..=4096`), `max_scatters: u32` (`0..=256`) and `skin_frost: f32` (`[0, 1]`).

**Sunlit dust, spray and cloud (MetalRT, Linux/Windows CPU and `wgpu`).** Set `Medium3D.light_sampling: true` and every scattering event connects to the key light, the lamps and the sky. Without it a path has to run into the light by chance, so a sun never lights the volume at all. The first stretch seen from the lens gathers light on every path, which keeps thin haze free of grain. `phase_g` is the forward lobe. `phase_back_weight` and `phase_back_g` add a lobe back toward the light, as mineral dust and droplets have. Distance `Fog` carries on in front of and behind the volume. OIDN prefilters its guides by itself while a lit medium is in the scene. Light bends on its way into glass, so a volume with `ior > 1` is lit by the paths that find the light, except for point lights and suns without a disc, which reach it straight when `transparent_shadows` is set. For index-matched (`ior == 1.0`) open-air `Medium3D` boxes, primary and `PaneSplit` rays may start inside one or more enclosing volumes, and flush (such as `y = 0`) or tightly intersecting faces resolve cleanly against solid geometry without a hairline seam. On MetalRT and `wgpu`, non-sphere sheer cloth (`Weave` porosity, `ior <= 1`) inside a `Medium3D` also passes direct shadow rays through porosity attenuation, matching the Linux/Windows CPU tracer. For the density itself, [billow puffs](simulation.md#particles-air-and-fire) are quicker to art-direct than noise.

**Physical `Medium` and `Phase` ([medium](../../../src/shading/materials/medium.blood)).** Prefer `Medium` over filling `Medium3D` by hand: it derives the Woodcock delta-tracking `majorant` automatically and defaults `light_sampling: true`. `Phase` chooses `.Isotropic`, `.HenyeyGreenstein(f32)`, or `.DualLobe { forward_g, back_g, back_weight }`. `Medium { extinction = 1.0, albedo = (0.95, 0.95, 0.95), emission = (0, 0, 0), phase = .HenyeyGreenstein(0.5), light_sampling = true, max_steps = 1024u32, max_scatters = 64u32 }` lowers via `Medium.to_medium3d(volume: VolId, bounds: Bounds) -> Medium3D`, and plugs straight into `Volume.bake` / `DustSim.bake` and `Scene3D.volume` ([simulation](simulation.md#composable-simulation-and-takes)).

```blood
let med = bloodshot.Medium {
    extinction: 40.0
    albedo: bloodshot.v3(0.988, 0.982, 0.972)
    phase: .DualLobe { forward_g: 0.66, back_g: 0.30, back_weight: 0.20 }
}
let gpu_med = med.to_medium3d(vol_id, bounds)
```

**Ripple a window.** [Scene3D.pane](../../../src/scene/scene3d.blood) takes a panel mesh and `Pane3D` with `center`, full edge vectors `u`, `v` and `thickness`. `Pane3D.slope_rms_deg` is RMS tilt per axis in **degrees**, 0–5, default 0. It spreads the reflection while the view through the pane stays sharp. Compare 0° and 1°. For smooth glass, try `Trace3D.split_glass: true`: the [front split](../../../src/mac/shaders/pathtrace_light.metal.inc) requires slope ≤0.002 radians (about 0.115°).

### Clear thin glass on wgpu

For a single thin canopy mesh, try these settings on the `Scene3D.instance` material and the shot's trace:

```blood
let canopy = Material3D {
    ior: 1.5, thin_thickness: 0.004, transmission: 1.0,
    roughness: 0.0, transparent_shadows: true
}
let trace = Trace3D { split_glass: true, bounces: 8u32 }
```

Keep `transmission: 1.0` for clear glass. At `0.94` some camera samples shade the base material, which can look like snow. Use `sigma_a` for tint through the wall. `transparent_shadows` lets direct light reach the interior.

`split_glass` (default `false`) tackles a separate source of noise. The [wgpu tracer](../../../src/linux/trace/gpu/path.wgsl.inc) can trace both reflection and transmission at the first hit on a thin wall (`thin_thickness > 0`, `reflection_set: 0u32`, at least two bounces). It queues one extra ray only if the peak reflected weight remaining after the glint test exceeds `0.0001`. [Panes](../../../src/linux/trace/gpu/pane.wgsl.inc) and closed solids follow different paths. Check the reflection again after a [one-bounce preview](rendering.md#direct-light-preview-on-wgpu).

### Cover glass and watch crystals

For a static closed clear cap (watch crystal, dial cover, dome), prefer [`Scene3D.optical_shell(mesh, pose, mat, thickness)`](../../../src/scene/scene3d.blood) over a solid `ior > 1` `Scene3D.instance`. Eye and bounce rays trace both faces, while panel lights trace through the interfaces to illuminate objects underneath (falling back to mean `thickness`). It requires `ior > 1`, `thickness > 0` and `transmission == 1.0`, and stores only scalar scattering. Try `Trace3D.split_glass: true` for front reflections. On wgpu, a shell can still sample reflection or refraction stochastically.

- **Local `+Z` axis in a `+Y`-up engine:** `optical_shell` expects the shell's axis along local `+Z`, whereas `Scene3D` and `Mesh3D.lathe` are `+Y`-up. Rotate a lathed mesh before upload with `mesh_transform(mut m, Transform3D {}.pitch(std.f32.PI * 0.5))` (maps `+Y` to `+Z`) and counter-rotate the instance pose with `.pitch(-std.f32.PI * 0.5)`.
- **`dispersion` and `abbe` tradeoff:** set `Material3D.abbe` (physical Abbe number `V_d` at Fraunhofer F/d/C lines `0.4861 / 0.5876 / 0.6563 µm`, e.g. BK7 `64.2`, water `55.3`, flint `32.0`, dense flint `20.4`) to derive Cauchy `B = (ior - 1) / (abbe * (1/λ_F² - 1/λ_C²))` automatically, or set `Material3D.dispersion` (Cauchy B in µm², `0..0.1`) directly (`abbe > 0` overrides `dispersion`; `0.0` leaves it unchanged). Any positive Cauchy B switches refractive paths to 3-band spectral sampling (one band per sample on stills; a 3-lane packet under `Temporal3D`), disables the static studio MIS fast path, disables the non-dispersive caustic-path rejection and clear-shadow optimization, and disables adaptive early-stop on `split_glass`. Vulkan supports 3-band Cauchy `dispersion` on smooth and rough dielectrics (including nested dielectrics) and disables automatic clear shadows when active. Keep both at `0.0` on thin clear cover glass at low or medium spp; reserve them for thick prisms or crystals with a higher sample budget.
- **Nested dielectrics & `dielectric_priority` (MetalRT, Linux/Windows CPU, `wgpu` and Vulkan):** `MediumStack` holds up to **8** overlapping closed solids sorted by `Material3D.dielectric_priority: u8` (default `0`, higher wins, packed in `MatExt` with no draw-stride change; shared across eye rays, `transparent_shadows` and, on MetalRT and CPU, `Trace3D.photons`). Overlap liquid slightly into a hollow glass wall with `liquid: 1`, `glass: 2`, `ice: 3`, and model trapped air bubbles with `ior: 1.0, transmission: 1.0, dielectric_priority: 4`. Lower-priority interior boundaries are skipped cleanly as `eta == 1` without consuming a bounce, and equal priorities (including default `0`) preserve LIFO order.
- **River surface IOR:** `bloodshot.flow.SurveyStock.ior` defaults to `1.333` (water, valid in `[1, 4]`) and parameterizes `OPTICS_MSL` (`BM_RIVER_IOR`); pass `1.37` for whole blood.

### Wet stone and puddles

`Material3D.wetness` and `wetness_map` add a standing-water film directly on a surface in [MetalRT](../../../src/mac/shaders/pathtrace_procedural.metal.inc) without a second mesh. With `wetness_map` bound, coverage is `wetness × wetness_map.r` (linear R in mesh UVs). Without a map, it fills low areas of a continuous world-space noise field on upward-facing surfaces (`n.y > 0.85`, smoothstepped over `0.85..0.98`).

- **Substrate and optics:** the film darkens base color (`base *= 1 − 0.60 × film`) and pulls substrate roughness toward `0.39` while keeping damp (`<= 0.45`) substrate normals and pores. When `wetness_map` is bound, the procedural damp seam halo and branching `split` fissures are skipped so `wetness_map == 0.0` stays strictly dry (matching `wetness == 0.0`); unbound `wetness > 0` keeps the procedural seam halo and fissure abrasion; as `wetness` rises from `0.45` to `0.95`, base `normal_map` and procedural bump smoothly flatten into standing water (explicit `coat_normal_map` ripples stay intact). Paths split between an **exact delta Fresnel reflection at IOR 1.333** (bypassing the `0.02` GGX roughness floor) and a transmitted `1 − water` branch onto the wet bed, so direct light hits the substrate unoccluded.
- **Ripples and `coat_normal_map`:** when `coat_normal_map` is bound (with `wetness > 0`), the water-film Fresnel and mirror reflection **honor `coat_normal_map`** across MetalRT, Linux CPU and Linux WGSL — preserving `coat_normal_strength`, `flip_normal_y` and reflection-normal clamping, and skipping the built-in procedural ripple taps (so custom patterns such as concentric rings need no extra mesh). When `coat_normal_map` is unbound, behavior is unchanged: MetalRT starts from the **interpolated vertex normal** (not `normal_map`) plus the built-in world-space procedural ripple and swell tilt (`0.006` ripple, `0.011` swell) whose spatial frequency scales with `texture_scale` (Linux CPU and WGSL use the geometric normal).

## Paint a tile in Blood

Keep color, relief and polish registered. Blend before differentiating height so the edge of an inlay catches light. This little fluted tile repeats four times across a width of 0.2 scene units.

```blood
priv fn flutes(mut g: bloodshot.Geometry3D) -> bloodshot.Swatch3D fails { bloodshot.Error } {
    let low = bloodshot.Finish3D { color: bloodshot.v3(0.12, 0.06, 0.02), height: 0.0, roughness: 0.6 }
    let high = bloodshot.Finish3D { color: bloodshot.v3(0.4, 0.2, 0.06), height: 0.002, roughness: 0.3 }
    let tile = Vec.with_capacity<bloodshot.Finish3D>(4096)
    for i in 0..4096 {
        let u = ((i % 64).to_f32() + 0.5) / 64.0
        let mask = 0.5 + 0.5 * std.f32.cos(4.0 * std.f32.TAU * u)
        tile.push(low.blend(high, mask))
    }
    g.bake_swatch16(tile.view_of(), 64u32, 64u32, 0.2, 0.2)?
}
```

[Swatch3D](../../../src/shading/materials/swatch3d.blood) takes top-down linear color and object-unit heights. `project` aligns tiles to one origin and two axes; on a table use +X and −Z. `apply` binds maps onto a finish. Start with white albedo and roughness 1 to see the unscaled maps. `bake_swatch` gives 8-bit normals, `bake_swatch16` preserves gentle gradients. For separate metal, AO and coat inputs, [bake_pbr16](../../../src/shading/materials/pbr_swatch3d.blood) takes `PbrSample3D` and physical **metres**.

**2D procedural texture painting (Tex2D).** For arbitrary texel maps, work in planar linear `f32` (top-left, row-major) and upload straight to `Geometry3D` with no intermediate PNG. (For per-vertex tinting, see [`Paint3D`](geometry.md#cut-a-hole-and-paint-the-result).)

| Layer | Primitives |
|---|---|
| Buffers & math ([tex2d](../../../src/shading/texture/tex2d.blood)) | `Field2D`, `Color2D`, `Slope2D`, `Wrap2D`, `Filter2D`, arithmetic/blend/clamp, `sample`, `remap_uv`, `pack_rgba8` |
| Filters ([tex2d_filter](../../../src/shading/texture/tex2d_filter.blood)) | `blur_gaussian` (exact separable to `sigma <= 8`, area-pyramid above), `blur_bilateral` (radius ≤16 px), `convolve_2d` + `line_kernel`, `unsharp_ratio`, `resize`, `inpaint_pyramid`, `to_slope`, `to_normal` |
| Generators ([tex2d_gen](../../../src/shading/texture/tex2d_gen.blood), [tex2d_weave](../../../src/shading/texture/tex2d_weave.blood)) | `fbm_tile`, `worley_tile`, `curl_warp`, `glitter_voronoi`, `weave_satin` (true 5-/8-harness full-float arches)/`weave_plain`/`weave_twill`/`weave_basket` (2×2 basket) taking `WeaveSpec` (including `slub`, `yarn_var`, `heather`, `ao_depth`) → `Weave2D` (`height`, `roughness`, `sheen`, `warp`, `ao`, `tone` centred at `0.5`, so `2.0 * tone` scales linear albedo), `velvet_nap(w, h, VelvetNapSpec) -> VelvetNap2D` (`slope` with 8–15° default nap tilt, `height`, `fuzz_weight`, `fuzz_roughness`, `ao`), `draw_hem`, `draw_stitch`, `draw_disc`, `draw_ellipse`, `draw_rect`, `vignette` |
| Mineral tiles ([tex2d_mineral](../../../src/shading/texture/tex2d_mineral.blood)) | `mineral_tile(kind, MineralSpec { px, size_m, tint, age, seed })` for `.ConcreteCast`, `.ConcreteBroken`, `.Sand`, `.Basalt`, `.Limestone` or `.Plaster`: seamless, measured in metres, with height, cavities, dust and roughness that agree. `age` runs from 0 (fresh or honed) to 1 (stained and dusty). `.material(mut g)?` uploads it and returns a triplanar `Material3D` |
| Wind ripples ([sand_ripples](../../../src/sim/sand/ripples.blood)) | `wind_ripples(w, h, WindRippleSpec { ripples, steps, sharpness, waviness, seed })`: a tileable height field with the wind along +U, long stoss slopes, short lee slopes and forked crests |
| `Color2D` AA vector draw ([tex2d_color](../../../src/shading/texture/tex2d_color.blood)) | `draw_line(a, b, width_px, color)` (rounded-cap SDF capsule), `draw_arc(ArcDrawOptions { center, radius_px, width_px, start_rad, end_rad, color })` (full ring by default `0..TAU`, or rounded-cap partial arc), `draw_disc(center, radius_px, color)` — bbox-clipped, linear straight-alpha `over`, `Point2` pixel coords |
| Zero-PNG upload | `Field2D.upload_linear`/`upload_srgb`, `upload_rgba_masks`, `Color2D.upload_srgb`/`upload_linear`/`upload_normal16`/`upload_hdr16`/`upload_env_hdr` (plus [`to_rgbe_bytes`](../../../src/shading/texture/tex2d_color.blood)), `Slope2D.upload_slope16`/`upload_normal16` |

Key signatures: `Field2D.zeros(w, h)` and `Field2D.fill(w, h, val)` (`u32` dims, `f32` value), `fbm_tile(w, h, freq, octaves, seed) -> Field2D` (all `u32`), `field.upload_linear(mut g)?` / `upload_srgb(mut g)?` (returns `Map3D`, `fails { Error }`), and `upload_rgba_masks(mut g, r, gr, b, a)?`. For multi-core CPU baking inside `provide { std.tasks.PoolTasks }` (`needs { std.tasks.Tasks }`), use bit-identical row-chunked `fbm_tile_par(w, h, freq, octaves, seed)`, `Field2D.bake_par(w, h, kernel)`, and `Color2D.bake_par(w, h, kernel)` with `PixelKernel<T>` implemented on any `std.Shareable` struct.

## Make a field without an image file

`bloodshot.Noise { seed: 17u32 }` is random-access. Sample in rest space to keep a vein attached during motion. Scale coordinates by the reciprocal of the desired feature size.

| Need | Field |
|---|---|
| Signed texture and analytic gradient | [perlin3](../../../src/core/noise/perlin.blood) returns `value` and `gradient` in lattice units. |
| Several scales | [fractal3](../../../src/core/noise/fractal.blood) takes `NoiseFractal`. Stop adding octaves when the projected wavelength falls below two pixels. |
| Bent grain or flow | Sample at `warp3(...).point`, then use `NoiseWarp.pullback` for the gradient in the original domain. `curl3` gives a vector field. |
| Cells and fracture lines | [worley3](../../../src/core/noise/cellular.blood) gives the nearest two distances. `f2_minus_f1.value` approaches zero at their boundary. |
| Uniform hashes & scalar fBm | [periodic.blood](../../../src/core/noise/periodic.blood): `n.hash1(i: u32)` and `n.hash2(x: i32, y: i32)` in `[0, 1)`; `n.fbm2(x, y, octaves)` and `n.fbm3(x, y, z, octaves)` in `[-1, 1]`; `n.ridged2(x, y, octaves)` in `[0, 1]`. |
| Seamless 2D UV tiles | [periodic.blood](../../../src/core/noise/periodic.blood): `n.value2_tile(u, v, px, py)` in `[0, 1]`, `n.fbm2_tile(u, v, TileNoiseOptions { period_x, period_y, octaves, gain })` in `[0, 1]`, and `n.worley2_tile(u, v, px, py) -> (f1, f2_minus_f1)` in cell units (`px, py: u32`). Normalized `u, v` wrap in `f64` so `0.0` and `1.0` match bit-for-bit. For whole-buffer `Field2D` bakes, use `fbm_tile` and `worley_tile` in [tex2d_gen](../../../src/shading/texture/tex2d_gen.blood). |

## Images and HDR textures

Upload bytes directly to the [Geometry3D bank](../../../src/geometry/mesh/mesh3d.blood) in the constructor. `image`, `scalar_image16`, `hdr_image16`, `slope_image16` and `normal_image16` all take width, height and a byte slice. No intermediate PNG is needed. Rows start at the top; mesh UVs start at bottom left. `Map3D` repeats by default; call `m.clamp()`, `m.mirror()` or `m.repeat()` to set both wrap axes (clamp at a decal or non-repeating mask edge). Carry all channels through the same UV transform.

| Input | Upload | Interpretation |
|---|---|---|
| PNG/JPEG bytes or straight RGBA8 | [encoded_image](../../../src/geometry/io/mesh3d_io.blood) or `image` | RGB8 albedo and emission decode sRGB and multiply their linear factors. Enter a swatch with `V3.srgb(r, g, b)`. Set a nonzero `emission` for an emitter. |
| 16-bit scalar mask or height | [`scalar_image16`](../../../src/geometry/io/mesh3d_io.blood) | Linear `R16Unorm`, little-endian `u16`, 2 bytes/texel, sampled as `(R, R, R, 1)` with 16× anisotropic mips (up to 67,108,864 texels). Cannot supply sRGB color. |
| Highlights above 1 | `hdr_image16` | Linear finite nonnegative little-endian RGBA binary16, 8 bytes/texel (also emitted by `Color2D.upload_hdr16`). Surface HDR textures only; **incompatible** with `Environment3D.image`, which requires Radiance RGBE via [`Geometry3D.hdr`](lighting.md#light-from-a-sky) or [`Color2D.upload_env_hdr`](../../../src/shading/texture/tex2d_color.blood). |
| Procedural HDR sky | `Color2D.upload_env_hdr` / `to_rgbe_bytes` | Encodes linear RGB `Color2D` as uncompressed 32-bit Radiance RGBE (`.hdr`, top-left origin, alpha ignored; negatives/`NaN` clamp to `0`, values above the RGBE ceiling/`+Inf` saturate at exponent `255`). `upload_env_hdr(mut g)` returns `Map3D` (`fails { Error }`) via `Geometry3D.hdr` for `Environment3D.image`. |
| Tangent slopes | `slope_image16` | Little-endian RG16 UNorm, 4 bytes/texel. Normal direction `(2R−1, 2G−1, 1)`. |
| Tangent normals | `normal_image16` | Little-endian RGBA16 UNorm, 8 bytes/texel. `flip_normal_y` adapts downward Y. |

For example, this repeating strip has two texels: a hot amber `(12, 2, 0.25, 1)` and opaque black. The material's white emission leaves the input radiance intact. Use it on a narrow panel; turn the camera far enough to see whether the strip survives minification.

```blood
priv fn filament(mut g: bloodshot.Geometry3D) -> bloodshot.Material3D fails { bloodshot.Error } {
    let strip = g.hdr_image16(2u32, 1u32, [
        0u8, 0x4Au8, 0u8, 0x40u8, 0u8, 0x34u8, 0u8, 0x3Cu8
        0u8, 0u8,    0u8, 0u8,    0u8, 0u8,    0u8, 0x3Cu8
    ])?
    bloodshot.Material3D {
        albedo: bloodshot.v3(0.0, 0.0, 0.0), base_ior: 1.0
        emission: bloodshot.v3(1.0, 1.0, 1.0), emissive_map: strip
    }
}
```

**Check the budget.** The bank holds up to 2,048 images. Raw uploads must satisfy both [limits](../../../src/geometry/mesh/mesh3d.blood): `MAP_MAX_DIM` is **16,384** per side and the pixel budget is **256 MiB** per image: 67,108,864 four-byte texels or 33,554,432 eight-byte texels. Count the visible fraction of a wrap. Only half of a full cylinder's texture can face you at once. Match texel density at the closest approach.

## Pack the maps

The [12 map slots](../../../src/shading/materials/material3d.blood) have distinct meanings. Use `albedo_map` and `emissive_map` for color. `normal_map` perturbs the base; `coat_normal_map` can give the coat a separate reflection. Vary `normal_strength` and `coat_normal_strength` independently. `height_scale` is in scene units and defaults to zero.

| Linear data | [MetalRT reads](../../../src/mac/shaders/pathtrace_surface_facet.metal.inc) |
|---|---|
| `roughness_map` | R multiplies roughness. *(Deprecated: G/B are still read as legacy dermis/thin-region tissue coverage when `masks.subsurface` is unbound; bind `masks.subsurface` instead, or pack `(r, 1, 0)` to keep default tissue values.)* |
| `metallic_roughness_map` | glTF packing: **G multiplies roughness, B multiplies metalness**. Bind occlusion separately with `ao_map` (R). |
| `metallic_map`, `coat_roughness_map` | R multiplies metalness or coat roughness (glTF import extracts `clearcoatRoughnessTexture.g` into a cached linear `R16Unorm` map for packed PNGs where `r != g`, reusing grayscale PNGs and JPEGs). Mask `clearcoat` coverage itself via `masks.clearcoat` below. |
| `height_map`, `wetness_map`, `alpha_map` | R carries height, wetness (multiplied by `wetness`; see [Wet stone and puddles](#wet-stone-and-puddles)) or opacity respectively (glTF `alphaMode` `MASK` and `BLEND` extract `baseColorTexture.a` into a cached linear `R16Unorm` `alpha_map`; `OPAQUE` ignores alpha). |

**Per-parameter masks (`MatExt`).** Bind [`MaterialMasks3D`](../../../src/shading/materials/material_masks.blood) on `Material3D.masks` (a direct struct, not `Option`) for **23** extra `Mask3D` slots (zero-cost side table when empty): `clearcoat`, `coat_ior`, `coat_normal_strength`, `coat_color`, `specular_weight`, `specular_tint`, `base_ior`, `normal_strength`, `diffuse_roughness`, `fuzz_weight`, `fuzz_roughness`, `fuzz_color`, `anisotropy`, `film_thickness_nm`, `subsurface`, `diffuse_transmission`, `transmission`, `transmission_roughness`, `ior`, `wear`, `weathering`, `ao_strength` and `height_scale`. Pick a channel with `Map3D.{r,g,b,a}` (pack four scalar masks into one RGBA map) or `Map3D.rgb()` (sRGB, for `coat_color`, `specular_tint`, `fuzz_color`). Chain `.invert()`, `.replace()` (default multiplies the scalar/color), `.srgb()`, `.triplanar()` (object-space, tiled by `uv_scale`) or `.mesh_uv()` (unscaled `1.0` mesh UVs, ignoring `uv_scale` and clearing `.triplanar()`; `Mask3D` already ignores `Material3D.triplanar_scale` unless `.triplanar()` is set). `MaterialMasks3D` is the single recommended path for per-parameter masking: bind `masks.subsurface` for subsurface coverage (it overrides the deprecated `roughness_map.g/.b` tissue channels and zeroes thin-region B). On MetalRT, binding `masks.clearcoat` (such as `.replace()` over `clearcoat: 0`) alongside `film_thickness_nm > 0` keeps thin-film specialization active and uses masked coat Fresnel for `--pick` and the primary specular guide.

Multipliers **stack**. To see the packed finish alone, set `roughness: 1.0`, `metallic: 1.0` and leave the two standalone multipliers unbound. At the default `metallic: 0.0`, the metalness channel has no effect.

On MetalRT, Linux/Windows CPU, `wgpu` and Vulkan, `alpha_map` uses linear R as a hit probability at zero cutoff, including `Paint3D` vertex-alpha cutouts and non-instance draws (`terrain`, static `regolith`, static `optical_shell`) on Vulkan, where `ao_map` and `coat_roughness_map` on non-instance draws are ignored to match CPU and `wgpu` (legacy `Material3D.holdout` is also supported on `wgpu` and Vulkan, including printed holdouts). A positive `alpha_cutoff` makes a hard edge. Set `Material3D.matte_group: u8` (`0u8` none, `1u8` R, `2u8` G, `3u8` B) to write antialiased RGB coverage into [`BLOODSHOT_AOV=matte`](rendering.md#inspect-the-light-passes) (MetalRT, Linux/Windows CPU, `wgpu`/WGSL and Vulkan). Inspect silhouettes against both black and white.

> **Deprecated compatibility paths:** Avoid packing dermis/thin-region tissue weights into `roughness_map.g/.b` (use `MaterialMasks3D` / `masks.subsurface` instead) and avoid `Material3D.holdout` (retained only for legacy scenes to stop the camera at the object while keeping foreground media and the linear backdrop; prefer `Material3D.matte_group` with `BLOODSHOT_AOV=matte` for compositing mattes).

## Shader-time weathering, crevice AO and triplanar maps

Prefer `Material3D.weather` ([`Weathering`](../../../src/shading/materials/weathering.blood)) and `Material3D.triplanar_scale` before CPU-baking extra 2D grime or mottle maps. Both pack into the deduplicated `BsMatExt` side-table (**240 B / 60 words**, 16-byte aligned; zero bytes and bit-identical at defaults). The Linux/Windows CPU tracer supports all **23/23** `MaterialMasks3D` slots (`slots[23]`), lazy linear RGBA alpha mipmaps (`.a()` masks including `weave.warp`, allocating no extra memory for opaque maps), scalar and masked `transmission_roughness`, `matte_group`, `specular_aa`, `weave_warp`/`weft_*`, `dielectric_priority`, `triplanar_scale`, `wetness_mesh_uv`, and all 6 weathering flags. Together with `medium_id` (`Medium3D` / `Vol3D` including `skin_frost`, dual-lobe HG, and `light_sampling`), the `Weave` sheer/microcylinder words (`sheer`, `fiber_tt`, `fiber_tint`), and `diffuse_trans_color` (`Material3D.diffuse_transmission_color`, word 59), Linux/Windows CPU covers all **60/60** `BsMatExt` words (reserved bits rejected on all hosts and CPU `--lint`), plus analytic `SphereCloud3D` (including `Droplet` motion/stretch/tint, per-sphere quaternion `rotations`, and the 9 PBR maps).

`wgpu` supports all **23/23** `MaterialMasks3D` slots, all six weathering flags, `triplanar_scale`, `specular_aa`, `dielectric_priority`, `matte_group`, `diffuse_transmission_color`, `wetness_mesh_uv`, `weave` including sheer porosity and microcylinder cloth, active mesh `Medium3D` / `Vol3D`, `Material3D.holdout` and analytic `SphereCloud3D` surface hooks. A visible object carrying `medium_id` triggers [CPU fallback under `auto`]](https://github.com/anomalyco/bloodshot/blob/dev/docs/setup.md#wgpu-media-and-fallback) if it is a sphere cloud or a mesh without an attached medium table. The CPU tracer ignores sphere `medium_id`.

Vulkan supports world-space `triplanar_scale`, `specular_aa`, `dielectric_priority`, `matte_group` and `diffuse_transmission_color` (plus OpenPBR LTC fuzz, `Material3D.fiber`, subsurface scattering via Burley diffusion and `subsurface_random_walk`, parallax occlusion mapping via `height_map`/`height_scale`, straight print ink, `Material3D.holdout` including printed holdouts, painted `alpha_map` cutouts, 3-band Cauchy `dispersion`, homogeneous glass volume scattering, participating `Air3D`, static `Mist3D`, `Pane3D`, `Scene3D.optical_shell`, `Scene3D.star`, and procedural surface detail including `Grain3D` grain/agate/knit/weave, `wear`, scalar `weathering`, `wetness` and `wetness_map`), and rejects all other active `MatExt` fields (including `wetness_mesh_uv`, `Material3D.weather`, masks and `weave`), `Medium3D` and `SphereCloud3D`.

- **World-space triplanar PBR maps:** set `triplanar_scale > 0.0` (tiles per world-space scene unit, e.g. `0.5` for a 2 m tile) to sample `albedo_map`, `roughness_map`, `metallic_roughness_map`, `metallic_map`, `emissive_map`, `ao_map`, `normal_map`, `coat_roughness_map`, `coat_normal_map` and `wetness_map` without UV stretching on boxes, extrusions and bevels, with blended normal reorientation. POM is skipped when active; `alpha_map` stays in mesh UVs. Set `wetness_mesh_uv: true` to keep `wetness_map` in unscaled (`1.0`) mesh UVs even when `triplanar_scale > 0.0` or `uv_scale != 1.0` (e.g. a clamped `[0, 1]` puddle or condensation mask over tiled stone or glass).
- **Ray-traced crevice AO:** set `weather.ao_strength` (`0..1`, default `0.0` — distinct from `Material3D.ao_strength`, which scales the baked 2D `ao_map`), `ao_radius` (world units, e.g. `0.15`) and `ao_color` (linear RGB multiplier, default `(0.06, 0.045, 0.035)`). Fires 2 short cosine-hemisphere rays on primary hits and 1 on the first bounce, darkening crevices, lifting roughness toward `0.92` and dulling metalness. AO rays use transparency-aware shadow visibility, so `transparent_shadows: true` glass, clear thin-wall/non-dispersive glass, `Pane3D`, `optical_shell`, open-air `Vol3D` and `alpha_map` cutouts or faint mist attenuate instead of fully darkening surfaces right behind them.
- **Layered 3D weathering:** `mottle`, `roughness_breakup` and `micro_bump` (scaled by `scale`, cycles/unit) evaluate ray-cone band-limited 3-octave world-space noise with analytic gradients. `grime_amount` / `grime_color` / `grime_height` / `grime_base_y` add rising damp or splashback; `streak_amount` / `streak_scale` add vertical rain streaks on steep faces; `top_amount` / `top_color` / `top_roughness` / `top_threshold` settle dust, moss or snow on upward-facing bumped normals. All run before `wetness`, so puddles pool cleanly over weathered surfaces.
- **Per-vertex wear and dynamic paint:** `Paint3D` carries `roughness_delta` and `metallic_delta` in `[-1, 1]` (applied after maps, clamped to `[0, 1]`, supported across all backends and by `Scene3D.dynamic_paint`). Call `bake_mesh_wear(mesh, WearOptions { ... })` for deterministic, position-welded convex edge wear and concave cavity darkening (works on split-normal boxes and extrusions), then upload with `g.painted_mesh(move mesh, paint)?` (or `g.painted_dynamic_mesh(move rest, paint, two_pose)?` + `s.dynamic_paint(dyn, paint)` for deforming meshes).
- **Text-to-texture (signs, labels, plates):** use `rasterize_text(w, h, text, TextRasterOptions { size_px, face, align, tracking_em, line_height_em, x_px, y_px, color, background })?`, stamp onto an existing `Color2D` with `img.draw_text(text, opts)?`, and measure with `measure_raster_text(text, opts)?` (`needs { TextHost } fails { Error }`, 4×4 supersampled across macOS/Linux/Windows — composes directly with `upload_srgb` via `?`). Register custom `.ttf`/`.otf` faces into slots `16..=255` with `register_font_file` / `register_font_face`.
- **Compressed PNG export:** `bloodshot.measure.encode_png_rgb` and `encode_png_rgba` emit lossless adaptive-filtered DEFLATE (level 6) PNGs.
- **Bumped glass and OIDN:** normal-mapped, procedurally bumped, weathered or rough (`transmission_roughness > 0`) glass keeps its own perturbed normal in `guide.normal` under `split_glass: true` instead of being overwritten by the surface behind it. Smooth clear glass still forwards the substrate normal.
- **Tinted glass/water shadows vs. `Trace3D.photons`:** set `Material3D.transparent_shadows: true` (default `false`) on closed solid or thin-wall dielectrics (`ior > 1`, `transmission > 0`) for clean, noise-free sunlit glass cups, terrariums and swimming-pool interiors (direct shadow rays pass through up to 8 interfaces attenuated by Schlick Fresnel `(1 - F)` and Beer-Lambert `exp(-sigma_a * dist)`, or `albedo` when `sigma_a` is zero — set `albedo: v3(1, 1, 1)` for untinted clear glass). Note that `transparent_shadows` traces **straight, unrefracted** shadow rays (no Snell shift). For real focused caustics on **MetalRT**, set `Trace3D.photons` (up to `33_554_432` / `1 << 25` per light, dispatched in 4M chunks, zero cost when `0`) with `Spot3D { caustics: true }` and/or `Trace3D { sun_caustics: true }` for `Scene3D.directional` suns (aimed tightly at the shadow-casting dielectric casters' bounding sphere and launched outside the full scene AABB so roofs, skylights and mullions shadow the caustic, with solar-disk angular jitter). MetalRT photons support stochastic Fresnel reflection on solid and thin-wall dielectrics (reflective caustics onto walls and ceilings, keeping `MediumStack` intact and honoring `specular_weight` on thin-wall glass), nested-dielectric `MediumStack` Beer-Lambert absorption, and a world-space spatial-hash caustic cache (auto-sized from caster extent, pixel pitch and photon count) so **underwater** (`inside >= 0`), **post-refraction** (seen through water or glass), reflected and secondary diffuse caustics render without double-counting the crisp screen-space splat used on direct unrefracted primary hits. Screen-space gathering uses unbumped geometric normals (so strongly normal-mapped plaster and stone do not collapse the kernel) and composites **before** OIDN when `BLOODSHOT_DENOISE=oidn` to suppress 1-of-3-band spectral dispersion speckle (after à-trous otherwise). Keep `transparent_shadows: false` (default) on refractive caustic casters: `transparent_shadows: true` skips marking transmitted photons to avoid double-counting straight-line shadow rays, while still passing photons to deeper casters and allowing Fresnel-reflected caustics. Linux CPU/WGSL remains finite-`Spot3D` in-air only (capped at `8_388_608` / `1 << 23`) for now.
- **Clear glass & faint stochastic `alpha_map` under OIDN:** with `denoise_passes: 0`, smooth un-bumped **solid dielectrics** (`transmission_roughness <= 0.06`), `Scene3D.optical_shell` and `thin_thickness > 0` glass automatically forward the transmitted substrate's `guide.albedo` (modulated by deterministic Beer-Lambert `exp(-sigma_a * dist)`) and `guide.normal` (keeping the outer glass normal on total internal reflection, and stopping at bumped/frosted glass or volume scatter), keeping detail inside vials, bottles and water sharp and reducing frame-to-frame OIDN flicker while leaving `denoise_passes > 0` à-trous and `photon_guide` untouched. When rendering through smooth solid glass (`denoise_passes: 0` OIDN `guideChain`) into a **scattering liquid**, set `BLOODSHOT_DENOISE_AUX=prefilter` to cut guide speckle sharply while keeping glass rims crisp (`auto`, the default, already does this for a `Medium3D` with `light_sampling`). `CanvasSpec { deep: true, .. }` also accepts `Scene3D` scene-linear plates with `CinemaGrade` for 16-bit linear grading before the final dithered output. Faint stochastic `alpha_map` cards (`alpha_cutoff: 0.0`, `alpha < 0.35`, e.g. steam/mist wisps) skip writing hard discontinuities into `guide.albedo`/`guide.normal` so `BLOODSHOT_DENOISE_AUX=clean` stays stipple-free; cards at `alpha >= 0.35` (foliage) are unchanged.
- **Boundaryless open-air `Vol3D` / `Medium3D` (MetalRT, Linux/Windows CPU and `wgpu`):** attach `Medium3D` with `Material3D { ior: 1.0, transmission: 1.0, medium }` for open-air steam, mist or localized haze with zero Fresnel boundary, no `split_glass`, no consumed bounce and ratio-tracked voxel shadow transmittance (an empty `Vol3D` is invisible; zero-density `Medium3D` and empty plumes automatically stay on `tier=surface`, while any active `Medium3D` uses `tier=full`). Up to 8 closed, shear-free 12-triangle `ior == 1.0` `Medium3D` boxes (with no priority, matte, holdout, alpha or shadow-group overrides, and no panes, plumes, cryo, mist or air) take an analytic-OBB fast path outside the TLAS.
- **Brushed metals (`anisotropy`):** `anisotropy > 0` stretches highlights along the UV `U` tangent; `anisotropy < 0` stretches along `V`. On `Mesh3D.lathe_profile` (`arclen_uv: true`, `U` around circumference, `V` along axis), circumferential brushing gives a vertical highlight band, so use **negative** `anisotropy` (requires real mesh UVs, not `triplanar_scale` alone). Starting recipes: aged brushed brass (`albedo: V3.srgb(212, 174, 102), metallic: 1.0, roughness: 0.24, anisotropy: -0.60, weather: Weathering { ao_strength: 0.55, ao_radius: 0.025, ao_color: v3(0.18, 0.13, 0.07), mottle: 0.12, roughness_breakup: 0.10, scale: 18.0 }`); brushed stainless (`albedo: V3.srgb(205, 208, 212), metallic: 1.0, roughness: 0.20, anisotropy: -0.65, weather: Weathering { ao_strength: 0.45, ao_radius: 0.02, mottle: 0.08, roughness_breakup: 0.08, scale: 22.0 }`).

## Recipes that hold up beside a photograph

These four came out of shots tuned against reference pictures. Lengths are metres. Settle the light first: one soft window and one small hard source say more about a surface than any change of color.

**Silk satin.** A deep dye under a pale, narrow highlight is what reads as silk. `uv_scale` counts tiles across the cloth. [Drape it](simulation.md#hit-and-break) as woven cloth, or it will hang like rubber however good the material is.

```blood
priv fn satin(mut g: bloodshot.Geometry3D) -> bloodshot.Material3D fails { bloodshot.Error } {
    let yarn = bloodshot.weave_satin(1024u32, 1024u32, bloodshot.WeaveSpec { warp_count: 100u32, weft_count: 100u32 })
    let cover = yarn.warp.upload_linear(mut g)?
    bloodshot.Material3D {
        albedo: bloodshot.v3(0.155, 0.0037, 0.0205), roughness: 0.42, anisotropy: 0.65
        base_ior: 2.0, specular_tint: bloodshot.v3(1.0, 0.28, 0.30)
        weave: bloodshot.Weave {
            warp: cover.r(), weft_tint: bloodshot.v3(0.75, 0.40, 0.50), weft_roughness: 0.62, weft_anisotropy: 0.60
        }
        normal_map: yarn.height.to_slope(0.4, .Repeat).upload_normal16(mut g)?, specular_aa: 1.0
        diffuse_transmission: 0.26, diffuse_roughness: 0.45, fuzz_weight: 0.06, uv_scale: 40.0
    }
}
```

**Concrete dust.** Pale dust needs a single-scattering albedo of 0.985 to 0.99. At 0.95 it already looks like soot. Light it from behind and to one side, so its edge glows and its core stays grey. Then fill it with solid grit: thousands of chips, many tiny ones and a few large.

```blood
priv fn dust(mut g: bloodshot.Geometry3D, puffs: [bloodshot.Puff]) -> bloodshot.Medium3D
    needs { std.tasks.Tasks } fails { bloodshot.Error } {
    let cloud = bloodshot.bake_billows(puffs, bloodshot.v3(-1.0, 0.0, -0.8), bloodshot.v3(1.4, 1.6, 0.8), 0.008,
        bloodshot.BillowSpec { octaves: 7, relief: 0.76, edge: 0.15, wisp: 0.80 })?
    bloodshot.Medium3D {
        phase_back_weight: 0.20, phase_back_g: 0.30, max_steps: 3072, max_scatters: 128
        ..cloud.medium(mut g, 62.0, bloodshot.v3(0.988, 0.982, 0.972), 0.66)?
    }
}
```

**Dune sand.** A grain is far smaller than a pixel, so a dune is matte, soft and nearly free of sparkle. Take `mineral_tile(.Sand, MineralSpec {})`, a tile 0.24 m wide, then set `specular_aa: 1.0` and `normal_strength: 0.8` on its material. Put a low sun (about 14 degrees) across the ripples. For the rare glint, scatter a few thousand mica flakes about a millimetre wide with `metallic: 0.6, roughness: 0.16`. Never build the bulk out of visible spheres. The shape comes from [`SandSlope`](simulation.md#hit-and-break).

**Broken stone.** Put `mineral_tile(.Basalt, ...)` or `.ConcreteBroken` on a [spalled](simulation.md#hit-and-break) shard and tint it from `SpallMesh.verts`: pale dust in `cavity`, a weathered tone where `skin` is 1, and where `stone` is 1 a mineral color picked by `tone`. Raise `tint` before raising the lights when basalt goes black.
