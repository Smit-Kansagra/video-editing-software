from pydantic import BaseModel, Field
from typing import Literal, Dict, Any, List

class VisualEffect(BaseModel):
    effect_type: str
    parameters: Dict[str, Any] = Field(default_factory=dict)

class AudioEffect(BaseModel):
    effect_type: str
    parameters: Dict[str, Any] = Field(default_factory=dict)

class EditOperation(BaseModel):
    id: str
    enabled: bool = True
    start_ms: int
    end_ms: int
    scene_label: str = ""
    raw_visual_instruction: str = ""
    raw_audio_instruction: str = ""
    visual_effects: List[VisualEffect] = Field(default_factory=list)
    audio_effects: List[AudioEffect] = Field(default_factory=list)
    preserve_segment_duration: bool = False
    inferred_fields: List[str] = Field(default_factory=list)
    status: Literal["valid", "warning", "invalid"] = "valid"
    warning_messages: List[str] = Field(default_factory=list)
