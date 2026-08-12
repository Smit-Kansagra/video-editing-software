# Personal AI Video Editor

A local-first, native Python desktop application built on **PySide6 (Qt6)** and
**FFmpeg**. You paste a timestamped, plain-text editing plan (in Hinglish/English,
as written by an AI or editor), and the app turns that text into structured edit
operations, builds an FFmpeg filter graph, and renders the **full source video**
with the requested effects applied **in place** — untouched parts carry through
unchanged.

Rendering and asset processing run on your machine; the application never uploads
media itself. The optional Shorts AI workflow asks you to upload the source to
ChatGPT manually in your browser for a one-time analysis.

---

## What it actually does

The workflow is a single loop: **import → parse → review → implement → download**.

1. **Import a video** — via File → Import Video or drag-and-drop. A background
   worker runs `ffprobe` to read duration, resolution, FPS, codec and file size.
2. **Paste an editing plan** — a plain-text list of timestamp blocks, each naming
   a time range, a visual instruction, and an audio instruction (see format below).
3. **Parse Edit Plan** — the text is turned into an ordered set of **edit cards**,
   each validated and color-coded **Valid / Warning / Invalid**.
4. **Review & adjust** — enable/disable cards, duplicate, delete, filter them, and
   scrub the interactive timeline. Ranges are draggable with frame snapping.
5. **Implement All Edits** — builds the FFmpeg `-filter_complex` graph and renders
   in the background with visible progress, stage labels and cancel.
6. **Download / Save** — the edited video loads into the player automatically when
   the render finishes; Download copies it anywhere, or Save Project writes the
   `.json` project.

### Render model — full video, edits in place

The renderer does **not** produce a short montage of clips. It lays out an ordered
timeline covering the **entire source**:

- Every **annotated range** becomes an edited segment (zoom, slow-motion, vignette,
  color grade, speed ramp…) inserted at its original position.
- Every **gap between edits** is passed through untouched.
- The **tail** after the last edit runs to the end of the source.

So a 60-second video with two 4-second edits comes out as ~60 seconds with the
two spots changed — the rest of the footage is preserved. All concat inputs are
normalized to one resolution/SAR so FFmpeg's `concat` always matches.

---

## Editing-plan format

Plans are whitespace-separated **blocks**. Each block is:

```
<TIMESTAMP> or <RANGE>
<visual instruction>
<audio instruction>
```

Because each block is parsed on its own, the format is forgiving. Supported inputs:

- **Timestamps** — `MM:SS.mmm`, `MM:SS`, `HH:MM:SS.mmm`, or bare seconds (`42`).
- **Ranges** — accept `–`, `—`, `-`, or `to` (longest separator matched first),
  e.g. `04:14.554–04:26.967`.
- **Single timestamp only** — the +2.0s end is **inferred** and the card is
  flagged **Warning** ("Verify end point").
- **Speed multipliers** — `0.85x`, `1.20x`; also `speed up`.
- **Hold** — `final frame ko 0.35 sec hold karo`.
- **Duration preservation** — `duration preserve karo` keeps a speed-changed
  segment occupying its original screen time so nothing shifts on the timeline.
- The **`par`** token splits the scene label from the effect list
  (`Snake reveal par snap zoom` → label "Snake reveal", effect "snap zoom").

### Example

```
00:14.554–26.967
Snake confrontation par 0.85x slow-motion, slight shake; duration preserve karo
Fast heartbeat + tension riser; lunge par impact hit

05:59.359–06:03.663
Feeding shot par subtle punch-in
Light crunch + scratching SFX
```

### Status badges

Every parsed card carries a status:

| Status | Color | Meaning |
|--------|-------|---------|
| Valid | 🟢 | Full start–end range and parseable instructions. |
| Warning | 🟡 | Only a start time was given, so the end was inferred (+2s). Renders, but verify the endpoint. |
| Invalid | 🔴 | A required timestamp is missing or malformed. |

The filter bar (All / Visual / Audio / **Warning** / **Invalid** / **Disabled**)
filters cards by state.

---

## Effects

Effects are defined declaratively in a **registry**; each emits a fragment of FFmpeg
filter code. They are recognized in instructions by keyword matching.

### Visual effects

| Effect | Instruction keywords |
|--------|----------------------|
| Slow Motion | `slow-motion`, `slow motion`, `slowmo` |
| Speed Ramp / Speed Up | `speed ramp`, `speed up`, `N.Nx` |
| Snap Zoom | `snap zoom` |
| Punch-In | `punch-in`, `punch in` |
| Push-In | `push-in`, `push in` |
| Tracking Zoom | `tracking zoom` |
| Gentle Zoom | `gentle zoom` |
| Cinematic Zoom | `cinematic zoom` |
| Vignette | `vignette` |
| Camera Shake | `shake`, `slight shake` |
| Warm Color Grade | `warm` color grade, `warmer grade`, `color grade` |
| Reflection Enhancement | `reflection` |
| Hold Frame | a `N sec hold` |

### Audio effects

Recognized by keywords such as `suspense drone`, `heartbeat`, `tension riser`,
`impact hit`, `scratching`/`digging`, `crunch`, `camera-click`, `pop`, `water`,
`splashes`, `footsteps`, `whoosh`, `wind`, `music rise`, `rumble`, `chime`.

All audio effects are **overlays** sourced from files mapped in the **SFX
Library** dialog; the base track can also get an identity/ducking filter. Built-in
graphical audio overlays (sine tones etc.) are not bundled.

---

## Timeline

A custom `QPainter` widget:

- Color-coded range bars — blue = v, violet = audio, green = mixed, red = overlap.
- A **playhead** synced to the media player (click the bar to seek).
- **Draggable** range boundaries with **frame snapping** (~30 fps / 33ms).
- **Zoom** via mouse wheel (0.5×–20×).

---

## Export & rendering

- **Export settings** — resolution (Source / 1080p / 720p), CRF, audio bitrate,
  and optional hardware acceleration (`libx264` vs `h264_nvenc`).
- **Renderer** — builds the `-filter_complex` graph, runs real subprocess FFmpeg
  (never `shell=True`), streams color progress from `out_time_ms`, and supports
  terminate→kill cancellation.
- **Preview** — cached per-segment renders for quick-cut review.
- **Proxy fallback** — if the player can't open the codec, a playable H.264 proxy
  is generated automatically.

---

## Requirements

- **Python 3.11+**
- **PySide6**
- **FFmpeg** + **ffprobe** — required for metadata probing and rendering.

Install the package (installs Python deps from `pyproject.toml`):

```bash
pip install -e .
```

Install FFmpeg on Windows:

```bash
winget install FFmpeg
```

The app detects FFmpeg on launch and shows clear guidance if it's missing — it
won't crash without it.

---

## Shorts Studio

`SHORTS STUDIO` is a separate workspace inside the main Cutline window. It does
not replace the normal editor. Select a source, choose Fit/Fill and a trim,
optionally add captions, original voiceover, stickers, a green-screen CTA,
timed SFX, and music, then use **SMART SHORTS EDIT** to create deterministic,
editable effect events. **EXPORT SHORT** renders an H.264/AAC 9:16 MP4 on a
background thread.

**AI AUTO EDIT** opens the **One-Paste Automated Edit** dialog. Use **COPY
FULL-VIDEO ANALYSIS PROMPT**, upload the complete raw video to ChatGPT on the web,
and paste the single JSON director plan it returns. **BUILD TIMELINE** applies it
for review; **BUILD & EXPORT** applies it and immediately opens the normal export
flow. The plan can create real keep/remove jump cuts, generated captions, timed
effects and SFX, stickers, green-screen clips, and full-frame B-roll.

HyperFrames is built into a second tab in the same **AI AUTO EDIT** dialog. Create
or select a composition there, run Doctor/Lint/Inspect/Preview, and render it as
either full-frame B-roll or an overlay. The rendered file is immediately added to
the AI plan's allow-listed assets. Render HyperFrames graphics before copying the
full-video analysis prompt so ChatGPT receives their asset IDs and can place them
on the automated timeline.

The local importer is strict: it rejects malformed JSON, overlapping or invalid
cut ranges, events placed inside removed footage, unknown fields, and asset IDs
that do not resolve to files already allow-listed on this computer. Web analysis
cannot set copyright, originality, commercial-rights, watermark, or final-review
confirmations. No API key, model setting, server URL, automatic frame upload, or
in-app AI connection is used.

The Shorts timeline uses the edited output duration and shows separate lanes for
the source video, visual effects, stickers, green-screen overlays, B-roll, and
SFX. Drag an item to move it or drag a timed item's white edge to resize it.
Overlapping items are stacked so they remain visible; zoom and horizontal
scrolling support longer videos. Preview seeking maps edited time back to the
correct retained source section.

SFX files are mapped through **SFX LIBRARY** and persisted in
`~/.personal_video_editor/sfx_mappings.json`. The Shorts Asset Manager copies
reusable CTA, sticker, B-roll, SFX, music, font, and overlay assets into
`~/.personal_video_editor/shorts_assets/` without deleting the original file.
SRT and ASS captions can be imported directly; `faster-whisper` is detected as
an optional local transcription capability and is not required by the app.

The Monetization Readiness checklist is guidance only. Passing it does not
guarantee YouTube Partner Program approval; YouTube makes the final decision.

## HyperFrames inside AI Auto Edit

Open **SHORTS STUDIO â†’ AI AUTO EDIT â†’ HYPERFRAMES MOTION GRAPHICS**. Create or
select a HyperFrames composition, run **LINT** and **INSPECT LAYOUT**, preview it
in the HyperFrames browser, then render it. Choose **AI plan full-frame B-roll**
for title cards/explainers or **AI plan overlay / transparent WebM** for overlays.
Return to the Automation Plan tab and copy the analysis prompt. There is no
separate HyperFrames workspace in the main navigation.

## Run

```bash
python -m personal_video_editor
```

or

```bash
personal-video-editor
```

---

## Tests

```bash
pytest tests/ -v
```

Unit tests cover timestamp parsing, instruction parsing, edit-plan parsing (demo
fixture → exactly 10 operations), validation, and filter-graph building. Integration
tests render real clips with FFmpeg and are skipped automatically if FFmpeg isn't
present.

---

## Project layout

```
.
├── pyproject.toml                    # package + dependency metadata
├── README.md
├── demo/
│   └── sample_edit_plan.txt          # 10-block Hinglish/English sample plan
│
├── src/personal_video_editor/
│   ├── __main__.py                   # `python -m personal_video_editor` entry
│   ├── app.py                        # QApplication bootstrap + window launch
│   │
│   ├── models/                       # Pydantic data models
│   │   ├── edit_operation.py         # EditOperation, VisualEffect, AudioEffect
│   │   ├── effects.py                # EffectDefinition (registry entries)
│   │   └── project.py                # Project, VideoMetadata, Export/ProjectSettings
│   │
│   ├── parser/                       # plain-text → structured operations
│   │   ├── timestamp_parser.py       # MM:SS.mmm / ranges / inferred end
│   │   ├── instruction_parser.py     # Hinglish keywords → effect names + speed/hold
│   │   └── edit_plan_parser.py       # block splitting → validated EditOperations
│   │
│   ├── effects/                      # declarative effect registry
│   │   ├── registry.py               # registers all effects, wires builders
│   │   ├── visual_effects.py         # zoom/shake/grade/…) → FFmpeg fragments
│   │   └── audio_effects.py          # SFX overlays (identity-pass builders)
│   │
│   ├── ffmpeg/                       # FFmpeg integration (no GUI deps)
│   │   ├── discovery.py              # locate ffmpeg/ffprobe binaries
│   │   ├── probe.py                  # ffprobe → VideoMetadata
│   │   ├── graph_builder.py          # full-timeline -filter_complex builder
│   │   ├── command_builder.py        # render / proxy / remux argument lists
│   │   └── runner.py                 # subprocess FFmpeg + progress/cancel
│   │
│   ├── services/
│   │   ├── project_manager.py        # JSON save/load + autosave
│   │   ├── asset_library.py          # SFX category → file mappings
│   │   ├── preview_manager.py        # cached per-segment previews
│   │   └── export_manager.py         # presets, output paths, validation
│   │
│   ├── workers/                      # QThread wrappers (keep UI responsive)
│   │   ├── probe_worker.py           # metadata probe
│   │   ├── render_worker.py          # full render pipeline
│   │   ├── preview_worker.py         # single-segment preview
│   │   └── proxy_worker.py           # playable proxy generation
│   │
│   ├── ui/                           # Qt widgets & panels
│   │   ├── main_window.py            # window, menu bar, signal wiring
│   │   ├── video_panel.py            # player, controls, timeline, progress/export
│   │   ├── edit_plan_panel.py        # plan text, edit cards, filters, actions
│   │   ├── timeline_widget.py        # QPainter timeline (playhead, drag, zoom)
│   │   ├── export_dialog.py          # export settings dialog
│   │   ├── settings_dialog.py        # proxy/theme settings
│   │   ├── sfx_library_dialog.py     # SFX mapping dialog
│   │   └── styles.py                 # shared QSS styling
│   │
│   └── utils/
│       ├── time_utils.py             # ms ↔ MM:SS.mmm formatting/parsing
│       └── validation.py             # timestamp/range/overlap checks
│
└── tests/
    ├── unit/                         # pure-function tests (no Qt/FFmpeg needed)
    │   ├── test_timestamp_parser.py
    │   ├── test_instruction_parser.py
    │   ├── test_edit_plan_parser.py
    │   ├── test_graph_builder.py
    │   └── test_validation.py
    └── integration/                 # real FFmpeg renders (skipped if absent)
        ├── test_effect_ranges.py     # edits stay in-place across the full clip
        └── test_render_duration.py   # duration-preservation keeps timestamps
```

Dependency-free of the GUI in the internals: parsers, validation, and graph
builders are pure functions so they can be unit-tested without Qt or FFmpeg.
