"""Build the allow-listed local asset catalog supplied to an edit director."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from pydantic import BaseModel

from personal_video_editor.services.asset_library import AssetLibrary
from personal_video_editor.shorts.assets import ShortsAssetManager
from personal_video_editor.shorts.config import ShortsRenderConfig


class LocalAsset(BaseModel):
    """An existing local asset that a pasted plan is allowed to reference."""

    asset_id: str
    kind: str
    name: str
    path: str
    chroma_key: bool = False

    def public_dict(self) -> dict[str, str | bool]:
        return {
            "asset_id": self.asset_id,
            "kind": self.kind,
            "name": self.name,
            "chroma_key": self.chroma_key,
        }


def _asset_id(kind: str, name: str, path: Path) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:32] or "asset"
    digest = hashlib.sha256(str(path.resolve()).encode("utf-8")).hexdigest()[:8]
    return f"{kind}_{slug}_{digest}"


def local_asset(kind: str, name: str, path: Path, *, chroma_key: bool = False) -> LocalAsset:
    """Create an allow-listed asset record for a known existing local file."""

    if not path.is_file():
        raise FileNotFoundError(f"Asset does not exist: {path}")
    return LocalAsset(
        asset_id=_asset_id(kind, name, path),
        kind=kind,
        name=name,
        path=str(path),
        chroma_key=chroma_key,
    )


def build_asset_catalog(
    manager: ShortsAssetManager,
    sfx_library: AssetLibrary,
    config: ShortsRenderConfig | None = None,
) -> list[LocalAsset]:
    """Return real, existing assets with stable IDs; never invent paths."""
    assets: list[LocalAsset] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, name: str, path: Path, chroma_key: bool = False) -> None:
        key = (kind, str(path.resolve()).casefold())
        if not path.is_file() or key in seen:
            return
        seen.add(key)
        assets.append(local_asset(kind, name, path, chroma_key=chroma_key))

    for category, kind in (
        ("Stickers", "sticker"),
        ("Subscribe CTA", "cta"),
        ("B-Roll", "broll"),
        ("Other Overlays", "sticker"),
    ):
        for path in manager.assets(category):
            video = path.suffix.lower() in {".mp4", ".mov", ".webm"}
            add(kind, path.stem.replace("_", " "), path, chroma_key=(kind == "cta" and video))

    for category, raw_path in sorted(sfx_library.mappings().items()):
        add("sfx", category, Path(raw_path))

    if config is not None:
        for overlay in config.overlays:
            if overlay.path:
                kind = overlay.kind if overlay.kind in {"cta", "broll"} else "sticker"
                add(kind, Path(overlay.path).stem, Path(overlay.path), overlay.chroma_key)

    return sorted(assets, key=lambda item: (item.kind, item.name.casefold(), item.asset_id))
