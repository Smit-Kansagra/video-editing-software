"""SFX category -> local file mappings and missing-asset checks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional


class AssetLibrary:
    """Maps SFX categories (e.g. 'Heartbeat') to local audio file paths."""

    DEFAULT_CATEGORIES = [
        "Whoosh", "Impact Hit", "Soft Pop", "Fart", "Fire Burst", "Crack",
        "Record Scratch", "Meme Pop", "Crowd Reaction", "Click", "Swipe",
        "Riser", "Drop", "Bell", "Ding", "Error", "Success", "Boom",
        "Footsteps", "Wind", "Water", "Laugh", "Suspense", "Custom",
        # Legacy mappings remain available to existing edit plans/projects.
        "Suspense Drone", "Heartbeat", "Tension Riser", "Digging SFX",
        "Light Crunch", "Camera Click", "Water Ambience", "Light Splashes",
        "Whoosh SFX", "Soft Wind", "Music Rise", "Low Rumble", "Chime",
    ]

    def __init__(self, mapping_path: Optional[Path] = None) -> None:
        self._mapping_path = mapping_path or (
            Path.home() / ".personal_video_editor" / "sfx_mappings.json"
        )
        self._mappings: dict[str, str] = {}
        self.load()

    # ── Persistence ─────────────────────────────────────────────────────
    def load(self) -> None:
        """Load mappings from disk (missing/corrupt file -> empty mapping)."""
        if not self._mapping_path.exists():
            return
        try:
            data = json.loads(self._mapping_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                self._mappings = {str(k): str(v) for k, v in data.items()}
        except (json.JSONDecodeError, OSError):
            self._mappings = {}

    def save(self) -> None:
        """Persist mappings to disk."""
        self._mapping_path.parent.mkdir(parents=True, exist_ok=True)
        self._mapping_path.write_text(
            json.dumps(self._mappings, indent=2), encoding="utf-8"
        )

    # ── Access ──────────────────────────────────────────────────────────
    def set_mapping(self, category: str, file_path: str | None) -> None:
        """Set (or clear, with None) the file for an SFX category."""
        if file_path:
            self._mappings[category] = file_path
        else:
            self._mappings.pop(category, None)

    def get_mapping(self, category: str) -> Optional[Path]:
        """Return the mapped file path for a category, or None if missing."""
        raw = self._mappings.get(category)
        if not raw:
            return None
        path = Path(raw)
        return path if path.exists() else None

    def mappings(self) -> dict[str, str]:
        """Return a shallow copy of the current mappings."""
        return dict(self._mappings)

    def missing_assets(self, categories: list[str]) -> list[str]:
        """Return categories that have no existing mapped file."""
        missing: list[str] = []
        for cat in categories:
            if self.get_mapping(cat) is None:
                missing.append(cat)
        return missing
