from pydantic import BaseModel, Field
from typing import Dict, List, Optional
from personal_video_editor.models.edit_operation import EditOperation

class VideoMetadata(BaseModel):
    duration_ms: int = 0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    size_bytes: int = 0
    format_name: str = ""
    codec_name: str = ""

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
    operations: List[EditOperation] = Field(default_factory=list)
    sfx_mappings: Dict[str, str] = Field(default_factory=dict)
    export_settings: ExportSettings = Field(default_factory=ExportSettings)
    settings: ProjectSettings = Field(default_factory=ProjectSettings)
