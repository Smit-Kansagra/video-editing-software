import sys
from PySide6.QtWidgets import QApplication
from personal_video_editor.ui.main_window import MainWindow
from personal_video_editor.ui.styles import get_dark_stylesheet

def run_app() -> int:
    """Initialize and run the PySide6 application."""
    app = QApplication(sys.argv)
    app.setApplicationName("Cutline")
    app.setOrganizationName("PersonalVideoEditor")
    app.setStyle("Fusion")
    
    # Apply global stylesheet
    app.setStyleSheet(get_dark_stylesheet())
    
    window = MainWindow()
    window.show()
    
    return app.exec()
