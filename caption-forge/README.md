# Caption Forge

A production-minded **cinematic caption and typography engine** for vertical short-form video, built as an
extension of the WebGL2 + GSAP caption lab this repository started from. The old lab drew per-letter quads and drove
them with GSAP timelines. This version replaces that with ten independent systems: a deterministic timeline, an
MSDF typography pipeline, a material shader library, natural-material simulations, a computer-vision layer for
subject-aware compositing, speech intelligence, a camera rig, a layout brain, a compositor with real multi-pass
rendering, and a frame-exact export path.

It is not a captions library with a bounce preset. Every effect that claims geometry, simulation or compositing
runs an actual algorithm — distance fields, Verlet cloth, shape matching, metaballs, Voronoi fracturing, Lucas–Kanade
optical flow, YIN pitch tracking, DTW alignment, separable bloom pyramids and shutter-window subframe accumulation.

```
npm start        # zero dependency static server on http://127.0.0.1:8080
npm test         # 107 unit tests, no browser required
npm run check    # GLSL contract audit + import graph audit + tests
```

Open the studio, press **Align to audio** to run speech intelligence on the bundled reel, drop a vertical clip to
run real subject segmentation, then **Verify determinism**.

---

## What is in the box

| System | Module | What it actually does |
| --- | --- | --- |
| Typography construction | `src/typography/` | Felzenszwalb EDT → signed distance fields, three-channel glyph encoding, optical kerning from sidebearings, DP line breaking with pause and widow penalties, syllabifier |
| True 3D rendering | `src/gl/shaders.js` | Instanced glyph quads, SDF raymarched extrusion with bevel, perspective division in the vertex stage, 96-step sphere tracing |
| Material shaders | `src/materials/palette.js`, `src/gl/shaders.js` | Thin-film interference over three spectral samples, Schlick fresnel, anisotropic GGX, transmission, emissive soft-knee bloom prefilter |
| Natural typography | `src/natural/` | Verlet cloth, shape-matching soft bodies with area preservation, metaball liquid + marching squares, origami hinge grids, Voronoi fracture + rigid body, botanical growth, particle assembly |
| Subject analysis | `src/cv/` | MediaPipe selfie segmentation (local), guided-filter matte refinement, mask-distance depth field, spectral residual saliency (real 2D FFT), pyramidal Lucas–Kanade flow |
| Spatial compositing | `src/render/renderer.js` | Depth-split text groups, per-pixel occlusion against the subject matte, refraction sampling of the plate |
| Animation | `src/core/timeline.js`, `src/render/motion.js` | Keyframe timeline with staggered, seeded per-glyph tracks; per-word motion chosen from emotion pools |
| Speech intelligence | `src/speech/` | RMS envelope, YIN pitch, pause detection, syllable nuclei, DTW forced alignment, pseudo-phoneme spans, 12-emotion classifier |
| Camera | `src/camera/rig.js` | Path rig with dolly/orbit/roll, focus tracks, circle of confusion, parallax, focal compensation, motion-blur sample count |
| Composition | `src/compose/plan.js`, `src/cv/placement.js` | Saliency-aware placement inside platform safe zones, temporal coherence, adaptive contrast, emotion → style → camera routing |
| Export | `src/export/frames.js` | Frame manifests with digests, shutter-window subframes, PNG sequence naming, render-twice determinism harness |

## The 12 premium styles

Each style is a **composition** of the systems above, with its own render pass order, material, motion family and
camera preset. See `docs/STYLES.md`.

`subjectOcclusion` · `refractiveGlass` · `spectralGlow` · `floralGrowth` · `paper` · `fabric` ·
`liquidChrome` · `particleAssembly` · `editorialKinetic` · `cinematicPerspective` · `elastic` · `fractured`

## Where the 100 keywords live

`docs/KEYWORDS.md` maps all one hundred keywords to the module that implements them; `src/app/keywords.js` is the
single source of truth for that table and drives the studio's keyword browser. `tests/keywords.test.js` fails if
any keyword loses its implementation pointer.

## Emotion → typography

The classifier scores twelve emotion prototypes against a prosody descriptor (intensity, tempo, pitch height,
pitch variability, drift, pause ratio, brightness, tremor) plus a lexical cue table. Each emotion selects a style,
a camera preset and a motion pool; per-word recipes are drawn from that pool with seeded rotation so no two
adjacent words share a recipe. The user's table is reproduced verbatim in `src/speech/emotion.js`
(`EMOTION_TECHNIQUES`) and in `docs/STYLES.md`.

## Determinism

* The timeline is pure: `sample(t)` is a function of `t` and keyframe data only. No `Date`, no `requestAnimationFrame`,
  no accumulated state. GSAP is gone.
* Every stochastic decision (glyph seeds, particle targets, Voronoi sites, motion choice, layout jitter) draws from
  a seeded PRNG or integer hash.
* Export enumerates `frame / fps` times and can accumulate `N` shutter subframes per frame with running-average
  blending, so motion blur is a real integration rather than a directional smear.
* The studio can re-render a frame twice and compare pixel hashes, plus compare plan/scene digests of the whole
  composite.

## Architecture

```
src/core        math, springs, easing, timeline, clock, FFT
src/typography  SDF/MSDF generation, glyph metrics, optical kerning, line breaking
src/speech      prosody, DTW alignment, emotion + emphasis
src/cv           saliency, optical flow, matting, depth, placement, segmentation
src/natural     cloth, soft body, liquid, paper, fracture, botanical, particles
src/materials   BSDF/thin-film/tonemap maths and material registry
src/camera      camera rig, DOF, parallax, motion-blur sampling
src/compose     director: transcript + prosody → caption plan
src/styles      the 12 premium style compositions
src/gl          WebGL2 wrapper + GLSL ES 3.00 shader sources
src/render      glyph atlas, motion compiler, compositor
src/export      frame manifests and determinism harness
src/app         studio UI, keyword catalogue
vendor          bundled plates, audio, font and MediaPipe selfie segmentation (local only)
```

`docs/ARCHITECTURE.md` has the full data flow and the render pass order.

## Performance notes

* Glyph instances are packed into five `vec4` attributes and drawn with one instanced call per line.
* The bloom chain is six half-resolution levels with 13-tap downsample and 9-tap tent upsample.
* Subframes multiply cost linearly: `subframes = 2` roughly doubles frame time. The studio defaults to 2.
* The plate is graded and defocused in one pass; DOF is a separable-ish 5×5 kernel scaled by focus distance.

## Browser requirements

WebGL2 with `EXT_color_buffer_float` preferred. Everything else is optional: WebCodecs when available, MediaRecorder
otherwise, PNG sequence always. The engine never uploads footage anywhere; segmentation runs in the page.

## Honest limitations

* Monocular depth is a heuristic: matte distance transform combined with detail and saliency cues. It is a
  `DepthProvider`-shaped hole — swap in a real model by implementing `analyze()` in `src/cv/depth.js` and feeding
  the same field. The compositor and DOF already consume a depth field, so nothing else changes.
* Face landmarks are tracked as points through the optical-flow field rather than by a landmark model.
* DOF is applied to the plate, not per-glyph accumulation; glyphs are composited in depth groups.
* Video encoding is deterministic only on the PNG-sequence path; `MediaRecorder` output is real-time and therefore
  not bit-exact, which the export panel states.
* The glyph atlas is rasterised at one weight/size per atlas; variable-weight animation re-rasterises per bucket
  rather than driving a variable font axis live.

## Credits

Bundled plates, audio and font come from the original lab in this repository. Selfie segmentation is MediaPipe
(Apache-2.0), packed so it runs offline. Everything else is original to this repository.

## Scripts

| Command | Purpose |
| --- | --- |
| `npm start` | static server for the studio |
| `npm test` | unit tests (node:test, no dependencies) |
| `npm run check` | shader/uniform audit + unit tests |
| `node tools/gen-docs.js` | regenerate `docs/KEYWORDS.md` and `docs/STYLES.md` from code |
| `node tools/check-shaders.js` | GLSL version/legacy-token/uniform-contract audit |
| `node tools/check-imports.js` | every relative import resolves to a module that exports the named binding |
