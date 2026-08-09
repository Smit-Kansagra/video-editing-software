import shutil
import subprocess
from pathlib import Path
from typing import Optional, Tuple

def check_executable(path: str) -> bool:
    """Check if an executable runs and returns version info."""
    try:
        result = subprocess.run(
            [path, "-version"], capture_output=True, text=True, check=True,
            encoding="utf-8", errors="replace",
        )
        return "version" in result.stdout.lower()
    except (subprocess.CalledProcessError, FileNotFoundError, PermissionError):
        return False

def find_ffmpeg_binaries() -> Tuple[Optional[Path], Optional[Path]]:
    """
    Search for ffmpeg and ffprobe in system PATH and common install locations.
    Returns (ffmpeg_path, ffprobe_path).
    """
    # 1. Try system PATH
    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    
    # 2. Try common Windows paths if not found
    if not ffmpeg_path:
        common_windows_paths = [
            r"C:\Program Files\FFmpeg\bin\ffmpeg.exe",
            r"C:\Program Files (x86)\FFmpeg\bin\ffmpeg.exe",
            r"C:\ffmpeg\bin\ffmpeg.exe",
            r"C:\ProgramData\chocolatey\bin\ffmpeg.exe",
            r"C:\msys64\mingw64\bin\ffmpeg.exe",
        ]
        for p in common_windows_paths:
            if Path(p).exists():
                ffmpeg_path = p
                break
                
    if not ffprobe_path:
        common_windows_paths_ffprobe = [
            r"C:\Program Files\FFmpeg\bin\ffprobe.exe",
            r"C:\Program Files (x86)\FFmpeg\bin\ffprobe.exe",
            r"C:\ffmpeg\bin\ffprobe.exe",
            r"C:\ProgramData\chocolatey\bin\ffprobe.exe",
            r"C:\msys64\mingw64\bin\ffprobe.exe",
        ]
        for p in common_windows_paths_ffprobe:
            if Path(p).exists():
                ffprobe_path = p
                break

    # Convert to Path objects and check validity
    ret_ffmpeg = Path(ffmpeg_path) if ffmpeg_path and check_executable(ffmpeg_path) else None
    ret_ffprobe = Path(ffprobe_path) if ffprobe_path and check_executable(ffprobe_path) else None
    
    return ret_ffmpeg, ret_ffprobe
