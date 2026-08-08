from pathlib import Path
from PySide6.QtCore import QThread, Signal
from personal_video_editor.ffmpeg.probe import probe_video
from personal_video_editor.models.project import VideoMetadata

class ProbeWorker(QThread):
    """Asynchronous worker QThread to inspect video metadata using FFprobe."""
    finished = Signal(VideoMetadata)
    error = Signal(str)
    
    def __init__(self, video_path: Path) -> None:
        super().__init__()
        self.video_path = video_path
        
    def run(self) -> None:
        try:
            metadata = probe_video(self.video_path)
            self.finished.emit(metadata)
        except Exception as e:
            self.error.emit(str(e))
