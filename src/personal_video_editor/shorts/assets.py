"""Managed, reusable Shorts assets without deleting user originals."""

from __future__ import annotations

import json
import shutil
from pathlib import Path


ASSET_CATEGORIES = (
    "Subscribe CTA",
    "Stickers",
    "B-Roll",
    "SFX",
    "Music",
    "Fonts",
    "Other Overlays",
)


class ShortsAssetManager:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or Path.home() / ".personal_video_editor" / "shorts_assets"
        self.manifest_path = self.root / "library.json"
        self._assets: dict[str, list[str]] = {category: [] for category in ASSET_CATEGORIES}
        self.load()

    def load(self) -> None:
        if not self.manifest_path.exists():
            return
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            for category in ASSET_CATEGORIES:
                self._assets[category] = [str(item) for item in data.get(category, [])]
        except (OSError, json.JSONDecodeError, TypeError):
            self._assets = {category: [] for category in ASSET_CATEGORIES}

    def save(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.manifest_path.write_text(json.dumps(self._assets, indent=2), encoding="utf-8")

    def category_dir(self, category: str) -> Path:
        if category not in ASSET_CATEGORIES:
            raise ValueError(f"Unknown Shorts asset category: {category}")
        target = self.root / category.lower().replace(" ", "_")
        target.mkdir(parents=True, exist_ok=True)
        return target

    def add_asset(self, category: str, source: Path) -> Path:
        """Copy an external asset into managed storage using a collision-safe name."""
        if not source.is_file():
            raise FileNotFoundError(f"Asset does not exist: {source}")
        directory = self.category_dir(category)
        safe_stem = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in source.stem).strip("_") or "asset"
        target = directory / f"{safe_stem}{source.suffix.lower()}"
        counter = 2
        while target.exists():
            target = directory / f"{safe_stem}_{counter}{source.suffix.lower()}"
            counter += 1
        shutil.copy2(source, target)
        self._assets[category].append(str(target))
        self.save()
        return target

    def remove_from_library(self, category: str, path: Path) -> None:
        """Forget an asset; never delete the file itself."""
        self._assets.setdefault(category, [])
        self._assets[category] = [item for item in self._assets[category] if Path(item) != path]
        self.save()

    def assets(self, category: str) -> list[Path]:
        return [Path(item) for item in self._assets.get(category, []) if Path(item).exists()]
