"""Safe command construction for the local HyperFrames CLI integration."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import shutil


HYPERFRAMES_TEMPLATES = (
    "blank",
    "warm-grain",
    "play-mode",
    "swiss-grid",
    "vignelli",
    "decision-tree",
    "kinetic-type",
    "product-promo",
    "nyt-graph",
)
HYPERFRAMES_QUALITIES = ("draft", "standard", "high")
HYPERFRAMES_FORMATS = ("mp4", "webm")
HYPERFRAMES_FPS = (24, 30, 60)


@dataclass(frozen=True)
class HyperFramesEnvironment:
    """Resolved executables required by ``npx hyperframes``."""

    node: str | None
    npx: str | None

    @property
    def available(self) -> bool:
        return self.node is not None and self.npx is not None


def detect_environment() -> HyperFramesEnvironment:
    """Find Node and npx without invoking a shell."""

    return HyperFramesEnvironment(
        node=shutil.which("node.exe") or shutil.which("node"),
        npx=shutil.which("npx.cmd") or shutil.which("npx.exe") or shutil.which("npx"),
    )


def process_command(
    environment: HyperFramesEnvironment, arguments: list[str]
) -> tuple[str, list[str]]:
    """Resolve a QProcess-safe npx invocation, including Windows ``.cmd`` installs."""

    if not environment.available or environment.npx is None:
        raise RuntimeError("Node.js 22+ and npx are required for HyperFrames.")
    npx_path = Path(environment.npx)
    if npx_path.suffix.lower() in {".cmd", ".bat"} and environment.node:
        npx_cli = npx_path.parent / "node_modules" / "npm" / "bin" / "npx-cli.js"
        if npx_cli.is_file():
            return environment.node, [str(npx_cli), "--yes", *arguments]
    return environment.npx, ["--yes", *arguments]


def node_major(version_output: str) -> int | None:
    """Extract the major number from output such as ``v24.1.0``."""

    match = re.search(r"(?:^|\s)v?(\d+)(?:\.|$)", version_output.strip())
    return int(match.group(1)) if match else None


def validate_project(project_dir: Path) -> list[str]:
    """Return user-facing problems for a selected composition directory."""

    problems: list[str] = []
    if not project_dir.is_dir():
        return ["Choose an existing HyperFrames project folder."]
    index = project_dir / "index.html"
    if not index.is_file():
        problems.append("The folder does not contain index.html.")
        return problems
    try:
        source = index.read_text(encoding="utf-8")
    except OSError as exc:
        problems.append(f"Could not read index.html: {exc}")
        return problems
    if "data-composition-id" not in source:
        problems.append("index.html does not declare a data-composition-id.")
    return problems


def init_args(target_dir: Path, template: str) -> list[str]:
    if template not in HYPERFRAMES_TEMPLATES:
        raise ValueError(f"Unsupported HyperFrames template: {template}")
    return [
        "hyperframes",
        "init",
        str(target_dir),
        "--example",
        template,
        "--non-interactive",
    ]


def lint_args() -> list[str]:
    return ["hyperframes", "lint"]


def doctor_args() -> list[str]:
    return ["hyperframes", "doctor"]


def inspect_args() -> list[str]:
    return ["hyperframes", "inspect"]


def preview_args(port: int) -> list[str]:
    if not 1 <= port <= 65535:
        raise ValueError("Preview port must be between 1 and 65535.")
    return ["hyperframes", "preview", "--port", str(port)]


def render_args(
    output: Path,
    *,
    quality: str = "standard",
    fps: int = 30,
    output_format: str = "mp4",
) -> list[str]:
    if quality not in HYPERFRAMES_QUALITIES:
        raise ValueError(f"Unsupported HyperFrames quality: {quality}")
    if fps not in HYPERFRAMES_FPS:
        raise ValueError(f"Unsupported HyperFrames frame rate: {fps}")
    if output_format not in HYPERFRAMES_FORMATS:
        raise ValueError(f"Unsupported HyperFrames format: {output_format}")
    return [
        "hyperframes",
        "render",
        "--output",
        str(output),
        "--quality",
        quality,
        "--fps",
        str(fps),
        "--format",
        output_format,
        "--strict",
    ]


def default_render_path(project_dir: Path, output_format: str = "mp4") -> Path:
    if output_format not in HYPERFRAMES_FORMATS:
        raise ValueError(f"Unsupported HyperFrames format: {output_format}")
    return project_dir / "renders" / f"{project_dir.name}.{output_format}"


def studio_url(project_dir: Path, port: int) -> str:
    """Return the Studio URL prescribed by the HyperFrames CLI."""

    return f"http://localhost:{port}/#project/{project_dir.name}"
