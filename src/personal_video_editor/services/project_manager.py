import json
import logging
from pathlib import Path
from typing import Optional
from personal_video_editor.models.project import Project

logger = logging.getLogger(__name__)

class ProjectManager:
    """Manages project JSON persistence, validation, and auto-saves."""
    
    def __init__(self, autosave_dir: Optional[Path] = None) -> None:
        self.autosave_dir = autosave_dir or Path.home() / ".personal_video_editor" / "autosaves"
        self.autosave_dir.mkdir(parents=True, exist_ok=True)
        self.current_project_path: Optional[Path] = None
        self._current_project: Project = Project()

    @property
    def project(self) -> Project:
        return self._current_project

    def new_project(self) -> None:
        """Reset state to a clean project."""
        self._current_project = Project()
        self.current_project_path = None
        
    def load_project(self, file_path: Path) -> Project:
        """Load a project file, validate schema, and return it."""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                
            project = Project.model_validate(data)
            self._current_project = project
            self.current_project_path = file_path
            return project
        except Exception as e:
            logger.error(f"Failed to load project: {e}")
            raise ValueError(f"Invalid project file: {str(e)}")

    def save_project(self, file_path: Optional[Path] = None) -> None:
        """Save current project. If file_path is omitted, uses the last known path."""
        target_path = file_path or self.current_project_path
        if not target_path:
            raise ValueError("No file path specified for saving project.")
            
        try:
            # Create parent dirs if necessary
            target_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Dump validated JSON
            project_json = self._current_project.model_dump_json(indent=2)
            with open(target_path, "w", encoding="utf-8") as f:
                f.write(project_json)
                
            self.current_project_path = target_path
            
            # Clean corresponding autosave file since we saved successfully
            self.clear_autosave()
        except Exception as e:
            logger.error(f"Failed to save project: {e}")
            raise IOError(f"Could not save project: {str(e)}")

    def autosave(self) -> None:
        """Write current project model to fallback autosave path."""
        try:
            autosave_file = self.autosave_dir / "autosave_project.json"
            project_json = self._current_project.model_dump_json(indent=2)
            with open(autosave_file, "w", encoding="utf-8") as f:
                f.write(project_json)
        except Exception as e:
            logger.error(f"Autosave failed: {e}")

    def load_autosave(self) -> Optional[Project]:
        """Attempt to restore the last autosave file if present."""
        autosave_file = self.autosave_dir / "autosave_project.json"
        if autosave_file.exists():
            try:
                project = self.load_project(autosave_file)
                # Keep current path as None since it was autosaved
                self.current_project_path = None
                return project
            except Exception:
                logger.warning("Corrupted autosave file, deleting.")
                autosave_file.unlink(missing_ok=True)
        return None

    def clear_autosave(self) -> None:
        """Delete autosave cache files."""
        autosave_file = self.autosave_dir / "autosave_project.json"
        autosave_file.unlink(missing_ok=True)
