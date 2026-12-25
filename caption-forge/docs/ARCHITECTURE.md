# Architecture

## Data flow

```
audio ──► prosody (RMS, YIN, pauses, nuclei) ──► baseline
                                    │
transcript ──► DTW forced alignment ┴─► word timings ──► segments
                                                          │
video ──► segmentation ──► guided-filter matte ──► depth field ──► saliency
                                                          │
                                     ┌────────────────────┴─────────────────────┐
                                     ▼                                          ▼
                            compose/plan (director)                     cv/placement
                     emotion → style, per-word motion, boxes        safe zones, coherence
                                     │
                    ┌────────────────┴─────────────────┐
                    ▼                                  ▼
            render/motion (lines + timeline)      export/frames (manifests)
                    │
                    ▼
   gl/context + shaders  ──►  render/renderer  ──►  canvas
```

## Render pass order (per frame)

1. **Plate** — footage sampled through zoom/rotate/pan, graded (saturation, exposure, tone curve), defocused by
   circle of confusion, grain and vignette, chromatic aberration on near-subject regions.
2. **Glyph group A (behind)** — instanced MSDF quads for lines whose depth is below the split. The fragment stage
   evaluates the material, then applies per-pixel occlusion `step(depthSplit, subjectDepth) * matte`.
3. **Subject overlay** — the plate re-composited with `alpha = matte` so caption pixels behind the subject disappear.
4. **Glyph group B (in front)** — lines above the split, unoccluded.
5. **Special passes** — raymarched volumetric text for chrome/liquid styles, additive particle field for
   particle-assembly styles, both masked by their own SDF/discard logic.
6. **Bloom pyramid** — 6 levels: 13-tap downsample with soft-knee prefilter on level 0, then 9-tap tent upsample
   accumulated with additive blending and per-level weights.
7. **Anamorphic streaks** — thresholded bloom quarter-res, two horizontal blur passes with exponential falloff.
8. **Post** — subframe motion accumulation is already in the scene target; ACES tonemap, saturation, dispersion,
   halation, vignette, grain, output.

Subframes (`shutterAngle/360/fps` window, sampled N times) render the *whole* composite per subframe and blend with a
running average (`mix(accumulated, new, 1/(i+1))`), so fast glyph motion and camera whips integrate correctly.

## Deterministic timeline

`src/core/timeline.js` stores keyframes per `(target, property)` with an easing function reference. `sample(t)`:

* binary-searches the bracketing keyframes,
* evaluates the easing for the outgoing keyframe,
* writes the interpolated value into the target (numbers, numeric arrays, nested uniform paths),
* fires registered events when asked.

Because nothing accumulates, `sample(t)` is idempotent: sampling 0.4 after 0.9 gives exactly the same state as
sampling 0.4 first. That is the property the export path and the determinism check rely on.

Track identity is timeline-local (`localIds`), so two independently built timelines for the same script produce the
same digest — the digest is a property of the *content*, not of object identity.

## Motion compiler

`src/compose/plan.js` decides *what* moves and produces declarative recipes (`MOTION_LIBRARY`). `src/render/motion.js`
compiles them into timeline keyframes:

* `buildLines()` turns each caption block into layout lines of glyphs with atlas cells, word indices and material ids,
* `applyWordMotion()` keys the glyphs of one word (`sx, sy, dx, dy, rot, opacity`) with that word's stagger,
* `applyLineUniforms()` keys the line's material uniforms (`blur, goo, shatter, fold, particles, shards, dispersion`)
  from the block entry recipe,
* `applyExit()` keys the transition,
* `buildCaptionTimeline()` also keys the scene camera (zoom, focus, motion blur, bloom, dispersion, saturation).

Per-word motion is drawn from the emotion's pool with seeded rotation, and adjacent words never repeat a recipe.

## Extension points

| Want to change | Do this |
| --- | --- |
| Depth model | implement `analyze()` on a `DepthProvider` in `src/cv/depth.js`; the compositor consumes the same field |
| Segmentation | replace `PersonSegmenter` in `src/cv/segmenter.js`; anything returning a mask canvas works |
| Encoder | extend `encoderPlan()` in `src/export/frames.js`; WebCodecs → muxed MP4 is the deterministic-but-compressed path |
| New style | add to `STYLES` in `src/styles/index.js` with passes, material, motion, camera; add to `STYLE_ORDER` |
| New motion | add a recipe to `MOTION_LIBRARY` and reference it from an emotion pool in `EMOTION_MOTIONS` |
| New material | add to `MATERIALS` with a numeric id matching the `materialColor()` switch in `src/gl/shaders.js` |

## Verification strategy

* `tests/studio-smoke.test.js` — installs a DOM + WebGL2 shim (`tests/support/browser-shim.js`) and imports the real
  studio module, so boot, rebuild, render, subframe accumulation and the determinism check all execute headlessly.
* `tests/*.test.js` — 117 unit tests covering every algorithm that does not need a GPU: EDT against brute force,
  DTW monotonicity, YIN on synthetic tones, FFT round trips, optical flow on known translations, cloth strain
  bounds, soft-body area recovery, Voronoi area conservation, particle convergence, plan determinism, per-word
  motion variety, instance packing, frame manifests at 24–120 fps.
* `tools/check-shaders.js` — GLSL ES 3.00 version banner, brace balance, legacy token ban, uniform contract
  completeness in both directions (shader ↔ contract), renderer ↔ shader uniform audit, sampler binding audit.
* `tests/render.test.js` — asserts the vertex attribute layout in `VS_GLYPH` matches the buffers the renderer binds.
* `tools/check-imports.js` — parses every `import ... from './x'` in `src/` and `tools/`, resolves it, and fails when a named binding is not exported by the target module (the class of bug that no runtime test catches in a headless sandbox).
* `tests/dom.test.js` — every `$('id')` the studio uses must exist in `index.html`, and tab buttons must pair with their panels.
* Browser smoke path — `window.__forge` exposes the plan digest, scene digest and `verifyDeterminism()` for
  automated checks on a machine with a GPU.
