"""Deterministic import of edit instructions copied from a web LLM."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from personal_video_editor.shorts.asset_catalog import LocalAsset
from personal_video_editor.shorts.config import ShortsOverlay, ShortsRenderConfig, ShortsSFXEvent


POSITIONS = {
    "top left": "Top Left",
    "top center": "Top Center",
    "top right": "Top Right",
    "center": "Center",
    "bottom left": "Bottom Left",
    "bottom center": "Bottom Center",
    "bottom right": "Bottom Right",
}


class PastedPlanError(ValueError):
    """Raised when pasted instructions cannot be safely converted to events."""


@dataclass(frozen=True)
class ImportedPlanCounts:
    sfx: int = 0
    stickers: int = 0
    green_screen: int = 0

    @property
    def total(self) -> int:
        return self.sfx + self.stickers + self.green_screen


def parse_timestamp(value: str) -> float:
    """Parse seconds, MM:SS, or HH:MM:SS into seconds."""
    raw = value.strip().lower().removesuffix("s").strip()
    try:
        parts = [float(part.strip()) for part in raw.split(":")]
    except ValueError as exc:
        raise PastedPlanError(f"invalid timestamp '{value}'") from exc
    if not 1 <= len(parts) <= 3 or any(part < 0 for part in parts):
        raise PastedPlanError(f"invalid timestamp '{value}'")
    if len(parts) == 1:
        seconds = parts[0]
    elif len(parts) == 2:
        seconds = parts[0] * 60 + parts[1]
    else:
        seconds = parts[0] * 3600 + parts[1] * 60 + parts[2]
    return round(seconds, 3)


def _parse_duration(value: str) -> float:
    duration = parse_timestamp(value)
    if duration <= 0:
        raise PastedPlanError("duration must be greater than zero")
    return duration


def _parse_volume(value: str) -> float:
    raw = value.strip().lower()
    percent = raw.endswith("%")
    raw = raw.removesuffix("%").strip()
    try:
        volume = float(raw)
    except ValueError as exc:
        raise PastedPlanError(f"invalid volume '{value}'") from exc
    if percent or volume > 2:
        volume /= 100.0
    if not 0 <= volume <= 2:
        raise PastedPlanError("volume must be between 0% and 200%")
    return volume


def _normalise(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def _resolve_asset(name: str, kind: str, catalog: Iterable[LocalAsset]) -> LocalAsset:
    candidates = [asset for asset in catalog if asset.kind == kind and Path(asset.path).is_file()]
    wanted = _normalise(name)
    exact = [
        asset for asset in candidates
        if wanted in {_normalise(asset.name), _normalise(Path(asset.path).name), _normalise(Path(asset.path).stem)}
    ]
    if len(exact) == 1:
        return exact[0]
    partial = [
        asset for asset in candidates
        if wanted and (wanted in _normalise(asset.name) or wanted in _normalise(Path(asset.path).stem))
    ]
    if len(partial) == 1:
        return partial[0]
    available = ", ".join(asset.name for asset in candidates) or "none"
    if len(exact) > 1 or len(partial) > 1:
        raise PastedPlanError(f"asset '{name}' is ambiguous; use its complete filename")
    raise PastedPlanError(f"asset '{name}' is unavailable (available: {available})")


def _event_lines(text: str, expected: int, section: str) -> list[tuple[int, list[str]]]:
    result: list[tuple[int, list[str]]] = []
    for line_number, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        fields = [field.strip() for field in line.split("|")]
        if len(fields) < expected:
            raise PastedPlanError(
                f"{section} line {line_number}: expected {expected} pipe-separated values, got {len(fields)}"
            )
        if len(fields) > expected:
            fields = fields[: expected - 1] + [" | ".join(fields[expected - 1 :])]
        result.append((line_number, fields))
    return result


def _validate_time(start: float, duration: float, config: ShortsRenderConfig) -> None:
    video_duration = config.duration
    if video_duration and start > video_duration:
        raise PastedPlanError("timestamp is beyond the selected video duration")
    if video_duration and start + duration > video_duration + 0.05:
        raise PastedPlanError("event ends beyond the selected video duration")


def _parse_position(value: str) -> tuple[str, int | None, int | None]:
    named = POSITIONS.get(_normalise(value))
    if named:
        return named, None, None
    coordinates = re.fullmatch(
        r"\s*(?:x\s*=\s*)?(-?\d+)\s*,\s*(?:y\s*=\s*)?(-?\d+)\s*", value, re.IGNORECASE
    )
    if coordinates:
        x, y = int(coordinates.group(1)), int(coordinates.group(2))
        if x < 0 or y < 0:
            raise PastedPlanError("x and y coordinates cannot be negative")
        return "Center", x, y
    raise PastedPlanError(
        f"invalid position '{value}'; use Top Left, Top Center, Top Right, Center, "
        "Bottom Left, Bottom Center, Bottom Right, or x=120,y=350"
    )


def _validate_coordinates(x: int | None, y: int | None, config: ShortsRenderConfig) -> None:
    width, height = config.output_size
    if x is not None and x >= width:
        raise PastedPlanError(f"x coordinate must be less than the output width ({width})")
    if y is not None and y >= height:
        raise PastedPlanError(f"y coordinate must be less than the output height ({height})")


def _resolve_green_screen_asset(name: str, catalog: Iterable[LocalAsset]) -> LocalAsset:
    videos = [
        asset for asset in catalog
        if asset.kind in {"cta", "sticker"} and Path(asset.path).suffix.lower() in {".mp4", ".mov", ".webm"}
    ]
    # Resolve against a temporary CTA-only view so both managed CTA and other
    # managed overlay videos can be selected without allowing still images.
    selectable = [asset.model_copy(update={"kind": "cta"}) for asset in videos]
    return _resolve_asset(name, "cta", selectable)


def import_pasted_plan(
    config: ShortsRenderConfig,
    sfx_text: str,
    sticker_text: str,
    green_screen_text: str,
    catalog: Iterable[LocalAsset],
) -> tuple[ShortsRenderConfig, ImportedPlanCounts]:
    """Append validated pasted-plan events and return an updated configuration."""
    catalog = list(catalog)
    sfx_events: list[ShortsSFXEvent] = []
    overlays: list[ShortsOverlay] = []

    for line, fields in _event_lines(sfx_text, 4, "SFX"):
        try:
            start = parse_timestamp(fields[0])
            asset = _resolve_asset(fields[1], "sfx", catalog)
            volume = _parse_volume(fields[2])
            _validate_time(start, 0.0, config)
            sfx_events.append(ShortsSFXEvent(
                category=asset.name,
                path=asset.path,
                start_time=start,
                volume=volume,
                reason=f"Pasted ChatGPT plan: {fields[3] or 'suggested sound effect'}",
            ))
        except PastedPlanError as exc:
            raise PastedPlanError(f"SFX line {line}: {exc}") from exc

    sticker_count = 0
    for line, fields in _event_lines(sticker_text, 5, "Sticker"):
        try:
            start = parse_timestamp(fields[0])
            asset = _resolve_asset(fields[1], "sticker", catalog)
            position, x, y = _parse_position(fields[2])
            _validate_coordinates(x, y, config)
            duration = _parse_duration(fields[3])
            _validate_time(start, duration, config)
            overlays.append(ShortsOverlay(
                kind="sticker",
                path=asset.path,
                start_time=start,
                duration=duration,
                position=position,
                x=x,
                y=y,
                reason=f"Pasted ChatGPT plan: {fields[4] or 'suggested sticker'}",
            ))
            sticker_count += 1
        except PastedPlanError as exc:
            raise PastedPlanError(f"Sticker line {line}: {exc}") from exc

    green_count = 0
    for line, fields in _event_lines(green_screen_text, 5, "Green screen"):
        try:
            start = parse_timestamp(fields[0])
            asset = _resolve_green_screen_asset(fields[1], catalog)
            position, x, y = _parse_position(fields[2])
            _validate_coordinates(x, y, config)
            duration = _parse_duration(fields[3])
            _validate_time(start, duration, config)
            overlays.append(ShortsOverlay(
                kind="cta",
                path=asset.path,
                start_time=start,
                duration=duration,
                position=position,
                x=x,
                y=y,
                scale=0.38,
                chroma_key=True,
                reason=f"Pasted ChatGPT plan: {fields[4] or 'suggested green-screen overlay'}",
            ))
            green_count += 1
        except PastedPlanError as exc:
            raise PastedPlanError(f"Green screen line {line}: {exc}") from exc

    updated = config.model_copy(deep=True)
    updated.sfx_events.extend(sfx_events)
    updated.overlays.extend(overlays)
    updated.pasted_sfx_prompt = sfx_text
    updated.pasted_sticker_prompt = sticker_text
    updated.pasted_green_screen_prompt = green_screen_text
    return updated, ImportedPlanCounts(len(sfx_events), sticker_count, green_count)


def chatgpt_plan_template(catalog: Iterable[LocalAsset]) -> str:
    """Build the web-ChatGPT prompt using only assets that exist locally."""
    catalog = list(catalog)
    sfx = ", ".join(asset.name for asset in catalog if asset.kind == "sfx") or "NONE AVAILABLE"
    stickers = ", ".join(asset.name for asset in catalog if asset.kind == "sticker") or "NONE AVAILABLE"
    green_screen = ", ".join(
        asset.name for asset in catalog
        if asset.kind in {"cta", "sticker"} and Path(asset.path).suffix.lower() in {".mp4", ".mov", ".webm"}
    ) or "NONE AVAILABLE"
    return (
        "Analyze my video and return only pipe-separated event lines using the formats below. "
        "Use only the listed local asset names. Times are relative to the start of the exported video.\n\n"
        "SFX (timestamp | asset name | volume% | reason):\n"
        "00:02.50 | Impact Hit | 75% | punchline lands\n\n"
        "STICKERS (timestamp | asset name | position or x,y | duration seconds | reason):\n"
        "00:04.00 | surprised sticker | Top Right | 2.5 | reaction\n\n"
        "GREEN SCREEN (timestamp | asset name | position or x,y | duration seconds | reason):\n"
        "00:08.00 | subscribe cta | Bottom Center | 3.0 | call to action\n\n"
        f"AVAILABLE SFX: {sfx}\n"
        f"AVAILABLE STICKERS: {stickers}\n"
        f"AVAILABLE GREEN-SCREEN VIDEOS: {green_screen}\n"
        "Allowed positions: Top Left, Top Center, Top Right, Center, Bottom Left, Bottom Center, Bottom Right. "
        "For exact pixels use x=120,y=350. Do not invent assets."
    )
