# Follow a drop

Pick a visible parcel. Track it from reservoir to jet, ligament, free flight, contact, spread and final wet mark. At each handoff identify who owns the volume. A splash becomes implausibly heavy if the airborne parcel lands twice.

## Pick the surface

| What moves | Use | What to conserve |
|---|---|---|
| Finite pressurized spill in a box | [Spill3D](../../../src/sim/fluid/spill3d.blood) | At the first face crossing, carry time, volume and residual velocity into the deposit. |
| A drop sticks to a sphere | [WetShell3D](../../../src/sim/fluid/wet_shell.blood) | Unit sphere, tangent velocities in radii per source tick. Keep the pin until release. |
| Thin sheet stretches and tears | [LiquidWeb3D](../../../src/sim/fluid/liquid_web.blood) | Carry free flight on the same material sites. Account for released and retained volume. |
| Closed spray skin | [liquid_motion](../../../src/sim/fluid/liquid_skin.blood) | Solver lengths in, Y-up `(x,z,−y)` out. Each marker is ten little-endian floats. Keep its group and age. |
| Streaks on vertical glass | [WetFilm3D](../../../src/sim/fluid/wet_film.blood) | `receive` once, `drain` through time. The contact line can linger behind the descending body. |
| Pool on a horizontal stage | [WetPlate3D](../../../src/sim/fluid/wet_plate.blood) | Y up, outward flow can leave the chart. `Wake3D` velocity and wave speed use the time unit of `Landing3D.time`. |
| Static puddle on porous stone | `Material3D.wetness` / `wetness_map` | No extra mesh: linear R × `wetness`, exact IOR 1.333 delta Fresnel reflection, substrate darkening, and either a bound `coat_normal_map` (preserving `coat_normal_strength` and `flip_normal_y`, skipping procedural ripple taps across MetalRT, Linux CPU and WGSL) or the unchanged `texture_scale`-scaled built-in ripples when unbound. See [Wet stone and puddles](materials.md#wet-stone-and-puddles). |

For a sustained jet check `flow rate = section area × normal speed` against reservoir loss. Stretch an ellipsoid along flight by k and scale its other radii by `1/√k`. Vary thickness before the neck parts. Detached drops inherit the local velocity.

## Leave a mark

Build each requested state from a clean plate. `deposit` **adds** eligible landings; replaying the same list on a previously filled plate duplicates mass. This single oblique contact at time 0.2 leaves a skid:

```blood
priv fn skid(time: f32) -> bloodshot.Mesh3D fails { bloodshot.Error } {
    let plate = bloodshot.WetPlate3D.new(110, 0.02)?
    let drop = bloodshot.Landing3D {
        contact: bloodshot.v3(-0.27, 0.0, -0.07)
        velocity: bloodshot.v3(0.117, 0.0, 0.0)
        radius: 0.067, time: 0.2
    }
    plate.deposit([drop], time)
    plate.mesh()
}
```

Expect an empty mesh at 0.2 and a connected patch later. Skip empty meshes. Bake the others into the geometry bank and instance at the strike. U encodes optical thickness, V runs across the grain. A fresh level field plus a moving normal gives a different silhouette from an actual deposited pool.

## Build a hollow crown

1. Pick a compact window aligned to the [shallow film](simulation.md#the-study-shelf). Use `WetPlate3D.impact_box` for the local domain. Length and time units must agree: gravity is L/T², surface tension divided by density is L³/T².
2. Seed the bed from its current state with `FilmTransfer3D.begin`. Introduce the incoming volume once with `ImpactGrid3D.drop` or `ligament`. The markers share one velocity grid. Pressure acts on their union, leaving an actual cavity where the drop entered.
3. `advance` in source time. Compare the crown from above and at a grazing angle. More PIC interpolation damps the sheet; more FLIP carries velocity changes forward and can preserve noise. Check convergence before changing `flip`.
4. Use `break_rim` once, after the ejecta clears the bed. It redistributes existing motion. `couple` the boundary to the moving film and `finish` the transfer at the end. `ImpactGrid3D.surface` combines the volume and surrounding sheet into one optical surface. Avoid a second reflective plane across the cavity.
5. Use `WavePatch3D` for short traveling ripples, sharing one boundary and one optical thickness. Check a wave crossing the patch edge. For long takes, freeze [ImpactState3D](../../../src/sim/impact/impact_checkpoint.blood) only after a complete tick. Restore ordered markers, transfer and wave history together.

**Proof:** dry plate, one drop, two intersecting drops, full spill. Check first touch, maximum cavity, rim breakup and quiet aftermath. Use a narrow reflected source with dark gaps. If the crown looks solid, inspect the silhouette, surface closure and overlapping dielectrics before tuning the reflection.

## Surface arbitrary SI particles

For general Y-up SI-unit particle sets at any world offset or scale, use [surface_liquid](../../../src/sim/fluid/surface_aniso.blood) (or `surface_liquid_par` under `std.tasks.Tasks`, bit-identical to serial) instead of the legacy fixed-box `liquid_motion`. It builds sparse `8^3` bricks over `SdfGrid` with Yu-Turk anisotropic kernels (`SurfaceMode.Anisotropic`) or fast `SurfaceMode.ZhuBridson` drafts, applies volume-preserving Taubin smoothing and 8-corner trilinear gradient normals ([surface_filter.blood](../../../src/sim/fluid/surface_filter.blood)), interpolates 1:1 `velocities` for deformation motion blur, and routes particles with fewer than `isolated_neighbors` neighbors into `droplets` (pack them with `surf.to_sphere_cloud()` for static spheres, or `surf.to_sphere_cloud_shutter(shutter_s)` to store full-shutter displacement `velocity * shutter_s` for motion blur; negative/non-finite `shutter_s` clamps to `0.0` leaving the sidecar empty, and non-finite or overflowing displacements zero out to static spheres).

```blood
let surf = bloodshot.surface_liquid(particles.view_of(), bloodshot.LiquidSurfaceOptions {
    voxel_size: 0.002,
    smooth_radius: 0.006,
    mode: .Anisotropic,
    smooth_iters: 2u32,
})?
let water = bloodshot.LiquidPreset.water()
let meniscus = bloodshot.MeniscusOptions.from_contact_angle(
    water.capillary_length(9.81), water.contact_angle_rad,
)
let spray = surf.to_sphere_cloud_shutter(1.0 / 120.0) // or surf.to_sphere_cloud() when static
let mesh = move surf.mesh
bloodshot.apply_meniscus(mut mesh, glass_wall_sdf, meniscus)
let mat = water.material()
```

[LiquidPreset](../../../src/sim/fluid/liquid_presets.blood) provides SI physical and optical constants for `water`, `seawater`, `blood`, `honey`, `whiskey`, `milk`, `olive_oil`, and `mercury`. `LiquidPreset.material()` enables `transparent_shadows: true` on clear liquids; when using `Trace3D.photons > 0`, set `transparent_shadows: false` on the photon-casting liquid material so forward caustics are not bypassed by straight-line NEE. At the bake or host edge (`needs { std.sys.Fs }`), seal and reload deterministic per-frame solver snapshots with [SimCache](../../../src/sim/fluid/sim_cache.blood) (`SimCache.new(dir, recipe)`, `write_frame`, `read_frame`); keep `surface_liquid` itself pure inside `build` and `draw`.

## Viscous liquids, semi-implicit tension, and `LiquidWorld` surfacing

[LiquidWorld](../../../src/sim/liquid/types.blood) pairs with [viscosity.blood](../../../src/sim/liquid/viscosity.blood) and [tension.blood](../../../src/sim/liquid/tension.blood) in pure Blood (SI units, deterministic, zero cost when inactive):

- **Variational implicit viscosity:** Set `viscosity` (Pa·s) or `viscosity_model` (`ViscosityModel.Newtonian`, `.CarreauYasuda`, `.Casson`, or `ViscosityModel.blood()`), or copy a preset with `LiquidConfig.with_preset(config, LiquidPreset.honey())`. Solves the coupled 3D Batty & Bridson (2008) SPD system in `f64` (Jacobi-PCG, peak count in `LiquidStats.viscosity_iters`) with natural zero-traction free surfaces and configurable `wall_no_slip` (`0` free-slip to `1` no-slip). Skipped bit-identically when `viscosity <= 0` and `viscosity_model` is `.Newtonian`.
- **Semi-implicit surface tension & wetting:** Set `implicit_tension: true` for the Schroeder et al. (2012) Laplace-Beltrami narrow-band SPD solve (stable well past `10x` the explicit Brackbill capillary-CFL step without clamping `surface_tension`). Tune `contact_angle_rad` (`pi/2` neutral, `< pi/2` hydrophilic, `> pi/2` hydrophobic) and `adhesion` (m/s²) for Young-Dupré wall clinging and contact-line spreading/beading.
- **Direct surfacing bridge:** Call `world.to_surface_particles(radius)` (pass `0.0` for the nominal solver radius; split/merged particles scale by `mass^(1/3)`) and feed the slice straight to `surface_liquid`. Pack routed `surf.droplets` with `SphereCloud3D.push_droplet(Droplet { position: d.position, radius: d.radius, velocity: d.velocity.mul(shutter_s) })` for motion-blurred spray.

## Ocean, dispersive ripples, and condensation rivulets

The solvers in `src/sim/waves/` are pure-Blood, deterministic and SI-unit (`m`, `s`, `kg`, `N/m`, `rad`). Only `Ocean.bake_view` and `Ocean.bake_coastal_view` need a capability, `std.tasks.Tasks`:

- **Open ocean and pools ([Ocean](../../../src/sim/waves/ocean_fft.blood)):** Closed-form `t_s -> OceanFrame` multi-cascade Tessendorf FFT using `OceanSpectrum` (`.Tma`, `.Jonswap`, `.Phillips`) and `OceanSpread` (`.DonelanBanner`, `.CosSquared`) with `swell` tightening and exact capillary-gravity dispersion (`wave_dispersion`). Leaving `OceanConfig.cascades` empty builds four non-harmonic tiles (`250`, `47`, `9.3`, `1.7` m) with contiguous band-pass cutoffs to prevent double-counting and visible tiling. Set `loop_period_s: .Some(T)` for seamless loops. Call `evaluate(t_s)` + `OceanFrame.sample(x, z)`, `bake_mesh(t_s, opts)` (`Mesh3D` + 1:1 per-vertex Jacobian `foam`), or `bake_maps(t_s, opts)` (`displacement`, signed tangent-space `normal` for `Color2D.upload_normal16`, `foam`, `jacobian`). Reusable normalized `ifft_1d` and `ifft_2d` live in the same file.
- **A sea for one camera ([Ocean.bake_view](../../../src/sim/waves/ocean_view.blood)):** `ocean.bake_view(t_s, OceanView { eye, target, fov_y_deg, .. }, OceanFoam { .. }, OceanOptics { .. })?` (`needs { std.tasks.Tasks }`) lays its grid out from the lens, so waves stay sharp close by and calm at the horizon. Slopes finer than a texel become `roughness` instead of shimmer. `bake_mesh` drops them. You get a `mesh` for [`DynamicMesh3D`](geometry.md#place-and-deform) and maps that share its UVs. Shade it as an opaque surface:

    | Map | Upload | Material |
    |---|---|---|
    | `normal` | `upload_normal16` | `normal_map` |
    | `roughness`, raised to about 0.7 under foam | `upload_linear` | `roughness_map`, with `roughness: 1.0` |
    | White times `foam` in a `Color2D` | `upload_srgb` | `albedo_map`, with `albedo: v3(1, 1, 1)` and `base_ior: 1.34` |
    | `glow` | `upload_hdr16` | `emissive_map`, with `emission: v3(1, 1, 1)` |

    `aeration` is the foam before it was torn into lace. Add a little pale green to the color where it is high.
  - **Foam:** `bias` and `gain` decide how much breaks. `breaker_m` ignores ripples too short to trap air. `lasting` caps how solid old foam stays, `relief_m` gives it thickness and `streaks` pulls it into lines along the wind. Set `drift_m_s` (`>= 0`, default `0.0`) to advect aged Jacobian foam history downwind and `stretch` (`>= 1.0`, default `1.0`) to elongate cellular lace along the wind. Raise `steps` if a fast crest leaves bands in its trail. The history loops when `loop_period_s` is set.
  - **Light in the water:** `glow` combines single scattering, three-octave forward multiple scattering (with unreduced `sigma_a`), and Kubelka-Munk similarity-theory diffusion modulated by entrained-bubble aeration. Give `OceanOptics` the real 1× sun irradiance in `sun`, the mean radiance of the sky in `sky`, and the brighter sky within 30 degrees of the sun in `sunward`. Defaults (`multi_scatter: 1.0`, `bubble_scatter: 0.8` m⁻¹ at full aeration) keep deep troughs dark while giving aerated backlit crests a jade/emerald glow without inflating `sun`; set `multi_scatter: 0.0` for exact single scattering or `bubble_scatter: 0.0` for bubble-free water.
  - **Coastal surf, bathymetry, and spindrift ([OceanCoast](../../../src/sim/waves/ocean_coast.blood)):** Bake a seabed elevation `Field2D` (`>= 0` land, `< 0` water) with `OceanCoast.from_bed(bed_y, OceanCoastSpec { .. })?` (exact anisotropic 2D EDT seeded at sub-cell zero crossings; query with `coast.sample(x, z) -> OceanCoastSample`, smoothly blending to `-open_depth_m` outside the box). Call `ocean.bake_coastal_view(t_s, coast, OceanViewOptions { view, foam, optics })?` (`needs { std.tasks.Tasks }`) for shoaling, shoreline chop damping, surging run-up, live-waterline contact foam, warped surging/receding lacy surf bands, depth-limited reef breaking, and shallow-water optics (`OceanOptics.bed_albedo`, `shallow_scatter`, `shallow_depth_m`). Call `ocean.surf_mist(t_s, coast, OceanMistSpec { .. })?` for deterministic, stateless `Vec<OceanMistPuff>` (`pose: Transform3D`, `mist: Mist3D`) spindrift puffs above crashing surf. Both `surf_period_s` and `life_s` quantize to divide `OceanConfig.loop_period_s` when looping.
  - **Discrete crest spray ([Ocean.crest_spray](../../../src/sim/waves/ocean_spray.blood)):** `ocean.crest_spray(t_s, OceanSpraySpec { .. })?` returns deterministic, stateless `Vec<Particle>` droplets (default `0.5–8 mm` radii, skewed toward fine spray) launched from breaking crests (`jacobian < bias`) above mean sea level and integrated in closed form under gravity and size-dependent linear drag toward the ocean wind. When `OceanConfig.loop_period_s` is set, emission slices divide the period evenly and wrap both birth times and seeds for a seamless loop. Pack into `SphereCloud3D.push_droplet` with `vel.mul(shutter_s)` for motion-blurred drops.
  - **Weather:** put the low sun behind the waves and a real cloud deck in the sky. An even sky makes even water.
- **Interactive dispersive ripples ([RippleField](../../../src/sim/waves/iwave.blood)):** Tessendorf `iWave` 2D heightfield with a precomputed Bessel `J_0` capillary-gravity convolution kernel and deterministic CFL substeps. Mask solids with `set_obstruction` / `set_obstruction_disc` (`0` = solid, `1` = open, symmetric PSD `O G O` reflection), couple background waves with `set_ambient`, inject impulses with `push_drop` / `push_wake`, choose `RippleBoundary.Absorb` (sponge border) or `.Periodic`, and read back via `sample_height`, `to_height_field`, `to_normal_map`, or `to_mesh`.
- **Condensation droplets and running rivulets ([RivuletSim](../../../src/sim/waves/rivulet.blood)):** 2D pane simulator (`+y` down-slope) with seeded nucleation, condensation growth, Furmidge contact-angle hysteresis (`RivuletConfig.critical_radius`), micro-roughness meandering, wet-trail attraction, exponential evaporation, optional volume-conserving satellite bead shedding, and exact `f64` volume- and momentum-conserving coalescence. `bake_maps()` emits `wetness` (for `Material3D.wetness_map` with `wetness_mesh_uv: true`), spherical-cap + streak `height`, and signed tangent-space `normal`; `to_mesh(rings, segments)` builds closed, outward-CCW 3D droplets capped on `z = 0` facing `+Z` (`+Y` up, asymmetric teardrops when sliding) with bottom-up UVs matching `bake_maps()`.
