# hook-editor

Drop a raw talking-head video into a folder and get a finished edit back. There are two styles:

- **Hooks** (`input/`): short **founder-story style hook videos** in every social format at once
  (9:16, 4:5, 1:1, 16:9). Word-by-word captions with popping emphasis words, fast cuts with punch-ins, a
  cinematic grade, an animated "timeline" interstitial when a year is mentioned, whip transitions, ducked
  music and a branded end card.
- **Tutorials** (`input/tutorials/`): long product walkthroughs with a clean, calm edit. Subtitles at the
  bottom, unhurried cuts placed between sentences, silences, "um"s and **retakes** removed, no effects,
  plus YouTube chapters and an `.srt` subtitle file.

Everything runs locally and offline (after the first model download) inside one Docker image.

> **Status:** all phases (0–6) done, plus multi-format output, tutorial mode and retake removal.
> `make example` renders the synthetic test video into `output/founder_story/`. The next milestone is
> tuning on real footage.
> See [Roadmap](#roadmap).

## Quick start

```bash
make build                       # once: builds the Docker image (~7 min, ~5 GB)
cp ~/my_take.mp4 input/
make run FILE=input/my_take.mp4  # -> output/my_take/my_take_9x16.mp4, _4x5, _1x1, _16x9
```

Or leave `make watch` running and just drop files into `input/`.

**Long tutorials** go into `input/tutorials/` instead (or `make tutorial FILE=input/tutorials/x.mp4`).
They get the calm edit with subtitles, in `output/tutorials/<name>/` (see [Tutorials](#tutorials)).

Only requirement on the host: **Docker Desktop with at least 8 GB memory** (Settings → Resources).

## How it works

```
input/video ─► Python pipeline (pipeline/) ──► work/<job>/timeline.json ──► renderer ─────────► ffmpeg mix ──► output/
               probe · normalize · transcribe       the contract,              Remotion (hooks)   voice + ducked
               retakes · tighten · emphasis         validated on               or ffmpeg fast     music + sfx
               plan shots · grade · stills          both sides                 path (tutorials)
```

- **Python decides**, **the renderer draws**. Hooks are drawn by Remotion (React, frame by frame). Plain
  edits (tutorials) take a fast ffmpeg path that produces the same picture (see [Tutorials](#tutorials)). The only thing passed between them is `timeline.json`,
  defined by [`timeline.schema.json`](timeline.schema.json) and validated by both
  `pipeline/hook_editor/schema.py` and `render/src/timeline/validate.ts`.
- Every stage writes an artifact to `work/<job>/` and is **skipped if that artifact exists**. Edit an
  artifact by hand (e.g. fix a word in `transcript.json`) and re-run. `FORCE=stage` redoes one stage.
- Same input + same `seed` = same output.

## Commands

| Command | What it does |
|---|---|
| `make build` | Build the Docker image |
| `make run FILE=input/x.mp4` | Full edit. Options: `SEED=7`, `VARIANTS=3`, `FORCE=transcribe,plan_shots`. Files in `input/tutorials/` get the tutorial style |
| `make tutorial FILE=input/tutorials/x.mp4` | Full edit in the tutorial style (`config.tutorial.yaml`), from any folder |
| `make watch` | Drop-folder mode: `input/` → hooks, `input/tutorials/` → tutorials. Originals move to `done/` (or `failed/` + `.log`) inside that folder |
| `make review FILE=input/x.mp4` | Analyse only and print the transcript: low-confidence words, pops, and retakes that will be cut |
| `make render JOB=x` | Re-render a job after hand-editing `work/x/transcript.json`, `emphasis.json` or `retakes.json` |
| any of the above + `CONFIG=path.yaml` | Use another config file (or set `HOOK_EDITOR_CONFIG`) |
| `make studio` | Remotion Studio preview on http://localhost:3000 |
| `make fixture` | Generate the synthetic test video |
| `make example` | Render the synthetic test video end to end (`output/founder_story/`) |
| `make test` | All tests (Python + TypeScript) in the container |
| `make clean` | Empty `work/` and `output/` |

## Workflows

**Drop folder.** `make watch`, then copy hooks into `input/` and tutorials into `input/tutorials/`. Each file
is picked up once its size stops changing (half-copied files are left alone), edited, and moved to `done/`
inside its folder. If it fails, it goes to `failed/` next to a `.log` that says why. Files are done one at a
time, in the order they arrive. The config is re-read for every file.

**Check before rendering.**

```bash
make review FILE=input/take3.mp4     # transcribes and plans, prints the transcript:
                                      #   red = low confidence, yellow = will pop, struck out = retake (cut)
# fix words:     work/<job>/transcript.json  (change "word", or delete an entry)
# fix emphasis:  work/<job>/emphasis.json    (edit "units" by text, e.g. {"text": "grip"}; set "manual": true)
# fix retakes:   work/<job>/retakes.json     (delete an entry to keep that take; set "manual": true)
make render JOB=take3-1a2b3c4d       # job id printed by review
```

Everything downstream of an edited file is redone automatically. Every job is `work/<file name>-<content hash>`
(plus `-tutorial` for the tutorial style), so a new take with the same file name starts fresh.

**A/B hooks.** `make run FILE=input/x.mp4 VARIANTS=3` renders `output/x_v1/`, `x_v2/` and `x_v3/`, each with a
different pacing seed (cut points, jitter, transition spacing). `SEED=7` picks one seed.

**Hook check.** The QA report (`output/<name>/<name>_qa.json`, also printed) warns if the first word starts after
0.5 s, or if nothing pops in the first 3 s.

**Reframing.** When the footage is wider than the output (16:9 → 9:16), a face detector (OpenCV YuNet,
~230 KB, downloaded once) samples the footage 4× a second. Each shot is cropped around the speaker's face, and
the crop only moves between shots when the face really moved, so the framing stays locked off.
Turn it off with `reframe.face_aware: false` to get a plain centre crop.

## Tutorials

Long product walkthroughs use a second style, defined in `config.tutorial.yaml`. Any video in
`input/tutorials/` uses it automatically, via `make watch`, `make run` or `make tutorial`.

| | Hook (`config.yaml`) | Tutorial (`config.tutorial.yaml`) |
|---|---|---|
| Captions | one popping word at a time, emphasis glow | 1–2 line subtitles at the bottom (max 42 chars/line), dark box, split at sentences |
| Pace | a cut every ~0.8 s, beat-snapped | a new framing every ~8 s, **placed between sentences** |
| Jump cuts | silences and "um"s removed | same (only pauses > 0.7 s), each hidden by a subtle punch-in (1.0 ↔ 1.1) |
| Effects | whips, timeline card, Ken Burns, vignette, SFX | none: straight cuts, true-to-life colour |
| Music | ducked bed | off (set `audio.music: true` for a quiet bed) |
| Formats | all four | 16:9 (add others in `output.formats`) |
| Output | `output/<name>/` | `output/tutorials/<name>/` |

Every edit (hooks too) also writes **`<name>.srt`**. Upload it to YouTube or Facebook as closed captions:
it's searchable, and viewers can switch it off or translate it. The burned-in subtitles stay either way.

Product clips work in tutorials too: put them in `assets/broll/` with keywords in the filename
(`product_grip_closeup.mp4`). When the speaker says one, the clip plays for up to 6 s while the voice continues.

**Speed.** Tutorials don't use any of the hook effects, so they skip the browser renderer. ffmpeg crops,
cuts and burns in the subtitles directly (libass, same font, size and box), and only the end card goes
through Remotion. Measured on the M4 for a **5-minute tutorial, from scratch: 4.5 min** (transcribe 83 s,
normalize 54 s, grade 42 s, render 90 s). So a 20-minute tutorial takes about 18 min, and the watch folder
handles them one after another. The fast path is picked automatically whenever an edit has no whips, timeline
card, Ken Burns, vignette or word pops. `HOOK_EDITOR_RENDERER=remotion` forces the browser renderer.

### Chapters

Long tutorials get **YouTube chapters** automatically, built from how people naturally announce steps:
sentences that open with *first, next, step …, second, third, finally, lastly*. Filler starts like "okay so"
are skipped, and so are "now" and "then", which are everyday filler ("now this part is important").

```
output/tutorials/<name>/<name>_chapters.txt        paste into the YouTube description:
    0:00 Intro
    0:14 Turn the sock inside out
    0:33 Slide your foot into the toe section
    0:50 Step 2 is all about the heel
    1:03 Fold the cuff over twice
```

The same chapters are embedded in the MP4, so players that support chapters (QuickTime, VLC, many editors)
show them too. Rules:
- the first chapter is "Intro" at 0:00;
- chapters are at least 12 s apart (YouTube's minimum is 10);
- none in the last 15 s;
- each title is the start of that step's sentence (up to 7 words, never ending on "the / of / to").

If fewer than three steps are found, nothing is written: a wrong chapter list is worse than none. **Tip for
filming:** say the step out loud ("Step three: …", "Next, …") and you get chapters for free. Titles can be
edited in the `.txt` before pasting. On by default for tutorials (`chapters: true` in `config.tutorial.yaml`).

### Retakes

When the speaker fluffs a line and says it again, only the **last take** is kept. There's no need to stop
the camera, just restart the sentence:

```
"So first you turn the...  So first you turn the sock inside out."            -> "So first you turn the sock inside out."
"Press the heel to your foot. Sorry, let me redo that. Press the heel firmly
 against your foot."                                                         -> "Press the heel firmly against your foot."
```

A line counts as a retake when one of the next few phrases (within 20 s) **starts the same way, covers at
least 80% of its words, and then says more**, or repeats it exactly. Anything in between that is only
"um", "sorry", "let me redo that" and the like goes too.

To avoid cutting real content, it stays cautious:
- Parallel sentences are kept: "You pull the top up. You pull the tab back." Same with a swapped word:
  "Press the red button now. Press the blue button now."
- If real content sits between two similar lines, neither is cut.
- Punctuation isn't trusted (Whisper sometimes leaves it out), so the decision rests on the words alone.

A missed retake just stays in the video, while a wrong cut would lose information, so when in doubt it keeps
the take. **Always run `make review` on a long tutorial first.** Cut retakes show struck through, with the
take that was kept next to each one. To keep one, delete its entry from `work/<job>/retakes.json`. To cut a
stretch it missed, add `{"start": 61.2, "end": 64.0}` (seconds in the original video). Then set
`"manual": true` and `make render JOB=<job>`. Each finished edit also lists the retakes it cut in the printed
report and in `<name>_qa.json`.

Retake removal is on for tutorials (`pacing.remove_retakes: true` in `config.tutorial.yaml`) and off for
hooks, where repeating a line is often on purpose. Turn it on in `config.yaml` if you film hooks in one long
take.

**Tip:** put product and feature names in `vocabulary` so the subtitles spell them right.

## Every social format from one video

Each video gets one edit (same cuts, captions, sound and timing) rendered in every ratio listed in
`output.formats`:

| File | Size | Post it to |
|---|---|---|
| `<name>_9x16.mp4` | 1080×1920 | TikTok, Instagram Reels & Stories, YouTube Shorts, Facebook Reels, vertical ads |
| `<name>_4x5.mp4` | 1080×1350 | Instagram & Facebook feed posts and feed ads |
| `<name>_1x1.mp4` | 1080×1080 | square posts, carousels, LinkedIn / X, square ads |
| `<name>_16x9.mp4` | 1920×1080 | YouTube, Facebook / LinkedIn landscape, website, in-stream ads |

All of them land in `output/<name>/` with a contact sheet each and one `<name>_qa.json`. Each ratio is
cropped around the speaker's face (see Reframing). Captions, the timeline card and the end card scale to the
frame's short side, and the timeline collage has its own layout for landscape. Analysis and the audio mix run
once. Only the picture is rendered again for each ratio, so every extra format costs one render (about +40 s
per 25 s of video). Don't need one? Remove it from `output.formats`.

**Footage tip:** to get all four from one take, shoot **16:9 (landscape) or 4K** and keep the speaker roughly
centred, with headroom. Landscape footage keeps the 16:9 version uncropped and crops cleanly to vertical. Phone
footage shot vertically works too, but its 16:9 version is a tight horizontal band from the middle of the frame.

## Folder conventions

```
input/            hook videos (drop folder)
input/tutorials/  long tutorials (drop folder, tutorial style)
output/           hooks: output/<name>/   tutorials: output/tutorials/<name>/
assets/broll/     optional extra clips - the FILENAME is the keywords
assets/music/     optional licensed music track (first file is used)
assets/sfx/       optional whoosh.wav, tick.wav
assets/brand/     logo.png (transparent), Inter-Medium.ttf, Inter-Bold.ttf
assets/luts/      film.cube (creative LUT) and optionally your camera's log->Rec.709 LUT
config.yaml           every hook style setting
config.tutorial.yaml  the tutorial style (same keys, complete on its own)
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

All settings live in [`config.yaml`](config.yaml) (hooks) and [`config.tutorial.yaml`](config.tutorial.yaml)
(tutorials), with comments. Both files use the same keys. The important ones (default = hook / tutorial):

| Setting | Default | Meaning |
|---|---|---|
| `mode` | `hook` / `tutorial` | Tutorial jobs are kept apart (`-tutorial` job id, `output/tutorials/`) and skip the hook check |
| `seed` | 42 | Drives all random choices |
| `output.formats` | all four / `16:9` | Which ratios to render: `9:16`, `4:5`, `1:1`, `16:9` (see "Every social format") |
| `output.max_duration_s` | 75 / 3600 | Warn (never cut) when the edit is longer |
| `input.input_lut` | `null` | Camera log→Rec.709 LUT, for log footage (see below) |
| `input.proxy_max_side` | 3840 / 2560 | Resolution cap of the working copy. Lower = faster; vertical crops from 16:9 need 3840 |
| `captions.style` | `words` / `subtitles` | Popping single words, or 1–2 line subtitles |
| `captions.max_chars`, `max_lines` | 42, 2 | Subtitle line length and lines per cue |
| `captions.background` | false / true | Dark box behind subtitles |
| `captions.size_px`, `position_y` | 64, 0.5 / 46, 0.92 | Text size; vertical position (for subtitles: the bottom edge) |
| `transcription.model` | `small` | Whisper model size; `medium` is more accurate but slower |
| `emphasis_words` | `[]` | Words that always pop |
| `vocabulary` | `[]` | Brand names / spellings the transcriber should get right |
| `pacing.target_shot_s` | 0.8 | Average shot length |
| `pacing.punch_in_levels` | `[1.0, 1.15, 1.08, 1.22]` | Zoom levels cycled across consecutive cuts |
| `pacing.silence_max_gap` | 0.35 / 0.7 | Pauses longer than this are cut out |
| `pacing.remove_fillers` | true | Cut "um", "uh", ... |
| `pacing.remove_retakes` | false / true | Keep only the last take of a restarted line (see Retakes) |
| `pacing.prefer_sentence_cuts` | false / true | Place cuts between sentences when one is in range |
| `pacing.transition_every` | 6 / 0 | Whip roughly every N cuts; 0 = straight cuts only |
| `reframe.face_aware` | true | 16:9 → 9:16: crop around the speaker's face (YuNet detector) instead of the centre |
| `grade.*` | | LUT, saturation, contrast, warmth, vignette |
| `chapters` | false / true | YouTube chapters (`<name>_chapters.txt` + inside the MP4) from step words |
| `timeline_card` | true / false | The animated year counter when a year is mentioned |
| `timeline_triggers` | `[]` | Phrases (besides years) that trigger the timeline interstitial |
| `end_card.*` | | Brand colour, logo, tagline, duration |
| `audio.music` | true / false | Music bed from `assets/music/` |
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

Tutorial subtitles are drawn by `Subtitle.tsx`. The fast ffmpeg path
([`stages/fast_render.py`](pipeline/hook_editor/stages/fast_render.py)) draws the same thing with libass: the
crop maths mirrors `crop.ts`, and the font, size, box and position match. It uses Remotion only for the end card.

Captions are drawn straight from the pipeline's per-word timings. `@remotion/captions`'
`createTikTokStyleCaptions` would only regroup words we already have one at a time, so it isn't used.

## Performance

CPU-only. Measured on an Apple M4 (Docker Desktop, 10 cores, 8 GB) for a **60 s clip, from scratch**:

| Stage | Time |
|---|---|
| analysis (normalize, transcribe + align, beats, scenes, plan) | ~45 s |
| grade (one pass over the footage + used b-roll) | ~60 s |
| Remotion render, per format (1080×1920) | ~2.5 min |
| mix + mux | ~6 s |
| **total, one format** | **~4.5 min** |
| **total, all four formats** | **~11 min** (measured on the 26 s test video: 52 + 39 + 35 + 50 s of rendering) |

Tutorials (16:9, fast ffmpeg render), **5-minute video from scratch: ~4.5 min**: normalize 54 s, transcribe 83 s,
grade 42 s, render 90 s, mix 6 s. That's roughly real time, so a 20-minute tutorial takes ~18 min.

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
| A sentence I wanted was cut as a "retake" | `make review` shows it struck through. Delete its entry in `work/<job>/retakes.json`, set `"manual": true`, `make render JOB=<job>` |
| A fluffed line is still in the tutorial | It didn't look enough like the retry (e.g. a different opening). Add `{"start": .., "end": ..}` (seconds) to `retakes.json`, set `"manual": true` and re-render |
| No `_chapters.txt` for a tutorial | Fewer than 3 steps were announced with a step word ("First", "Next", "Step two", "Finally"). Write the chapters by hand, or say the steps out loud next time |
| Subtitles misspell a product name | Add it to `vocabulary` in `config.tutorial.yaml`, then `FORCE=transcribe` |
| Speaker cut off at the side of the frame | Check `work/<job>/reframe.json`: an empty `track` means no face was found (side profile, very small face). Reframing then falls back to centre |

## Roadmap

- [x] **Phase 0:** scaffold, Docker, schema, tests
- [x] **Phase 1:** synthetic test fixture (TTS founder story + b-roll)
- [x] **Phase 2:** analysis: transcribe, tighten, emphasis, shot planning
- [x] **Phase 3:** Remotion renderer components
- [x] **Phase 4:** end to end: grade, render, audio mix, QA contact sheet
- [x] **Phase 5:** drop-folder watcher, review / re-render flow
- [x] **Phase 6:** face-aware reframe, beat snapping, hook check, `--variants`
- [x] Every social format from one edit (9:16, 4:5, 1:1, 16:9)
- [x] Tutorial mode: subtitles + `.srt`, calm sentence-aligned cuts, fast ffmpeg render
- [x] Retake removal (last take wins), checkable in `make review`
- [ ] Tune on real footage (caption size, pacing, log LUT for the friend's camera)
- [x] YouTube chapters for tutorials (from spoken step words), embedded in the MP4 too
- [ ] Idea: vertical highlight clips cut from a tutorial
