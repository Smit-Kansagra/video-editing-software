"""Composable FFmpeg argument and filter-graph generation for Shorts exports."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from personal_video_editor.shorts.config import ShortsEffect, ShortsOverlay, ShortsRenderConfig


def escape_filter_path(path: str | Path) -> str:
    """Escape a path embedded in an FFmpeg filter option (including Windows drives)."""
    value = Path(path).resolve().as_posix()
    return value.replace("\\", "/").replace(":", r"\:").replace("'", r"\'").replace(",", r"\,").replace("[", r"\[").replace("]", r"\]")


def position_expression(position: str, margin: int = 70) -> tuple[str, str]:
    positions = {
        "Top Left": (str(margin), str(margin)),
        "Top Center": ("(W-w)/2", str(margin)),
        "Top Right": (f"W-w-{margin}", str(margin)),
        "Center": ("(W-w)/2", "(H-h)/2"),
        "Bottom Left": (str(margin), f"H-h-{margin}"),
        "Bottom Center": ("(W-w)/2", f"H-h-{margin}"),
        "Bottom Right": (f"W-w-{margin}", f"H-h-{margin}"),
    }
    return positions.get(position, positions["Bottom Right"])


def build_vertical_filter(config: ShortsRenderConfig, source_label: str = "[0:v]") -> tuple[list[str], str]:
    width, height = config.output_size
    parts: list[str] = []
    if config.layout_mode == "Fit":
        parts.extend([
            f"{source_label}split=2[fitbg][fitfg]",
            f"[fitbg]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},boxblur=24:8[blurred]",
            f"[fitfg]scale={width}:{height}:force_original_aspect_ratio=decrease[foreground]",
            f"[blurred][foreground]overlay=(W-w)/2:(H-h)/2[base]",
        ])
    elif config.layout_mode == "Smart Center":
        parts.append(f"{source_label}scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}:(in_w-out_w)/2:(in_h-out_h)/2[base]")
    else:
        parts.append(f"{source_label}scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}[base]")
    return parts, "base"


def _strength_value(intensity: str) -> float:
    return {"Subtle": 0.035, "Balanced": 0.065, "Aggressive": 0.10}.get(intensity, 0.065)


def add_effect(parts: list[str], current: str, effect: ShortsEffect, index: int, width: int, height: int) -> str:
    start = max(0.0, effect.start_time)
    end = start + effect.duration
    out = f"fx{index}"
    escaped_enable = f"between(t,{start:.3f},{end:.3f})"
    kind = effect.effect_type.lower()
    if "zoom" in kind:
        amount = _strength_value(effect.intensity)
        parts.extend([
            f"[{current}]split=2[fxbase{index}][fxzoom{index}]",
            f"[fxzoom{index}]scale={int(width * (1 + amount))}:{int(height * (1 + amount))},crop={width}:{height}[fxscaled{index}]",
            f"[fxbase{index}][fxscaled{index}]overlay=(W-w)/2:(H-h)/2:enable='{escaped_enable}'[{out}]",
        ])
    elif "flash" in kind:
        parts.append(f"[{current}]eq=brightness=0.10:enable='{escaped_enable}'[{out}]")
    else:
        contrast = 1.05 if effect.intensity == "Subtle" else 1.10 if effect.intensity == "Balanced" else 1.16
        parts.append(f"[{current}]eq=contrast={contrast}:saturation=1.05:enable='{escaped_enable}'[{out}]")
    return out


@dataclass
class InputAsset:
    index: int
    kind: str
    path: Path | None = None
    overlay: ShortsOverlay | None = None
    start_time: float = 0.0
    volume: float = 1.0


def build_shorts_command(ffmpeg_path: Path, config: ShortsRenderConfig) -> list[str]:
    """Create a safe subprocess argument list and modular filter graph."""
    source = Path(config.input_path)
    output = Path(config.output_path) if config.output_path else config.suggested_output_path()
    if output is None:
        raise ValueError("An output path is required.")
    duration = config.duration
    if duration <= 0:
        raise ValueError("The selected trim has no duration.")

    args = [str(ffmpeg_path), "-y", "-hide_banner"]
    if not config.keep_segments:
        args.extend(["-ss", f"{config.start_time:.3f}"])
    args.extend(["-i", str(source)])
    assets: list[InputAsset] = []
    source_audio_index = 0

    if not config.source_has_audio:
        args.extend(["-f", "lavfi", "-t", f"{duration:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"])
        assets.append(InputAsset(index=1, kind="silent"))
        source_audio_index = 1

    def add_input(kind: str, path: str, *, overlay: ShortsOverlay | None = None, start: float = 0.0, volume: float = 1.0) -> None:
        index = 1 + len(assets)
        suffix = Path(path).suffix.lower()
        if overlay is not None and suffix in {".png", ".jpg", ".jpeg", ".webp"}:
            args.extend(["-loop", "1"])
        args.extend(["-i", str(Path(path))])
        assets.append(InputAsset(index=index, kind=kind, path=Path(path), overlay=overlay, start_time=start, volume=volume))

    for overlay in config.overlays:
        if overlay.enabled and overlay.path and Path(overlay.path).is_file():
            kind = overlay.kind if overlay.kind in {"cta", "sticker", "broll"} else "sticker"
            add_input(kind, overlay.path, overlay=overlay, start=overlay.start_time)
    if config.voiceover_path and Path(config.voiceover_path).is_file():
        add_input("voiceover", config.voiceover_path, start=config.voiceover_start, volume=config.voiceover_volume)
    if config.music_path and Path(config.music_path).is_file():
        add_input("music", config.music_path, start=config.music_start, volume=config.music_volume)
    for event in config.sfx_events:
        if event.enabled and event.path and Path(event.path).is_file():
            add_input("sfx", event.path, start=event.start_time, volume=event.volume)

    width, height = config.output_size
    source_video_label = "[0:v]"
    source_audio_label = f"[{source_audio_index}:a]"
    cut_video_parts: list[str] = []
    cut_audio_parts: list[str] = []
    if config.keep_segments:
        video_labels: list[str] = []
        audio_labels: list[str] = []
        for index, segment in enumerate(config.keep_segments):
            video_label = f"keepv{index}"
            cut_video_parts.append(
                f"[0:v]trim=start={segment.source_start:.3f}:end={segment.source_end:.3f},"
                f"setpts=PTS-STARTPTS[{video_label}]"
            )
            video_labels.append(f"[{video_label}]")
            if config.source_has_audio:
                audio_label = f"keepa{index}"
                cut_audio_parts.append(
                    f"[0:a]atrim=start={segment.source_start:.3f}:end={segment.source_end:.3f},"
                    f"asetpts=PTS-STARTPTS[{audio_label}]"
                )
                audio_labels.append(f"[{audio_label}]")
        if len(video_labels) == 1:
            source_video_label = video_labels[0]
        else:
            cut_video_parts.append(
                f"{''.join(video_labels)}concat=n={len(video_labels)}:v=1:a=0[cutvideo]"
            )
            source_video_label = "[cutvideo]"
        if config.source_has_audio:
            if len(audio_labels) == 1:
                source_audio_label = audio_labels[0]
            else:
                cut_audio_parts.append(
                    f"{''.join(audio_labels)}concat=n={len(audio_labels)}:v=0:a=1[cutaudio]"
                )
                source_audio_label = "[cutaudio]"

    vertical_parts, current = build_vertical_filter(config, source_video_label)
    video_parts = cut_video_parts + vertical_parts
    effects = list(config.effects)
    if config.hook_enabled and not any(effect.effect_type == "Hook Zoom" for effect in effects):
        effects.insert(0, ShortsEffect(effect_type="Hook Zoom", start_time=0.0, duration=min(config.hook_duration, duration), intensity=config.hook_strength))
    for index, effect in enumerate((item for item in effects if item.enabled)):
        current = add_effect(video_parts, current, effect, index, width, height)

    for index, asset in enumerate(item for item in assets if item.overlay is not None):
        overlay = asset.overlay
        assert overlay is not None
        prepared = f"overlayasset{index}"
        filters = ["format=rgba"]
        if overlay.chroma_key:
            filters.append(f"chromakey=0x00FF00:{overlay.chroma_similarity:.3f}:{overlay.chroma_blend:.3f}")
        if overlay.kind == "broll":
            filters.extend([
                f"scale={width}:{height}:force_original_aspect_ratio=increase",
                f"crop={width}:{height}",
            ])
        else:
            filters.append(f"scale=iw*{overlay.scale:.4f}:-1")
        filters.extend([f"colorchannelmixer=aa={overlay.opacity:.3f}", f"setpts=PTS-STARTPTS+{overlay.start_time:.3f}/TB"])
        video_parts.append(f"[{asset.index}:v]{','.join(filters)}[{prepared}]")
        x, y = position_expression(overlay.position)
        if overlay.x is not None:
            x = str(overlay.x)
        if overlay.y is not None:
            y = str(overlay.y)
        out = f"overlayed{index}"
        video_parts.append(f"[{current}][{prepared}]overlay={x}:{y}:enable='between(t,{overlay.start_time:.3f},{overlay.start_time + overlay.duration:.3f})':eof_action=pass[{out}]")
        current = out

    if config.captions.file_path and Path(config.captions.file_path).is_file():
        captions = config.captions
        alignment = {"Top": 8, "Center": 5, "Bottom": 2}.get(captions.position, 2)
        box = 1 if captions.background_box else 0
        font_name = captions.font.replace("'", "")
        style = (
            f"FontName={font_name},FontSize={captions.font_size},Bold={-1 if captions.bold else 0},"
            f"Outline={captions.outline},Shadow={captions.shadow},BorderStyle={3 if box else 1},"
            f"Alignment={alignment},MarginV={captions.vertical_offset},PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000"
        )
        video_parts.append(f"[{current}]subtitles=filename='{escape_filter_path(captions.file_path)}':force_style='{style}'[captioned]")
        current = "captioned"
    video_parts.append(f"[{current}]fps={config.fps},format=yuv420p[vout]")

    audio_parts: list[str] = list(cut_audio_parts)
    mix_labels: list[str] = []
    source_label = "sourceaudio"
    audio_parts.append(f"{source_audio_label}atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,volume={config.source_volume:.3f}[{source_label}]")
    voice = next((item for item in assets if item.kind == "voiceover"), None)
    if voice is not None:
        delay = int(voice.start_time * 1000)
        fade_out_start = max(0.0, duration - config.voiceover_fade_out)
        audio_parts.append(
            f"[{voice.index}:a]asetpts=PTS-STARTPTS,adelay=delays={delay}:all=1,volume={voice.volume:.3f},"
            f"afade=t=in:st={voice.start_time:.3f}:d={config.voiceover_fade_in:.3f},"
            f"afade=t=out:st={fade_out_start:.3f}:d={config.voiceover_fade_out:.3f}[voicebase]"
        )
        if config.ducking_enabled:
            audio_parts.extend([
                "[voicebase]asplit=2[voiceside][voicemix]",
                f"[{source_label}][voiceside]sidechaincompress=threshold=0.04:ratio=8:attack=20:release=500[ducked]",
            ])
            source_label = "ducked"
            mix_labels.append("[voicemix]")
        else:
            mix_labels.append("[voicebase]")
    mix_labels.insert(0, f"[{source_label}]")

    for index, asset in enumerate(item for item in assets if item.kind in {"music", "sfx"} or (item.kind == "cta" and item.overlay is not None and item.overlay.audio_enabled)):
        label = f"extraaudio{index}"
        delay = int(asset.start_time * 1000)
        chain = f"[{asset.index}:a]asetpts=PTS-STARTPTS"
        if asset.kind == "music" and config.music_loop:
            chain += ",aloop=loop=-1:size=2147483647"
        chain += f",atrim=0:{duration:.3f},adelay=delays={delay}:all=1,volume={asset.volume:.3f}"
        if asset.kind == "music":
            fade_out_start = max(0.0, duration - config.music_fade_out)
            chain += f",afade=t=in:st={asset.start_time:.3f}:d={config.music_fade_in:.3f},afade=t=out:st={fade_out_start:.3f}:d={config.music_fade_out:.3f}"
        audio_parts.append(f"{chain}[{label}]")
        mix_labels.append(f"[{label}]")
    audio_parts.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=longest:dropout_transition=0")
    enhancement = config.audio_enhancement
    if enhancement == "Strong":
        audio_parts[-1] += ",loudnorm=I=-14:TP=-1.0:LRA=7,alimiter=limit=0.95[aout]"
    elif enhancement == "Normal":
        audio_parts[-1] += ",loudnorm=I=-16:TP=-1.5:LRA=11,alimiter=limit=0.95[aout]"
    else:
        audio_parts[-1] += ",alimiter=limit=0.98[aout]"

    graph = ";".join(video_parts + audio_parts)
    args.extend([
        "-filter_complex", graph,
        "-map", "[vout]", "-map", "[aout]",
        "-t", f"{duration:.3f}", "-r", str(config.fps),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", "-progress", "pipe:1", "-nostats", str(output),
    ])
    return args
