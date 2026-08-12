"""Strict one-paste director plan for fully automated Shorts edits."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from personal_video_editor.shorts.asset_catalog import LocalAsset
from personal_video_editor.shorts.config import (
    CaptionConfig,
    ShortsCaptionCue,
    ShortsEffect,
    ShortsKeepSegment,
    ShortsOverlay,
    ShortsRenderConfig,
    ShortsSFXEvent,
)
from personal_video_editor.shorts.pasted_plan import PastedPlanError, parse_timestamp


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlanKeepSegment(_StrictModel):
    source_start: str | float
    source_end: str | float
    reason: str = ""


class PlanCaption(_StrictModel):
    source_start: str | float
    source_end: str | float
    text: str = Field(min_length=1, max_length=180)


class PlanEffect(_StrictModel):
    source_time: str | float
    effect_type: Literal["Hook Zoom", "Punch Zoom", "Micro Zoom", "Contrast Pulse", "Highlight Flash"]
    duration: float = Field(default=0.35, gt=0.02, le=5.0)
    intensity: Literal["Subtle", "Balanced", "Aggressive"] = "Balanced"
    reason: str = ""


class PlanSFX(_StrictModel):
    source_time: str | float
    asset_id: str
    volume: float = Field(default=0.75, ge=0.0, le=2.0)
    reason: str = ""


class PlanOverlay(_StrictModel):
    source_time: str | float
    asset_id: str
    mode: Literal["sticker", "green_screen", "broll"] = "sticker"
    duration: float = Field(default=2.0, gt=0.05, le=120.0)
    position: Literal[
        "Top Left", "Top Center", "Top Right", "Center",
        "Bottom Left", "Bottom Center", "Bottom Right",
    ] = "Center"
    scale: float = Field(default=0.3, gt=0.02, le=2.0)
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    reason: str = ""


class PlanSettings(_StrictModel):
    layout_mode: Literal["Fill", "Fit", "Smart Center"] = "Smart Center"
    caption_style: str = "Bold Shorts"
    caption_position: Literal["Top", "Center", "Bottom"] = "Bottom"
    caption_font: str = "Arial"
    caption_font_size: int = Field(default=54, ge=24, le=96)
    caption_highlight_words: bool = True
    audio_enhancement: Literal["Off", "Normal", "Strong"] = "Normal"
    source_volume: float = Field(default=1.0, ge=0.0, le=2.0)


class AutomatedDirectorPlan(_StrictModel):
    schema_version: int = 1
    title: str = Field(default="Automated Short", max_length=120)
    editorial_summary: str = Field(default="", max_length=1000)
    keep_segments: list[PlanKeepSegment] = Field(min_length=1)
    captions: list[PlanCaption] = Field(default_factory=list)
    effects: list[PlanEffect] = Field(default_factory=list)
    sfx: list[PlanSFX] = Field(default_factory=list)
    overlays: list[PlanOverlay] = Field(default_factory=list)
    settings: PlanSettings = Field(default_factory=PlanSettings)


@dataclass(frozen=True)
class AutomatedPlanCounts:
    keep_segments: int
    captions: int
    effects: int
    sfx: int
    overlays: int
    source_duration: float
    output_duration: float


def _seconds(value: str | float, label: str) -> float:
    try:
        return parse_timestamp(str(value))
    except PastedPlanError as exc:
        raise PastedPlanError(f"{label}: {exc}") from exc


def _strip_code_fence(text: str) -> str:
    value = text.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", value, re.DOTALL | re.IGNORECASE)
    return fenced.group(1).strip() if fenced else value


def parse_automated_plan(text: str) -> AutomatedDirectorPlan:
    """Parse a JSON-only plan and reject prose, unknown keys, and malformed fields."""

    if not text.strip():
        raise PastedPlanError("Paste the JSON director plan first.")
    try:
        raw = json.loads(_strip_code_fence(text))
    except json.JSONDecodeError as exc:
        raise PastedPlanError(
            f"Plan is not valid JSON (line {exc.lineno}, column {exc.colno}): {exc.msg}"
        ) from exc
    try:
        plan = AutomatedDirectorPlan.model_validate(raw)
    except ValidationError as exc:
        first = exc.errors()[0]
        location = ".".join(str(part) for part in first["loc"])
        raise PastedPlanError(f"Invalid plan field '{location}': {first['msg']}") from exc
    if plan.schema_version != 1:
        raise PastedPlanError("Unsupported plan schema_version; expected 1.")
    return plan


def _segments(plan: AutomatedDirectorPlan, config: ShortsRenderConfig) -> list[ShortsKeepSegment]:
    result = [
        ShortsKeepSegment(
            source_start=_seconds(item.source_start, f"keep_segments[{index}].source_start"),
            source_end=_seconds(item.source_end, f"keep_segments[{index}].source_end"),
            reason=item.reason,
        )
        for index, item in enumerate(plan.keep_segments)
    ]
    previous_end = -1.0
    trim_end = config.end_time or config.source_duration
    for index, segment in enumerate(result):
        if segment.source_start < config.start_time - 0.05:
            raise PastedPlanError(f"keep_segments[{index}] starts before the selected source trim")
        if trim_end and segment.source_end > trim_end + 0.05:
            raise PastedPlanError(f"keep_segments[{index}] ends beyond the source video")
        if segment.source_start < previous_end - 0.001:
            raise PastedPlanError("keep_segments must be ordered and cannot overlap")
        previous_end = segment.source_end
    return result


def _map_source_time(source_time: float, segments: list[ShortsKeepSegment], label: str) -> float:
    elapsed = 0.0
    for segment in segments:
        if segment.source_start - 0.001 <= source_time <= segment.source_end + 0.001:
            return round(elapsed + min(max(source_time - segment.source_start, 0.0), segment.duration), 3)
        elapsed += segment.duration
    raise PastedPlanError(f"{label} points to source footage removed by keep_segments")


def _map_source_interval(
    start: float,
    end: float,
    segments: list[ShortsKeepSegment],
    label: str,
) -> tuple[float, float]:
    if start >= end:
        raise PastedPlanError(f"{label} start must be before end")
    mapped_start = _map_source_time(start, segments, f"{label}.source_start")
    mapped_end = _map_source_time(end, segments, f"{label}.source_end")
    for segment in segments:
        if segment.source_start - 0.001 <= start and end <= segment.source_end + 0.001:
            return mapped_start, mapped_end
    raise PastedPlanError(f"{label} crosses a removed section; split it into separate cues")


def _map_event_time(
    source_time: float,
    segments: list[ShortsKeepSegment],
    output_duration: float,
    label: str,
) -> float:
    mapped = _map_source_time(source_time, segments, label)
    if mapped >= output_duration - 0.02:
        raise PastedPlanError(f"{label} must occur before the end of the edited video")
    return mapped


def _asset(asset_id: str, catalog: list[LocalAsset], expected: set[str], label: str) -> LocalAsset:
    match = next((item for item in catalog if item.asset_id == asset_id), None)
    if match is None or not Path(match.path).is_file():
        raise PastedPlanError(f"{label}: unknown or missing local asset_id '{asset_id}'")
    if match.kind not in expected:
        raise PastedPlanError(
            f"{label}: asset '{asset_id}' is {match.kind}, expected {', '.join(sorted(expected))}"
        )
    return match


def _safe_caption_text(text: str) -> str:
    value = re.sub(r"\s+", " ", text).strip()
    return value.replace("{", "(").replace("}", ")").replace("<", "").replace(">", "")


def _srt_time(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def write_generated_captions(cues: list[ShortsCaptionCue], output_dir: Path) -> Path:
    """Materialize deterministic SRT captions for FFmpeg/libass."""

    output_dir.mkdir(parents=True, exist_ok=True)
    body = "\n\n".join(
        f"{index}\n{_srt_time(cue.start_time)} --> {_srt_time(cue.end_time)}\n{_safe_caption_text(cue.text)}"
        for index, cue in enumerate(cues, 1)
    ) + "\n"
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]
    target = output_dir / f"automated_captions_{digest}.srt"
    target.write_text(body, encoding="utf-8")
    return target


def import_automated_plan(
    config: ShortsRenderConfig,
    text: str,
    catalog: list[LocalAsset],
    caption_dir: Path,
) -> tuple[ShortsRenderConfig, AutomatedPlanCounts]:
    """Convert one strict web-ChatGPT response into a render-ready Shorts config."""

    plan = parse_automated_plan(text)
    segments = _segments(plan, config)
    output_duration = sum(item.duration for item in segments)

    cues: list[ShortsCaptionCue] = []
    for index, item in enumerate(plan.captions):
        start, end = _map_source_interval(
            _seconds(item.source_start, f"captions[{index}].source_start"),
            _seconds(item.source_end, f"captions[{index}].source_end"),
            segments,
            f"captions[{index}]",
        )
        cues.append(ShortsCaptionCue(start_time=start, end_time=end, text=item.text))

    effects: list[ShortsEffect] = []
    for index, item in enumerate(plan.effects):
        source_time = _seconds(item.source_time, f"effects[{index}].source_time")
        at = _map_event_time(
            source_time,
            segments,
            output_duration,
            f"effects[{index}].source_time",
        )
        effects.append(ShortsEffect(
            effect_type=item.effect_type,
            start_time=at,
            duration=min(item.duration, max(0.05, output_duration - at)),
            intensity=item.intensity,
            reason=item.reason or "Automated director plan",
        ))

    sfx_events: list[ShortsSFXEvent] = []
    for index, item in enumerate(plan.sfx):
        asset = _asset(item.asset_id, catalog, {"sfx"}, f"sfx[{index}]")
        at = _map_event_time(
            _seconds(item.source_time, f"sfx[{index}].source_time"),
            segments,
            output_duration,
            f"sfx[{index}].source_time",
        )
        sfx_events.append(ShortsSFXEvent(
            category=asset.name,
            path=asset.path,
            start_time=at,
            volume=item.volume,
            reason=item.reason or "Automated director plan",
        ))

    overlays: list[ShortsOverlay] = []
    for index, item in enumerate(plan.overlays):
        mode = item.mode.casefold().replace("-", "_").replace(" ", "_")
        expected = {"broll"} if mode == "broll" else {"cta", "sticker"} if mode == "green_screen" else {"sticker"}
        if mode not in {"sticker", "green_screen", "broll"}:
            raise PastedPlanError(f"overlays[{index}].mode must be sticker, green_screen, or broll")
        asset = _asset(item.asset_id, catalog, expected, f"overlays[{index}]")
        at = _map_event_time(
            _seconds(item.source_time, f"overlays[{index}].source_time"),
            segments,
            output_duration,
            f"overlays[{index}].source_time",
        )
        overlays.append(ShortsOverlay(
            kind="broll" if mode == "broll" else "cta" if mode == "green_screen" else "sticker",
            path=asset.path,
            start_time=at,
            duration=min(item.duration, max(0.05, output_duration - at)),
            position="Center" if mode == "broll" else item.position,
            scale=1.0 if mode == "broll" else item.scale,
            opacity=item.opacity,
            chroma_key=mode == "green_screen" and asset.chroma_key,
            reason=item.reason or "Automated director plan",
        ))

    settings = plan.settings
    caption_path = write_generated_captions(cues, caption_dir) if cues else None
    captions = CaptionConfig(
        file_path=str(caption_path) if caption_path else "",
        style=settings.caption_style,
        font=settings.caption_font,
        font_size=settings.caption_font_size,
        bold=True,
        position=settings.caption_position,
        vertical_offset=260,
        outline=4,
        shadow=2,
        background_box=False,
        max_words=5,
        highlight_words=settings.caption_highlight_words,
    )
    updated = config.model_copy(deep=True)
    updated.keep_segments = segments
    updated.caption_cues = cues
    updated.captions = captions
    updated.effects = effects
    updated.sfx_events = sfx_events
    updated.overlays = overlays
    updated.layout_mode = settings.layout_mode
    updated.audio_enhancement = settings.audio_enhancement
    updated.source_volume = settings.source_volume
    updated.hook_enabled = False
    updated.auto_visuals = False
    updated.auto_sfx = False
    # Rights, originality, watermark, and human-review confirmations are never
    # asserted by an AI plan. They remain explicit user decisions in the UI.
    updated = ShortsRenderConfig.model_validate(updated.model_dump())
    return updated, AutomatedPlanCounts(
        keep_segments=len(segments),
        captions=len(cues),
        effects=len(effects),
        sfx=len(sfx_events),
        overlays=len(overlays),
        source_duration=max(0.0, (config.end_time or config.source_duration) - config.start_time),
        output_duration=output_duration,
    )


def automated_analysis_template(catalog: list[LocalAsset]) -> str:
    """Prompt ChatGPT web to return one deterministic, locally resolvable plan."""

    assets = [asset.public_dict() for asset in catalog]
    return (
        "You are the editing director for a retention-focused vertical Short. Analyze the FULL video I upload once, "
        "including spoken words, pauses, false starts, visual content, and semantic beats. Return ONLY one valid JSON "
        "object—no markdown and no explanation. Do not copy any creator's logo, wording, footage, or proprietary assets.\n\n"
        "EDITING GOAL\n"
        "- Preserve my original meaning and voice. Never invent dialogue.\n"
        "- Build a strong 1-3 second hook and a coherent 20-60 second story when the source permits.\n"
        "- Remove setup/teardown, false starts, repeated takes, irrelevant tangents, and dead pauses over ~0.25s.\n"
        "- Keep enough breaths that speech remains natural; every cut must preserve sentence continuity.\n"
        "- Use presenter-led warm editorial pacing: clean punch-ins, selective bold captions, contextual B-roll, and "
        "motion accents every 2-5 seconds. Do not insert effects randomly.\n"
        "- Times in every field are ABSOLUTE SOURCE-VIDEO times. The software will remap them after cuts.\n"
        "- Use only asset_id values from AVAILABLE_LOCAL_ASSETS. If no suitable asset exists, omit that event. "
        "Never output file paths or URLs.\n"
        "- Captions should be short readable phrases (roughly 2-5 words) and must stay inside one kept segment.\n"
        "- Do not claim copyright ownership, commercial rights, originality, human review, or monetization approval.\n\n"
        "ALLOWED EFFECTS: Hook Zoom, Punch Zoom, Micro Zoom, Contrast Pulse, Highlight Flash.\n"
        "ALLOWED INTENSITY: Subtle, Balanced, Aggressive.\n"
        "ALLOWED OVERLAY MODES: sticker, green_screen, broll.\n"
        "ALLOWED POSITIONS: Top Left, Top Center, Top Right, Center, Bottom Left, Bottom Center, Bottom Right.\n\n"
        "REQUIRED JSON SHAPE\n"
        "{\n"
        '  "schema_version": 1,\n'
        '  "title": "short descriptive title",\n'
        '  "editorial_summary": "what was removed and why",\n'
        '  "keep_segments": [{"source_start":"00:00.000","source_end":"00:03.200","reason":"hook"}],\n'
        '  "captions": [{"source_start":"00:00.200","source_end":"00:01.200","text":"KEY PHRASE"}],\n'
        '  "effects": [{"source_time":"00:00.200","effect_type":"Hook Zoom","duration":0.35,"intensity":"Balanced","reason":"hook emphasis"}],\n'
        '  "sfx": [{"source_time":"00:00.200","asset_id":"EXACT_LOCAL_ID","volume":0.75,"reason":"transition"}],\n'
        '  "overlays": [{"source_time":"00:02.000","asset_id":"EXACT_LOCAL_ID","mode":"broll","duration":2.0,"position":"Center","scale":1.0,"opacity":1.0,"reason":"visual proof"}],\n'
        '  "settings": {"layout_mode":"Smart Center","caption_style":"Bold Shorts","caption_position":"Bottom","caption_font":"Arial","caption_font_size":54,"caption_highlight_words":true,"audio_enhancement":"Normal","source_volume":1.0}\n'
        "}\n\n"
        "AVAILABLE_LOCAL_ASSETS\n"
        + json.dumps(assets, indent=2)
    )
