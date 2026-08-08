# Build prompt: Personal timestamp-based AI video editor

You are a senior full-stack engineer specializing in video-processing software. Build a complete, polished, local-first application called **Personal AI Video Editor**. This software is for one private user. It must accept a source video plus a plain-text editing plan containing timestamps and natural-language instructions, convert those instructions into editable operations, preview them, apply all edits automatically, and export the final video.

Do not build only a mockup. Build a working end-to-end application with real video processing, validation, progress reporting, preview, export, and download.

## 1. Product goal

The user will:

1. Upload or drag and drop a video.
2. Paste an editing analysis containing timestamp ranges, visual-edit instructions, and sound/music instructions.
3. Click **Parse edit plan**.
4. Review parsed edits in a timestamped list beside the video.
5. Enable, disable, modify, delete, reorder, or add edits.
6. Preview an individual edit or all edits.
7. Click **Implement all edits**.
8. Wait while the application processes the video.
9. Watch the edited result.
10. Click **Download edited video** below the video.

The application must run locally so private videos do not need to be uploaded to a third-party service.

## 2. Recommended implementation

Create a desktop application using:

- Electron for the desktop shell.
- React and TypeScript for the interface.
- A local Node.js processing service.
- FFmpeg and FFprobe for video inspection, filter graphs, audio mixing, rendering, and export.
- A structured JSON edit-decision list as the internal project format.
- A local project folder for source media, generated previews, waveform data, proxies, cached effects, and final exports.

If the environment cannot package Electron, first produce a local web application with the same React interface and local backend, then add Electron packaging. Do not replace real processing with simulated buttons.

## 3. Main interface

Use a clean, responsive dark editing interface. The primary workspace must have two side-by-side panels.

### Left panel: video workspace

Include:

- Source/edited video player.
- Play, pause, seek, current time, duration, volume, mute, playback speed, and fullscreen controls.
- Scrubbable timeline with edit markers and colored time ranges.
- A playhead synchronized with the selected edit.
- Tabs or a toggle for **Original** and **Edited preview**.
- Before/after comparison mode if practical.
- Under the player, show processing progress, status, warnings, and errors.
- After rendering succeeds, show a prominent **Download edited video** button directly below the player.
- Also provide **Open export folder** and **Render again** actions.

### Right panel: editing plan

Include:

- Large text area titled **Paste editing analysis**.
- **Parse edit plan** button.
- **Add edit manually** button.
- Parsed edit cards sorted by start time.
- Each edit card must show:
  - Enable/disable checkbox.
  - Start time and end time.
  - Scene label.
  - Visual effect type.
  - Visual parameters.
  - Audio/SFX instructions.
  - Validation state.
  - Preview button.
  - Edit button.
  - Duplicate button.
  - Delete button.
- Filters for all, visual, audio, warning, invalid, and disabled operations.
- **Implement selected edits** and **Implement all edits** buttons.
- Undo and redo.
- Save and load project.

On narrow screens, stack the video workspace above the editing-plan panel without losing any function.

## 4. Input format and parser

Accept loose text in this general form:

```text
04:11.251
Snake reveal par snap zoom, dark vignette
low suspense drone

04:14.554–04:26.967
Snake confrontation par 0.85x slow-motion, slight shake; duration preserve karo
Fast heartbeat + tension riser; lunge par impact hit
```

The parser must tolerate:

- A single timestamp or a timestamp range.
- Hyphen, en dash, em dash, or a line break after the start timestamp.
- `MM:SS.mmm`, `HH:MM:SS.mmm`, `MM:SS`, and `HH:MM:SS` formats.
- Mixed English and Hindi/Hinglish instructions such as `par`, `karo`, and `duration preserve karo`.
- Visual and audio instructions on separate lines.
- Wrapped lines caused by copied text.
- Blank lines between entries.
- Missing end times.

When only one timestamp is present, assign a short default effect duration that the user can edit, but never extend it beyond the video duration. Mark inferred values clearly in the UI.

Parse the text into structured operations. Do not send videos or edit plans to an external AI service. Implement a deterministic local rule-based parser first. Keep the parser modular so a local language model or optional API can be added later.

If an instruction is ambiguous or unsupported:

- Preserve the original text.
- Mark the operation **Needs review**.
- Suggest the closest supported effect.
- Never silently ignore it.

## 5. Internal edit-decision format

Represent every instruction with a typed structure similar to:

```ts
interface EditOperation {
  id: string;
  enabled: boolean;
  startMs: number;
  endMs: number;
  sceneLabel: string;
  rawVisualInstruction: string;
  rawAudioInstruction: string;
  visualEffects: VisualEffect[];
  audioEffects: AudioEffect[];
  preserveSegmentDuration: boolean;
  inferredFields: string[];
  status: "valid" | "warning" | "invalid";
  warningMessages: string[];
}
```

Save the complete project as JSON, including the source-media reference, video metadata, operations, application settings, asset mappings, and export settings. Include a schema version for future migrations.

## 6. Required visual effects

Implement real FFmpeg-based processing for these effects:

### Zoom and motion

- Snap zoom.
- Subtle punch-in.
- Gentle zoom.
- Slow cinematic zoom.
- Smooth push-in.
- Tracking zoom centered on a user-selectable point.
- Slight slow push-in.
- Zoom-out.
- User controls for start scale, end scale, speed, easing, and focal point.

Use smooth interpolation. Avoid sudden jumps unless the instruction explicitly requests a snap zoom.

### Speed effects

- Constant slow motion such as `0.85x`.
- Constant fast motion such as `1.20x`.
- Speed ramp with configurable start, peak, and end speed.
- Frame interpolation option when supported.
- Duration-preservation mode.

For **duration preserve**, keep the entire output timeline and total video duration unchanged. If the selected segment is slowed down or sped up, use a clear strategy chosen in settings:

1. Remap the source frames within the same segment boundaries, or
2. Compensate with an adjacent speed change inside the same selected range.

Never shift later timestamps when duration preservation is enabled. Show a warning if preserving duration changes the intended motion noticeably.

### Camera and finishing effects

- Slight camera shake with intensity, frequency, and decay controls.
- Dark vignette.
- Gradual vignette.
- Warm color grade.
- Reflection enhancement using practical local color/contrast/highlight adjustments.
- Final-frame hold/freeze for an exact user-defined duration, such as `0.35 sec`.
- Fade in and fade out.
- Optional stabilization toggle.

Effects must apply only inside their specified timestamp ranges. Use keyframes or time-enabled filters so effects enter and exit cleanly.

## 7. Required audio features

Implement:

- Original-audio preservation.
- Per-segment original-audio volume control.
- Sound-effect overlays at a timestamp or across a range.
- Background ambience and music beds.
- Fade in, fade out, looping, trimming, delay, and volume control.
- Side-chain ducking or automatic volume reduction so SFX/music do not overpower dialogue.
- Optional normalization and limiter on final output.
- Audio waveform in the timeline if practical.

Support these instruction categories:

- Low suspense drone.
- Fast heartbeat.
- Tension riser.
- Impact hit at a specific event.
- Scratching/digging sound.
- Light crunch.
- Camera click.
- Soft pop.
- Water ambience.
- Light splashes.
- Fast footsteps.
- Short whoosh.
- Soft wind.
- Emotional music rise.
- Cave ambience.
- Low rumble.
- Soft footsteps.
- Hopeful chime.

Do not distribute copyrighted audio. Create an **SFX Library** screen where the user maps each semantic sound category to a local audio file. Include support for WAV, MP3, AAC, and FLAC when available through FFmpeg. If an edit references an unmapped sound, show **Missing audio asset** and prevent silent omission. Allow the user to browse for a file, preview it, set volume, trim it, and save the mapping.

For event phrases such as `lunge par impact hit`, create an event marker inside the segment. Let the user position it manually. If no exact event time is provided, place it at the segment midpoint as an inferred value and mark it for review.

## 8. Example editing plan that must work

Use this exact text as a built-in parser fixture and demo project:

```text
04:11.251
Snake reveal par snap zoom, dark vignette
low suspense drone

04:14.554–04:26.967
Snake confrontation par 0.85x slow-motion, slight shake; duration preserve karo
Fast heartbeat + tension riser; lunge par impact hit

05:33.733–05:39.539
Digging/search close-up par tracking zoom
Soft scratching/digging SFX

05:59.359–06:03.663
Feeding/search shot par subtle punch-in
Light crunch + scratching SFX

06:38.298–06:42.702
Group pose par gentle zoom; final frame ko 0.35 sec hold karo
Soft pop + very light camera-click

06:42.702–06:51.811
Water sequence par smooth push-in, subtle reflection enhancement
Water ambience + light splashes

06:54.614–07:00.620
Running/dust sequence par 1.20x speed ramp, duration preserve karo
Fast footsteps + two short whooshes

07:09.629–07:19.639
Sunset burrow par slow cinematic zoom, warmer grade
Soft wind + emotional music rise

07:19.639–07:29.649
Empty tunnel par gradual vignette, slight slow push-in
Cave ambience + very low rumble

07:29.649–07:36.256
Family exit/walk par smooth push-in
Soft footsteps + hopeful chime
```

Expected parser behavior:

- Produce ten ordered edit entries.
- Infer an editable end time only for the first single-timestamp entry.
- Separate scene labels, visual effects, and audio instructions.
- Detect exact numeric parameters: `0.85x`, `0.35 sec`, and `1.20x`.
- Set `preserveSegmentDuration` for the two instructions containing `duration preserve karo`.
- Convert `warmer grade` to a warm color-grade operation.
- Convert `two short whooshes` into two separately positionable audio events.
- Mark event timing as inferred when the text does not supply an exact timestamp.

## 9. Timeline behavior

Build a timeline that:

- Displays the complete video duration.
- Shows each edit as a colored range.
- Shows point effects and SFX as markers.
- Allows dragging range boundaries and event markers.
- Snaps to frames and nearby markers.
- Updates form values when an item is dragged.
- Seeks the video when an edit is selected.
- Highlights overlapping operations.
- Warns about invalid ranges, out-of-bounds timestamps, missing assets, and conflicting speed operations.
- Supports zooming the timeline in and out.

## 10. Processing architecture

Create a processing pipeline with these stages:

1. Validate source file and read metadata with FFprobe.
2. Validate every timestamp against video duration.
3. Resolve edit operations and audio assets.
4. Generate a low-resolution proxy for responsive preview when useful.
5. Build a deterministic FFmpeg filter graph.
6. Render a selected-segment preview quickly.
7. Render the complete edited video.
8. Validate the exported file with FFprobe.
9. Display the result in the edited video player.
10. Enable download/save only after successful validation.

The implementation must correctly handle multiple edits without accidentally resetting timestamps. Prefer one coherent timeline/filter graph or a carefully designed segment-and-concatenate pipeline. Preserve audio/video synchronization.

Run FFmpeg in a background worker/process so the interface remains responsive. Display:

- Current stage.
- Percentage progress.
- Processed time versus total duration.
- Estimated time remaining when calculable.
- Cancel button.
- Clear error message and expandable technical log.

A cancelled or failed render must not overwrite a previously successful export.

## 11. Preview strategy

Provide two preview levels:

- **Quick edit preview:** render only the selected time range at proxy resolution.
- **Full preview/render:** process all enabled operations.

Cache preview files by source fingerprint, edit-operation hash, and preview settings. Invalidate only affected previews when an edit changes.

## 12. Export and download

Include export presets and custom settings:

- MP4 with H.264 video and AAC audio as the default compatibility option.
- Source resolution, 1080p, and 720p choices.
- Match source frame rate by default.
- Quality control using CRF or a user-friendly quality slider.
- Audio bitrate setting.
- Hardware acceleration when detected, with safe software fallback.
- Output filename and folder picker.

After rendering:

- Show the edited video in the player.
- Place **Download edited video** immediately below it.
- In Electron, the button must open a save dialog or reveal the existing export.
- In browser mode, the button must download the generated file from the local backend.
- Show output path, file size, duration, resolution, frame rate, and creation status.

## 13. Validation and safety

Implement all of the following:

- Reject unsupported or corrupt source files with useful messages.
- Prevent negative timestamps and end times before start times.
- Clamp inferred ranges to video duration, but require confirmation for user-entered invalid ranges.
- Warn when an edit starts after the source video ends.
- Detect overlapping speed changes and require resolution.
- Detect missing SFX/music mappings.
- Escape paths and arguments safely; do not construct unsafe shell command strings.
- Keep all processing local.
- Never delete the source video.
- Store temporary files in a dedicated cache folder and provide a safe clear-cache action.
- Auto-save projects and recover an interrupted session.

## 14. Accessibility and usability

- Keyboard shortcuts for play/pause, seek, undo, redo, save, preview, and render.
- Visible focus states.
- Accessible labels and tooltips.
- High-contrast text.
- Confirmation before removing an edit with unsaved changes.
- Helpful empty states.
- First-run setup that locates or installs/configures FFmpeg without hiding failures.
- Settings screen for default export options, proxy quality, cache directory, duration-preservation strategy, SFX mappings, and theme.

## 15. Project structure and engineering quality

Use a maintainable structure with separate modules for:

- UI components.
- Project state.
- Text parser.
- Effect registry.
- FFmpeg command/filter-graph builder.
- Preview manager.
- Render queue.
- Asset library.
- Export manager.
- Validation.
- Electron IPC or local API.
- Tests.

Requirements:

- Strict TypeScript.
- No placeholder functions in the final result.
- No fake progress or fake rendering.
- Clear error handling.
- Structured logs.
- Unit tests for timestamp parsing, Hinglish phrase parsing, operation generation, validation, and FFmpeg graph construction.
- Integration tests using short generated test videos and test-tone/test-SFX files.
- A parser test asserting that the supplied demo input produces ten operations.
- A rendering test confirming output duration remains unchanged when duration preservation is enabled.
- A rendering test confirming effects are limited to their selected time ranges.

## 16. Effect registry

Create a registry-driven effect system rather than hard-coding UI forms. Each effect definition should contain:

- Stable effect ID.
- Display name.
- Category.
- Supported parameters and types.
- Defaults and allowed ranges.
- Parser keywords and synonyms.
- Validation function.
- FFmpeg graph-builder function.
- Preview support status.

Start with all effects listed in this specification, but make it easy to add more effects later.

## 17. Deliverables

Produce:

1. Complete source code.
2. Working development commands.
3. Production build/package commands.
4. FFmpeg setup instructions for Windows, macOS, and Linux.
5. Project architecture documentation.
6. JSON edit-plan schema.
7. Demo project containing the supplied sample instructions.
8. Automated tests.
9. A concise user guide covering upload, parsing, editing, SFX mapping, preview, rendering, and download.
10. A list of known limitations that truthfully distinguishes implemented behavior from future improvements.

## 18. Build order

Implement in this order and keep the application runnable after every phase:

1. Project shell and side-by-side UI.
2. Video upload, playback, FFprobe metadata, and project persistence.
3. Timestamp/instruction parser and editable operation cards.
4. Timeline ranges and markers.
5. Effect registry and visual effects.
6. SFX library and audio mixing.
7. Segment preview.
8. Full render pipeline with progress and cancellation.
9. Edited-video playback and download button.
10. Validation, tests, packaging, and documentation.

## 19. Acceptance criteria

The project is complete only when all of these are true:

- A user can load a real video.
- The supplied sample edit plan parses into ten editable entries.
- The entries appear in chronological order beside the video.
- Selecting an entry seeks to its timestamp.
- The user can adjust timestamps, parameters, focal point, event position, and SFX asset.
- Snap zoom, slow motion, speed ramp, shake, tracking zoom, punch-in, gentle zoom, push-in, vignette, warm grade, reflection enhancement, and frame hold create visible output.
- Mapped audio effects are mixed at the requested positions.
- Missing audio files generate visible warnings instead of being skipped.
- **Implement all edits** performs real processing.
- Duration-preserved operations do not shift later timeline timestamps or change total output duration.
- The edited result plays in the application.
- A **Download edited video** button is shown below the video after success.
- The downloaded/exported file is valid and includes synchronized audio.
- The source file remains unchanged.
- The application can be restarted and a saved project reopened.

Begin by showing the proposed folder structure, data flow, parser design, and FFmpeg rendering strategy. Then implement the application phase by phase. For every phase, provide complete files rather than fragments, explain how to run and test the current build, and do not claim a feature works until it has a real implementation and test or manual verification path.
