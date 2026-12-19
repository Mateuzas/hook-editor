# hook-editor

Drop one raw talking-head video into `input/`, get a finished **founder-story style hook video** in `output/`:
word-by-word captions with popping emphasis words, fast cuts with punch-ins, a cinematic grade, an animated
"timeline" interstitial when a year is mentioned, whip transitions, ducked music and a branded end card.

Everything runs locally and offline (after the first model download) inside one Docker image.

> **Status:** all phases (0–6) done. `make example` renders the synthetic test video into
> `output/founder_story_edited.mp4`. The next milestone is tuning on real footage. The pipeline commands exist but the editing stages are not built yet.
> See [Roadmap](#roadmap).

## Quick start

```bash
make build                       # once: builds the Docker image (~7 min, ~5 GB)
cp ~/my_take.mp4 input/
make run FILE=input/my_take.mp4  # -> output/my_take_edited.mp4
```

Or leave `make watch` running and just drop files into `input/`.

Only requirement on the host: **Docker Desktop with at least 8 GB memory** (Settings → Resources).

## How it works

```
input/video ─► Python pipeline (pipeline/) ──► work/<job>/timeline.json ──► Remotion (render/) ──► ffmpeg mix ──► output/
               probe · normalize · transcribe       the contract,              pure renderer:          voice + ducked
               tighten · emphasis · plan shots      validated on               no decisions            music + sfx
               grade · stills                       both sides
```

- **Python decides**, **Remotion draws**. The only thing passed between them is `timeline.json`,
  defined by [`timeline.schema.json`](timeline.schema.json) and validated by both
  `pipeline/hook_editor/schema.py` and `render/src/timeline/validate.ts`.
- Every stage writes an artifact to `work/<job>/` and is **skipped if that artifact exists**. Edit an
  artifact by hand (e.g. fix a word in `transcript.json`) and re-run. `FORCE=stage` redoes one stage.
- Same input + same `seed` = same output.

## Commands

| Command | What it does |
|---|---|
| `make build` | Build the Docker image |
| `make run FILE=input/x.mp4` | Full edit. Options: `SEED=7`, `FORCE=transcribe,plan_shots` |
| `make watch` | Drop-folder mode: processes new files in `input/`, moves originals to `input/done/` (or `input/failed/` + `.log`) |
| `make review FILE=input/x.mp4` | Transcribe only and print the transcript with low-confidence words highlighted |
| `make render JOB=x` | Re-render a job after hand-editing `work/x/transcript.json` / `emphasis.json` |
| any of the above + `CONFIG=path.yaml` | Use another config file (or set `HOOK_EDITOR_CONFIG`) |
| `make studio` | Remotion Studio preview on http://localhost:3000 |
| `make fixture` | Generate the synthetic test video |
| `make example` | Render the synthetic test video end to end (`output/founder_story_edited.mp4`) |
| `make test` | All tests (Python + TypeScript) in the container |
| `make clean` | Empty `work/` and `output/` |

## Workflows

**Drop folder.** `make watch`, then copy videos into `input/`. Each file is picked up once its size stops
changing (half-copied files are left alone), edited, and moved to `input/done/`. If it fails, it goes to
`input/failed/` next to a `.log` that says why. `config.yaml` is re-read for every file.

**Check before rendering.**

```bash
make review FILE=input/take3.mp4     # transcribes and plans, prints the transcript:
                                      #   red = low confidence, yellow = will pop
# fix words:     work/<job>/transcript.json  (change "word", or delete an entry)
# fix emphasis:  work/<job>/emphasis.json    (edit "units" by text, e.g. {"text": "grip"}; set "manual": true)
make render JOB=take3-1a2b3c4d       # job id printed by review
```

Everything downstream of an edited file is redone automatically. Every job is `work/<file name>-<content hash>`,
so a new take with the same file name starts fresh.

**A/B hooks.** `make run FILE=input/x.mp4 VARIANTS=3` renders `x_v1/_v2/_v3_edited.mp4`, each with a
different pacing seed (cut points, jitter, transition spacing). `SEED=7` picks one seed.

**Hook check.** The QA report (`output/<name>_qa.json`, also printed) warns if the first word starts after
0.5 s, or if nothing pops in the first 3 s.

**Reframing.** When the footage is wider than the output (16:9 → 9:16), a face detector (OpenCV YuNet,
~230 KB, downloaded once) samples the footage 4× a second. Each shot is cropped around the speaker's face, and
the crop only moves between shots when the face really moved, so the framing stays locked off.
Turn it off with `reframe.face_aware: false` to get a plain centre crop.

## Folder conventions

```
input/            your raw video(s)
assets/broll/     optional extra clips - the FILENAME is the keywords
assets/music/     optional licensed music track (first file is used)
assets/sfx/       optional whoosh.wav, tick.wav
assets/brand/     logo.png (transparent), Inter-Medium.ttf, Inter-Bold.ttf
assets/luts/      film.cube (creative LUT) and optionally your camera's log->Rec.709 LUT
config.yaml       every style setting
```

**B-roll filenames are keywords.** Words are split on `_`, `-` and spaces. When the speaker says one of them,
the editor may cut to that clip (muted; the voice keeps going):

```
product-closeup_socks_grip.mp4   -> "product", "closeup", "socks", "grip"   (product clips may hold up to 2 s)
office_team_desk.mp4             -> "office", "team", "desk"
san-francisco_street.mp4         -> "san", "francisco", "street"
```

Tip: 5–10 short b-roll clips make a big difference. One talking-head take on its own gets repetitive fast.

## Config reference

All settings live in [`config.yaml`](config.yaml) with comments. The important ones:

| Setting | Default | Meaning |
|---|---|---|
| `seed` | 42 | Drives all random choices |
| `output.aspect` | `9:16` | `9:16` (1080×1920) or `16:9` (1920×1080) |
| `input.input_lut` | `null` | Camera log→Rec.709 LUT, for log footage (see below) |
| `transcription.model` | `small` | Whisper model size; `medium` is more accurate but slower |
| `emphasis_words` | `[]` | Words that always pop |
| `vocabulary` | `[]` | Brand names / spellings the transcriber should get right |
| `pacing.target_shot_s` | 0.8 | Average shot length |
| `pacing.punch_in_levels` | `[1.0, 1.15, 1.08, 1.22]` | Zoom levels cycled across consecutive cuts |
| `pacing.silence_max_gap` | 0.35 | Pauses longer than this are cut out |
| `reframe.face_aware` | true | 16:9 → 9:16: crop around the speaker's face (YuNet detector) instead of the centre |
| `grade.*` | | LUT, saturation, contrast, warmth, vignette |
| `timeline_triggers` | `[]` | Phrases (besides years) that trigger the timeline interstitial |
| `end_card.*` | | Brand colour, logo, tagline, duration |
| `audio.*` | | Music level, ducking depth, SFX on/off, loudness target |

Invalid settings fail with a message naming the exact key, e.g. `pacing.punch_in_levels: every level must be between 1.0 and 2.0`.

## Footage notes (log / 10-bit / HDR)

- **Log footage** (S-Log3, C-Log, V-Log, N-Log…) looks flat and grey until converted. Download your camera
  maker's official log→Rec.709 `.cube`, put it in `assets/luts/` and set `input.input_lut`. It is applied
  before the creative grade.
- **HDR** (HLG / PQ, e.g. iPhone HDR) is detected automatically and tone-mapped to SDR.
- **10-bit SDR** footage is simply converted to 8-bit for the edit; no settings needed.

## Audio

Voice on top. Music at `audio.music_db`, dipping by `audio.duck_db` wherever the transcript says someone
is speaking (with short ramps), so you get exactly the configured levels with no compressor pumping.
Whoosh on whips, ticks on the year counter. The mix gets one static gain to `audio.target_lufs` (−14 LUFS,
TikTok/Reels level) plus a −1.5 dB peak limiter. ffmpeg's `loudnorm` is not used on the final mix because it
silently switches to dynamic compression and flattens the ducking.

## Swapping the look

- **LUT:** replace `assets/luts/film.cube` (ships as a neutral identity LUT, so no colour change) with any
  33³ or 17³ `.cube`, or point `grade.lut` at another file.
- **Fonts:** drop `.ttf`/`.otf` files into `assets/brand/` and set `captions.font` / `captions.emphasis_font`.
  Inter ships under the SIL Open Font License (`assets/brand/Inter-OFL-LICENSE.txt`).
- **Logo:** replace `assets/brand/logo.png` (transparent PNG, roughly square). Set `end_card.background` to the brand colour.

## Renderer (Remotion)

`render/src/` has one component per file: `Shot` (punch-in + Ken Burns), `WordCaption`, `WhipTransition`
(`@remotion/motion-blur` + directional blur), `TimelineInterstitial`, `EndCard`, `Vignette`, all laid out by `Main`
from `timeline.json`. `make studio` opens Remotion Studio with a preview of each component, using the
hand-written `render/fixtures/timeline.sample.json` and fixture media. `make render-sample` renders that sample.

Captions are drawn straight from the pipeline's per-word timings. `@remotion/captions`'
`createTikTokStyleCaptions` would only regroup words we already have one at a time, so it isn't used.

## Performance

CPU-only. Measured on an Apple M4 (Docker Desktop, 10 cores, 8 GB) for a **60 s clip, from scratch**:

| Stage | Time |
|---|---|
| analysis (normalize, transcribe + align, beats, scenes, plan) | ~45 s |
| grade (one pass over the footage + used b-roll) | ~60 s |
| Remotion render (1080×1920) | ~2.5 min |
| mix + mux | ~6 s |
| **total** | **~4.5 min** |

The first run ever also downloads ~0.8 GB of models (Whisper `small` + the wav2vec2 aligner) into the
`models` Docker volume. Re-runs reuse every cached stage. Re-rendering after a transcript edit takes ~3 min.

## Licensing

- **Remotion** is free for individuals and companies of **up to 3 people**. Larger companies need a
  [Remotion company licence](https://www.remotion.dev/license).
- You must own or have licensed **all footage, music and SFX** you feed in. The tool never downloads media.
- Inter font: SIL Open Font License 1.1.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Render crashes / "Target closed" | Give Docker Desktop more memory (8 GB+) |
| Colours look flat and grey | Footage is log. Set `input.input_lut` (see Footage notes) |
| Brand name transcribed wrong | Add it to `vocabulary` in `config.yaml`, then `FORCE=transcribe` |
| A word is wrong in the captions | Edit `work/<job>/transcript.json`, then `make render JOB=<job>` |
| `config.yaml has invalid settings` | The message names the key; fix that line |
| File landed in `input/failed/` | Read the `.log` next to it; the first line says what to fix |
| Speaker cut off at the side of the frame | Check `work/<job>/reframe.json`: an empty `track` means no face was found (side profile, very small face). Reframing then falls back to centre |

## Roadmap

- [x] **Phase 0:** scaffold, Docker, schema, tests
- [x] **Phase 1:** synthetic test fixture (TTS founder story + b-roll)
- [x] **Phase 2:** analysis: transcribe, tighten, emphasis, shot planning
- [x] **Phase 3:** Remotion renderer components
- [x] **Phase 4:** end to end: grade, render, audio mix, QA contact sheet
- [x] **Phase 5:** drop-folder watcher, review / re-render flow
- [x] **Phase 6:** face-aware reframe, beat snapping, hook check, `--variants`
