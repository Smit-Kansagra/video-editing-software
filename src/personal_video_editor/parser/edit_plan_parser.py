"""Full text -> EditOperation[] pipeline.

Splits an edit plan into whitespace-separated blocks, each block containing an
optional timestamp line followed by a visual instruction and an audio
instruction, and produces validated EditOperation model instances.
"""

from __future__ import annotations

from typing import Sequence

from personal_video_editor.models.edit_operation import (
    AudioEffect,
    EditOperation,
    VisualEffect,
)
from personal_video_editor.parser.instruction_parser import (
    parse_instruction_pair,
    parse_visual_instruction,
)
from personal_video_editor.parser.timestamp_parser import parse_timestamp_line
from personal_video_editor.utils.time_utils import format_ms


def split_blocks(text: str) -> list[list[str]]:
    """Split raw text into blocks separated by blank lines."""
    lines = [line.strip() for line in (text or "").splitlines()]
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if not line:
            if current:
                blocks.append(current)
                current = []
        else:
            current.append(line)
    if current:
        blocks.append(current)
    return blocks


def parse_block(block: Sequence[str], index: int) -> EditOperation:
    """Parse a single block (list of non-empty lines) into an EditOperation."""
    if not block:
        return EditOperation(id=f"op_{index}")

    timestamp_line = block[0]
    visual_line = block[1] if len(block) > 1 else ""
    audio_line = block[2] if len(block) > 2 else ""

    # Try the timestamp line as a time range; if it isn't one, treat it as a
    # scene label and look for a timestamp on a following line.
    tr = parse_timestamp_line(timestamp_line)
    if tr.start_ms is None:
        visual_line = timestamp_line
        audio_line = block[1] if len(block) > 1 else ""
        tr = parse_timestamp_line(block[2] if len(block) > 2 else "")
        scene_override = block[0]
    else:
        scene_override = None

    parsed = parse_instruction_pair(visual_line, audio_line, index)

    start_ms = tr.start_ms
    end_ms = tr.end_ms
    inferred_fields = []
    warning_messages = []
    status = "valid"

    if tr.inferred:
        inferred_fields.append("endMs")
        warning_messages.append(
            "Inferred end time: +2.0s duration (Verify end point)"
        )
        status = "warning"

    if start_ms is None:
        inferred_fields.append("startMs")
        warning_messages.append("Missing start timestamp")
        status = "invalid"
    if end_ms is None:
        inferred_fields.append("endMs")
        warning_messages.append("Missing end timestamp")
        status = "invalid"

    if scene_override is not None and not parsed.scene_label:
        parsed.scene_label = scene_override

    visual_effects = [
        VisualEffect(effect_type=e) for e in parsed.visual_effects
    ]
    if parsed.speed:
        import re as _re

        factor_match = _re.search(r"(\d+\.?\d*)", parsed.speed)
        if factor_match:
            factor = float(factor_match.group(1))
            speed_effect = next(
                (e for e in parsed.visual_effects if e in ("Speed Ramp", "Speed Up", "Slow Motion")),
                None,
            )
            if speed_effect is None:
                visual_effects.append(
                    VisualEffect(effect_type="Speed Ramp", parameters={"factor": factor})
                )
            else:
                for ve in visual_effects:
                    if ve.effect_type == speed_effect:
                        ve.parameters["factor"] = factor
                        break
    if parsed.hold:
        import re as _re

        hold_seconds = _re.search(r"(\d+\.?\d*)", parsed.hold)
        if hold_seconds:
            visual_effects.append(
                VisualEffect(effect_type="Hold Frame", parameters={"seconds": float(hold_seconds.group(1))})
            )
    audio_effects = [AudioEffect(effect_type=e) for e in parsed.audio_effects]

    return EditOperation(
        id=f"op_{index}",
        start_ms=start_ms if start_ms is not None else 0,
        end_ms=end_ms if end_ms is not None else 0,
        scene_label=parsed.scene_label,
        raw_visual_instruction=visual_line,
        raw_audio_instruction=audio_line,
        visual_effects=visual_effects,
        audio_effects=audio_effects,
        preserve_segment_duration=parsed.preserve_duration,
        inferred_fields=inferred_fields,
        status=status,
        warning_messages=warning_messages,
    )


def parse_edit_plan(text: str) -> list[EditOperation]:
    """Parse an entire edit plan into a list of EditOperation instances."""
    blocks = split_blocks(text)
    return [parse_block(block, idx) for idx, block in enumerate(blocks) if block]


def to_card_dict(op: EditOperation) -> dict:
    """Convert an EditOperation model into the dict shape the UI cards expect."""
    _, speed, hold, _ = parse_visual_instruction(op.raw_visual_instruction)
    return {
        "id": op.id,
        "enabled": op.enabled,
        "start": format_ms(op.start_ms),
        "end": format_ms(op.end_ms),
        "scene_label": op.scene_label,
        "raw_visual": op.raw_visual_instruction,
        "raw_audio": op.raw_audio_instruction,
        "visual_effects": [v.effect_type for v in op.visual_effects],
        "audio_effects": [a.effect_type for a in op.audio_effects],
        "preserve_duration": op.preserve_segment_duration,
        "speed": speed,
        "hold": hold,
        "inferred_fields": op.inferred_fields,
        "status": op.status,
        "warning_messages": op.warning_messages,
    }
