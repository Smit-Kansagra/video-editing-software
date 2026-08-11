import json
import subprocess
from pathlib import Path
from personal_video_editor.ffmpeg.discovery import find_ffmpeg_binaries
from personal_video_editor.models.project import VideoMetadata

def probe_video(video_path: Path) -> VideoMetadata:
    """
    Run ffprobe to extract video metadata and return as a VideoMetadata object.
    Raises Exception if ffprobe is not found or fails.
    """
    _, ffprobe_path = find_ffmpeg_binaries()
    if not ffprobe_path:
        raise FileNotFoundError("ffprobe executable could not be found. Please install FFmpeg.")
        
    cmd = [
        str(ffprobe_path),
        "-v", "error",
        "-show_format",
        "-show_streams",
        "-of", "json",
        str(video_path)
    ]
    
    result = subprocess.run(
        cmd, capture_output=True, text=True, check=True, encoding="utf-8", errors="replace"
    )
    data = json.loads(result.stdout)
    
    metadata = VideoMetadata()
    metadata.size_bytes = video_path.stat().st_size
    
    # 1. Parse format info
    fmt = data.get("format", {})
    metadata.format_name = fmt.get("format_long_name", fmt.get("format_name", "unknown"))
    
    # 2. Parse streams info
    for stream in data.get("streams", []):
        codec_type = stream.get("codec_type")
        if codec_type == "video":
            metadata.codec_name = stream.get("codec_name", "unknown")
            metadata.width = int(stream.get("width", 0))
            metadata.height = int(stream.get("height", 0))
            
            # FPS parser (can be in form "30000/1001" or "30")
            fps_str = stream.get("r_frame_rate", "0/0")
            if "/" in fps_str:
                try:
                    num, den = map(float, fps_str.split("/"))
                    if den != 0:
                        metadata.fps = round(num / den, 3)
                except ValueError:
                    pass
            else:
                try:
                    metadata.fps = float(fps_str)
                except ValueError:
                    pass
            
            # Duration parser (in seconds)
            duration_s = stream.get("duration", fmt.get("duration"))
            if duration_s:
                try:
                    metadata.duration_ms = int(float(duration_s) * 1000)
                except ValueError:
                    pass
                    
        elif codec_type == "audio" and not metadata.duration_ms:
            metadata.has_audio = True
            # If video stream doesn't specify duration, fallback to audio stream
            duration_s = stream.get("duration")
            if duration_s:
                try:
                    metadata.duration_ms = int(float(duration_s) * 1000)
                except ValueError:
                    pass
        elif codec_type == "audio":
            metadata.has_audio = True
                    
    # Final fallback for duration from format
    if not metadata.duration_ms and fmt.get("duration"):
        try:
            metadata.duration_ms = int(float(fmt["duration"]) * 1000)
        except ValueError:
            pass
            
    return metadata
