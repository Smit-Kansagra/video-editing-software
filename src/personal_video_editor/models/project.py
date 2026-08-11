from pydantic import BaseModel, Field, model_validator
from typing import Dict, List, Optional
from personal_video_editor.models.edit_operation import EditOperation
from personal_video_editor.models.timeline import Timeline
from personal_video_editor.shorts.config import ShortsRenderConfig

class VideoMetadata(BaseModel):
    duration_ms: int = 0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    size_bytes: int = 0
    format_name: str = ""
    codec_name: str = ""
    has_audio: bool = False

class ExportSettings(BaseModel):
    preset: str = "1080p"
    resolution: str = "Source"  # Source, 1080p, 720p
    fps: str = "Match Source"
    crf: int = 23
    audio_bitrate: str = "192k"
    hardware_acceleration: bool = False

class ProjectSettings(BaseModel):
    proxy_enabled: bool = False
    proxy_quality: str = "720p"
    duration_preservation_strategy: str = "remap"  # remap, adjacent
    cache_dir: str = ".cache"
    theme: str = "dark"

class Project(BaseModel):
    schema_version: int = 1
    source_video_path: Optional[str] = None
    video_metadata: VideoMetadata = Field(default_factory=VideoMetadata)
    # Legacy flat view (kept for backward compatibility + existing tests).
    operations: List[EditOperation] = Field(default_factory=list)
    # Canonical multi-track view. Auto-derived from `operations` when empty so
    # old single-track projects load as Track 1 VIDEO (plus TEXT/AUDIO splits).
    timeline: Timeline = Field(default_factory=Timeline)
    sfx_mappings: Dict[str, str] = Field(default_factory=dict)
    export_settings: ExportSettings = Field(default_factory=ExportSettings)
    settings: ProjectSettings = Field(default_factory=ProjectSettings)
    shorts_config: ShortsRenderConfig = Field(default_factory=ShortsRenderConfig)

    @model_validator(mode="after")
    def _backfill_timeline(self) -> "Project":
        from personal_video_editor.services.timeline_migration import (
            migrate_operations_to_timeline,
        )

        if not self.timeline.tracks and self.operations:
            self.timeline = migrate_operations_to_timeline(
                self.operations, self.video_metadata.duration_ms
            )
        return self
