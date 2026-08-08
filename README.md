# Personal AI Video Editor

A local-first, native Python desktop application powered by **PySide6 (Qt6)** and
**FFmpeg**. It parses timestamped plain-text instructions (Hinglish/English
mixed), turns them into structured edit operations, builds FFmpeg filter graphs,
and renders edited video + audio locally.

## Features

- **Video import & playback** — file picker or drag-and-drop, `QMediaPlayer` + `QVideoWidget` controls (play/pause/stop, seek, volume, speed, fullscreen).
- **Edit-plan parser** — deterministic rule-based parser for `MM:SS.mmm`, `MM:SS`,
  `HH:MM:SS.mmm`, ranges (`–`, `-`, `—`, `to`), speed multipliers (`0.85x`), holds,
  and "duration preserve karo".
- **Edit cards** — scrollable, filterable, enable/disable, duplicate, delete, preview.
- **Interactive timeline** — `QPainter`-drawn ranges, synced playhead, draggable
  boundaries with frame snapping, zoom, overlap highlighting.
- **Effect registry** — registry-driven visual/audio effects that emit FFmpeg
  filter fragments (zoom, vignette, shake, color grade, slow-motion, …).
- **Render pipeline** — `-filter_complex` graph builder + subprocess FFmpeg runner
  with progress, stage labels, and terminate→kill cancellation.
- **Segment preview** — cached per-segment proxy renders.
- **SFX library** — map SFX categories to local audio files.
- **Export** — resolution/CRF/audio-bitrate/hardware-acceleration settings.
- **Project persistence** — JSON save/load/autosave.

## Requirements

- Python 3.11+
- PySide6
- **FFmpeg** (required only for metadata probing and rendering)

Install dependencies:

```bash
pip install -e .
```

Install FFmpeg on Windows:

```bash
winget install FFmpeg
```

The app detects FFmpeg on launch and shows clear guidance if it's missing —
it won't crash without it.

## Run

```bash
python -m personal_video_editor
```

or

```bash
personal-video-editor
```

## Tests

```bash
pytest tests/ -v
```

Unit tests cover timestamp parsing, instruction parsing, the demo fixture
(exactly 10 operations), validation, and graph building. Integration tests
render real clips with FFmpeg and are skipped automatically if FFmpeg isn't
present.

## Project layout

```
src/personal_video_editor/
├── models/          # Pydantic models: EditOperation, Project, effects
├── parser/          # timestamp / instruction / edit-plan parsers
├── effects/         # effect registry + visual/audio effect definitions
├── ffmpeg/          # discovery, probe, graph builder, command builder, runner
├── services/        # project manager, asset library, preview, export
├── workers/         # QThread wrappers (probe, render, preview)
├── ui/              # main window, video panel, edit plan panel, timeline, dialogs
└── utils/           # time + validation helpers
```
