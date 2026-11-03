# SRRS RAW Add-Snow

This folder adds SRRS snow masks to Bayer DNG files and renders the result with
the supplied OpenCV source-match ISP. The default workflow now derives an
effective DNG color profile for each scene before adding snow, so the renderer
does not fall back to identity camera RGB or retain the original green cast.

## RAW-domain compositing

SRRS is used as a particle-shape source rather than a full-frame overlay. The
script extracts individual connected snow templates from two `Small Snow` and
two `Big Snow` masks. Big templates contribute shape only: every particle is
rescaled before placement, so the original large foreground blobs never reach
the output unchanged. Source masks are not reused in the same run.

```text
near: 9-11 px, opacity 0.40-0.65, blur sigma 0.70-1.10, coverage 1.4%
mid:   6-10 px, opacity 0.55-0.80, blur sigma 0.30-0.70, coverage 2.0%
far:    2-5 px, opacity 0.75-0.95, blur sigma 0.00-0.30, coverage 2.0%
```

The combined coverage is composited before demosaicing, in
black-level-corrected linear sensor space:

```text
scene_signal = max(raw - black, 0)
snow_signal = (white - black) * snow_level * neutral_response
raw_snow = scene_signal * (1 - alpha) + snow_signal * alpha + black
```

Near particles are placed first, then mid and far particles. A tier-specific
spacing mask prevents individually valid flakes from touching and becoming one
large connected white patch. A shared smooth density field creates natural
clusters and sparse gaps instead of a uniform dot pattern. Coverage is produced
primarily by particle count.
After CFA integration, one bounded linear alpha scale calibrates the final
fraction with `alpha > 0.10` to `5.0%`; no nonlinear coverage gamma is used.

The final calibrated alpha is measured again at `alpha > 0.10`. Its largest
connected component must have a bounding box no larger than `15 x 15` pixels.
Because CFA-safe alpha is constant inside aligned `2 x 2` Bayer cells, accepted
components will commonly top out at `14 x 14`; no oversized candidate is kept.

When a per-scene RGB reference is supplied, `neutral_response` is computed by
solving the fitted camera-to-linear-sRGB transform for an equal `[1, 1, 1]`
output. With a supplied or embedded DNG profile, it uses `AsShotNeutral`, the
inverse of the DNG camera white-balance gains. In both modes, snow has the
camera-RGB ratio of a neutral white. Without either a reference fit or a valid
embedded DNG profile, the script now fails rather than silently using
`[1, 1, 1]`, because equal sensor codes do not generally render as white.
Before the RAW blend, alpha is Gaussian-prefiltered with
`sigma=0.8` RAW pixels and area-averaged over each `2 x 2` Bayer cell by
default. This approximates optical prefiltering before CFA sampling and
prevents single-sample snow particles from becoming pink, green, or blue
demosaic artifacts. Use `--no-cfa-safe-alpha` only for an intentional
raw-mosaic stress test.

The output keeps the input Bayer samples, bit depth, black/white levels, CFA,
and DNG metadata. When calibrated, it adds `ColorMatrix1`, `AsShotNeutral`,
and `CalibrationIlluminant1` to the output DNG. No RGB conversion or
re-mosaicing occurs in the add-snow stage.

## Color profile modes

`run_add_snow.cmd` uses the recommended per-scene mode. It fits each original
`sceneXXXX/vis_raw.dng` to the corresponding `sceneXXXX/vis_rgb.png` with the
same OpenCV pre-processing stages used by the renderer. The fitted profile is
embedded in its snow DNG and recorded in `snow_manifest.json`.

For a known, shared camera calibration, replace `--reference-root` and
`--isp-root` with one `--color-profile` argument. The profile can be either a
calibrated DNG with `ColorMatrix1` and `AsShotNeutral`, or the JSON report
written by `calibrate_bayer_dng.py`.

The reference-derived profile is an effective scene calibration. It faithfully
matches the supplied target RGB, but it is not a unique factory camera profile.
A color chart captured under controlled illuminants is required for a profile
that should generalize across cameras and lighting conditions.

Reference fitting uses SVD-stabilized, guarded Huber refinement. An
ill-conditioned unweighted least-squares fit is first changed by an adaptive,
minimum SVD singular-value adjustment. The search chooses the lowest condition
number from 50 through 100 that stays inside strict reference-error limits. A
Huber candidate is then accepted only when its
matrix is finite and well-conditioned, its inverse produces a positive camera
white, its sRGB MAE improves materially, and its sRGB/linear RMSE stays within
bounded degradation limits. The manifest records the least-squares fit,
baseline stabilization, selected iteration, all candidate diagnostics, and
every rejection reason under `color_profile.fit_metrics.refinement`.
If the unweighted fit itself produces a non-positive camera white, the same
error-bounded search starts at condition number 5 and increases only as needed
to recover a positive, stable white point.

## Files

- `add_snow_to_dng.py`: RAW snow compositing, DNG profile fitting/loading, and
  calibrated DNG writing.
- `srrs_particles.py`: SRRS component extraction, three-tier particle resizing,
  blur, spacing, and coverage-by-count placement.
- `render_snow_dng_to_rgb.py`: renders snow DNG files and can reject identity
  camera-RGB fallback.
- `run_add_snow.cmd`: CMD launcher for calibrated RAW add-snow processing.
- `run_render_rgb.cmd`: CMD launcher for calibrated RGB preview rendering.

## Run

Prerequisite: Open Command Prompt with Conda available. The Conda `base`
environment needs `numpy`, `opencv-python`, and `tifffile`; the ISP folder must
contain `calibrate_bayer_dng.py` and `render_bayer_dng.py`.

```cmd
cd /d C:\Users\HP\Desktop\add_snow
run_add_snow.cmd
run_render_rgb.cmd
```

The launchers write to `snow_dng_color_new` and
`snow_rgb_opencv_source_match_color_new`; they do not overwrite existing snow
results. `run_render_rgb.cmd` enables `--require-dng-color`, so it fails rather
than silently producing a green identity-camera preview. The reference-derived
profile is fitted before display rendering, so the calibrated launcher uses
`0 EV` and no tone mapping; apply a separate display look only after creating
the color-correct preview.

## Parameters

- `--snow-level`: camera-linear snow radiance relative to the usable sensor
  range. It is independent of particle density and opacity. The default is
  `0.92`, and the recommended neutral-highlight range is `[0.88, 0.96]`.
- `--target-coverage`: target image fraction above the alpha coverage
  threshold; default `0.05`. Set `0` to disable coverage calibration.
- `--coverage-threshold`: alpha value used to define coverage; default `0.10`.
- `--min-alpha-scale` / `--max-alpha-scale`: permitted final linear alpha
  correction after CFA integration; default `0.75-1.30`.
- `--max-flake-width` / `--max-flake-height`: hard final connected-component
  bounding-box limits at the coverage threshold; default `15 x 15` pixels.
- `--candidate-trials`: maximum particle syntheses tested per scene; default `8`.
- `--accepted-candidates`: stop after this many valid pairs and select the
  lowest-distortion score; default `1`.
- `--seed`: makes mask assignment repeatable.
- `--limit`: optionally process only the first N sorted scenes.
- `--cfa-safe-alpha` / `--no-cfa-safe-alpha`: enable or disable the default
  Bayer-cell alpha integration.
- `--cfa-prefilter-sigma`: Gaussian prefilter scale in RAW pixels before
  Bayer-cell averaging; `0.8` is the calibrated default, and `0` disables it.

This remains a sensor-domain compositing approximation. It does not model
depth-dependent occlusion, lens defocus, spectral sensor response beyond the
neutral camera ratio, or photon/shot noise.

`snow_manifest.json` records Small/Big template sources, extracted-template
counts, each tier's particle count, size, opacity, blur, spacing and coverage,
candidate rejection counts, the `15 x 15` bound, final connected-component
measurements, linear alpha scale, fixed snow radiance, and achieved coverage.
