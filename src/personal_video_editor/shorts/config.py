"""Serializable configuration for the dedicated Shorts workspace."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator


class CaptionConfig(BaseModel):
    file_path: str = ""
    style: str = "Bold Shorts"
    font: str = "Arial"
    font_size: int = Field(default=54, ge=12, le=120)
    bold: bool = True
    position: str = "Bottom"
    vertical_offset: int = Field(default=260, ge=80, le=700)
    outline: int = Field(default=4, ge=0, le=12)
    shadow: int = Field(default=2, ge=0, le=10)
    background_box: bool = False
    max_words: int = Field(default=7, ge=1, le=20)
    highlight_words: bool = False


class ShortsOverlay(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    kind: str = "sticker"  # sticker, cta, overlay
    path: str = ""
    start_time: float = Field(default=0.0, ge=0.0)
    duration: float = Field(default=3.0, gt=0.0)
    position: str = "Bottom Right"
    x: int | None = None
    y: int | None = None
    scale: float = Field(default=0.25, gt=0.02, le=2.0)
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    animation: str = "None"
    chroma_key: bool = False
    chroma_similarity: float = Field(default=0.12, ge=0.01, le=1.0)
    chroma_blend: float = Field(default=0.08, ge=0.0, le=1.0)
    audio_enabled: bool = False
    enabled: bool = True


class ShortsSFXEvent(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    category: str = "Whoosh"
    path: str = ""
    start_time: float = Field(default=0.0, ge=0.0)
    volume: float = Field(default=1.0, ge=0.0, le=2.0)
    enabled: bool = True


class ShortsEffect(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    effect_type: str = "Punch Zoom"
    start_time: float = Field(default=0.0, ge=0.0)
    duration: float = Field(default=0.35, gt=0.02, le=5.0)
    intensity: str = "Balanced"
    enabled: bool = True


class ShortsRenderConfig(BaseModel):
    """Complete project-scoped state for a Shorts edit."""

    input_path: str = ""
    output_path: str = ""
    source_duration: float = Field(default=0.0, ge=0.0)
    source_has_audio: bool = True
    start_time: float = Field(default=0.0, ge=0.0)
    end_time: float = Field(default=0.0, ge=0.0)
    resolution: str = "1080x1920"
    fps: int = Field(default=30, ge=15, le=60)
    layout_mode: str = "Fill"
    background: str = "Blur"
    show_safe_area: bool = True

    hook_enabled: bool = True
    hook_duration: float = Field(default=3.0, ge=1.0, le=5.0)
    hook_strength: str = "Balanced"
    auto_visuals: bool = True
    visual_frequency: str = "Medium"
    visual_intensity: str = "Balanced"
    smart_seed: int = 17

    captions: CaptionConfig = Field(default_factory=CaptionConfig)
    voiceover_path: str = ""
    voiceover_start: float = Field(default=0.0, ge=0.0)
    voiceover_volume: float = Field(default=1.0, ge=0.0, le=2.0)
    source_volume: float = Field(default=1.0, ge=0.0, le=2.0)
    ducking_enabled: bool = True
    ducking_reduction_db: float = Field(default=-15.0, ge=-30.0, le=-3.0)
    voiceover_fade_in: float = Field(default=0.15, ge=0.0, le=5.0)
    voiceover_fade_out: float = Field(default=0.25, ge=0.0, le=5.0)

    music_path: str = ""
    music_start: float = Field(default=0.0, ge=0.0)
    music_volume: float = Field(default=0.12, ge=0.0, le=1.0)
    music_loop: bool = True
    music_fade_in: float = Field(default=1.0, ge=0.0, le=10.0)
    music_fade_out: float = Field(default=1.0, ge=0.0, le=10.0)

    overlays: list[ShortsOverlay] = Field(default_factory=list)
    sfx_events: list[ShortsSFXEvent] = Field(default_factory=list)
    effects: list[ShortsEffect] = Field(default_factory=list)
    auto_sfx: bool = True
    sfx_frequency: str = "Medium"
    sfx_intensity: str = "Balanced"
    audio_enhancement: str = "Normal"
    preset: str = "Viral Balanced"

    original_voice_confirmed: bool = False
    source_rights_confirmed: bool = False
    asset_rights_confirmed: bool = False
    creative_decisions_confirmed: bool = False
    reviewed_before_upload: bool = False
    third_party_watermark: bool = False

    @model_validator(mode="after")
    def _valid_trim(self) -> "ShortsRenderConfig":
        if self.end_time and self.start_time >= self.end_time:
            raise ValueError("Trim start must be before trim end.")
        if self.source_duration and self.end_time > self.source_duration + 0.05:
            raise ValueError("Trim end cannot exceed the source duration.")
        return self

    @property
    def output_size(self) -> tuple[int, int]:
        return (720, 1280) if self.resolution == "720x1280" else (1080, 1920)

    @property
    def duration(self) -> float:
        end = self.end_time or self.source_duration
        return max(0.0, end - self.start_time)

    def suggested_output_path(self) -> Path | None:
        if not self.input_path:
            return None
        source = Path(self.input_path)
        return source.with_name(f"{source.stem}_short.mp4")

    def readiness(self) -> tuple[str, int]:
        checks = [
            bool(self.voiceover_path) or self.original_voice_confirmed,
            bool(self.captions.file_path),
            bool(self.effects) or self.hook_enabled or self.auto_visuals,
            self.source_rights_confirmed,
            self.asset_rights_confirmed,
            self.creative_decisions_confirmed,
            not self.third_party_watermark,
            self.reviewed_before_upload,
        ]
        score = sum(checks)
        return ("Strong" if score >= 7 else "Medium" if score >= 4 else "Low", score)
