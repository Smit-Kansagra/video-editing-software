"""Dark theme QSS stylesheet for the Personal AI Video Editor."""

# Color constants
BG_DARKEST = "#0D1117"
BG_DARK = "#161B22"
BG_MEDIUM = "#1C2333"
BG_CARD = "#21262D"
ACCENT_BLUE = "#58A6FF"
ACCENT_GREEN = "#3FB950"
ACCENT_ORANGE = "#D29922"
ACCENT_RED = "#F85149"
ACCENT_PURPLE = "#BC8CFF"
TEXT_PRIMARY = "#E6EDF3"
TEXT_SECONDARY = "#8B949E"
TEXT_MUTED = "#484F58"
BORDER = "#30363D"
BORDER_HOVER = "#58A6FF"

def get_dark_stylesheet() -> str:
    """Return the complete dark theme QSS stylesheet."""
    return f"""
    /* Main Window and global settings */
    QMainWindow {{
        background-color: {BG_DARKEST};
    }}
    
    QWidget {{
        background-color: transparent;
        color: {TEXT_PRIMARY};
    }}
    
    /* Dialogs / general windows */
    QDialog, QMessageBox {{
        background-color: {BG_DARK};
    }}

    /* Tooltip */
    QToolTip {{
        background-color: {BG_DARK};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER};
        border-radius: 4px;
        padding: 5px;
    }}
    
    /* Scroll Areas */
    QScrollArea {{
        background-color: {BG_DARK};
        border: 1px solid {BORDER};
        border-radius: 4px;
    }}
    
    QScrollArea > QWidget > QWidget {{
        background-color: transparent;
    }}
    
    /* QFrame */
    QFrame {{
        border: none;
    }}
    
    QFrame#panelFrame {{
        background-color: {BG_DARK};
        border: 1px solid {BORDER};
        border-radius: 6px;
    }}

    QFrame#cardFrame {{
        background-color: {BG_CARD};
        border: 1px solid {BORDER};
        border-radius: 6px;
        margin: 4px;
        padding: 8px;
    }}
    
    QFrame#cardFrame:hover {{
        border: 1px solid {BORDER_HOVER};
    }}

    QFrame#videoDisplayFrame {{
        background-color: {BG_DARKEST};
        border: 2px dashed {BORDER};
        border-radius: 8px;
    }}
    
    QFrame#timelineFrame {{
        background-color: {BG_DARK};
        border: 1px solid {BORDER};
        border-radius: 6px;
    }}

    /* Splitters */
    QSplitter {{
        background-color: transparent;
    }}
    
    QSplitter::handle {{
        background-color: {BORDER};
    }}
    
    QSplitter::handle:horizontal {{
        width: 4px;
    }}
    
    QSplitter::handle:vertical {{
        height: 4px;
    }}
    
    QSplitter::handle:hover {{
        background-color: {BORDER_HOVER};
    }}
    
    /* Menu Bar and Menus */
    QMenuBar {{
        background-color: {BG_DARKEST};
        border-bottom: 1px solid {BORDER};
    }}
    
    QMenuBar::item {{
        background-color: transparent;
        padding: 6px 12px;
        color: {TEXT_SECONDARY};
    }}
    
    QMenuBar::item:selected {{
        background-color: {BG_MEDIUM};
        color: {TEXT_PRIMARY};
        border-radius: 4px;
    }}
    
    QMenuBar::item:pressed {{
        background-color: {BG_DARK};
        color: {TEXT_PRIMARY};
    }}
    
    QMenu {{
        background-color: {BG_DARK};
        border: 1px solid {BORDER};
        padding: 4px 0px;
    }}
    
    QMenu::item {{
        padding: 6px 24px;
        color: {TEXT_PRIMARY};
    }}
    
    QMenu::item:selected {{
        background-color: {BG_MEDIUM};
        color: {TEXT_PRIMARY};
    }}
    
    QMenu::separator {{
        height: 1px;
        background-color: {BORDER};
        margin: 4px 0px;
    }}

    /* Status Bar */
    QStatusBar {{
        background-color: {BG_DARKEST};
        border-top: 1px solid {BORDER};
        color: {TEXT_SECONDARY};
    }}
    
    QStatusBar::item {{
        border: none;
    }}
    
    /* Buttons */
    QPushButton {{
        background-color: {BG_CARD};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER};
        border-radius: 4px;
        padding: 6px 12px;
        min-height: 20px;
    }}
    
    QPushButton:hover {{
        background-color: {BG_MEDIUM};
        border: 1px solid {BORDER_HOVER};
    }}
    
    QPushButton:pressed {{
        background-color: {BG_DARKEST};
    }}
    
    QPushButton:disabled {{
        background-color: {BG_DARKEST};
        color: {TEXT_MUTED};
        border: 1px solid {BORDER};
    }}
    
    QPushButton#primaryButton {{
        background-color: {ACCENT_BLUE};
        color: {BG_DARKEST};
        font-weight: bold;
        border: 1px solid {ACCENT_BLUE};
    }}
    
    QPushButton#primaryButton:hover {{
        background-color: #79B8FF;
        border: 1px solid #79B8FF;
    }}
    
    QPushButton#primaryButton:pressed {{
        background-color: #2188FF;
    }}

    QPushButton#accentGreenButton {{
        background-color: {ACCENT_GREEN};
        color: {BG_DARKEST};
        font-weight: bold;
        border: 1px solid {ACCENT_GREEN};
    }}
    
    QPushButton#accentGreenButton:hover {{
        background-color: #56D364;
        border: 1px solid #56D364;
    }}
    
    QPushButton#accentGreenButton:pressed {{
        background-color: #2EA043;
    }}

    QPushButton#accentRedButton {{
        background-color: {ACCENT_RED};
        color: {TEXT_PRIMARY};
        border: 1px solid {ACCENT_RED};
    }}
    
    QPushButton#accentRedButton:hover {{
        background-color: #FF7B72;
        border: 1px solid #FF7B72;
    }}
    
    QPushButton#accentRedButton:pressed {{
        background-color: #DA3633;
    }}
    
    /* Input widgets: LineEdit, TextEdit, PlainTextEdit */
    QLineEdit, QTextEdit, QPlainTextEdit {{
        background-color: {BG_DARKEST};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER};
        border-radius: 4px;
        padding: 6px;
        selection-background-color: {BG_MEDIUM};
    }}
    
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{
        border: 1px solid {BORDER_HOVER};
    }}
    
    QLineEdit:disabled, QTextEdit:disabled, QPlainTextEdit:disabled {{
        background-color: {BG_DARKEST};
        color: {TEXT_MUTED};
        border: 1px solid {BORDER};
    }}

    /* Labels */
    QLabel {{
        background-color: transparent;
        color: {TEXT_PRIMARY};
    }}
    
    QLabel:disabled {{
        color: {TEXT_MUTED};
    }}

    /* Tabs */
    QTabWidget::pane {{
        border: 1px solid {BORDER};
        background-color: {BG_DARK};
        border-radius: 4px;
    }}
    
    QTabBar::tab {{
        background-color: {BG_DARKEST};
        border: 1px solid {BORDER};
        border-bottom: none;
        border-top-left-radius: 4px;
        border-top-right-radius: 4px;
        padding: 6px 12px;
        color: {TEXT_SECONDARY};
        margin-right: 2px;
    }}
    
    QTabBar::tab:selected {{
        background-color: {BG_DARK};
        color: {TEXT_PRIMARY};
        border-bottom: 1px solid {BG_DARK};
    }}
    
    QTabBar::tab:hover {{
        background-color: {BG_MEDIUM};
        color: {TEXT_PRIMARY};
    }}

    /* Checkbox */
    QCheckBox {{
        spacing: 5px;
        color: {TEXT_PRIMARY};
    }}
    
    QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        border: 1px solid {BORDER};
        border-radius: 3px;
        background-color: {BG_DARKEST};
    }}
    
    QCheckBox::indicator:hover {{
        border: 1px solid {BORDER_HOVER};
    }}
    
    QCheckBox::indicator:checked {{
        background-color: {ACCENT_BLUE};
        border: 1px solid {ACCENT_BLUE};
    }}
    
    /* Combo Box */
    QComboBox {{
        background-color: {BG_CARD};
        border: 1px solid {BORDER};
        border-radius: 4px;
        padding: 4px 8px;
        min-height: 20px;
        color: {TEXT_PRIMARY};
    }}
    
    QComboBox:hover {{
        border: 1px solid {BORDER_HOVER};
    }}
    
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: 20px;
        border-left-width: 0px;
    }}
    
    QComboBox QAbstractItemView {{
        background-color: {BG_DARK};
        border: 1px solid {BORDER};
        selection-background-color: {BG_MEDIUM};
        selection-color: {TEXT_PRIMARY};
        outline: 0;
    }}

    /* Slider (Horizontal and Vertical) */
    QSlider::groove:horizontal {{
        height: 6px;
        background: {BORDER};
        border-radius: 3px;
    }}
    
    QSlider::sub-page:horizontal {{
        background: {ACCENT_BLUE};
        border-radius: 3px;
    }}
    
    QSlider::handle:horizontal {{
        background: {TEXT_PRIMARY};
        width: 14px;
        height: 14px;
        margin: -4px 0;
        border-radius: 7px;
    }}
    
    QSlider::handle:horizontal:hover {{
        background: {BORDER_HOVER};
    }}

    QSlider::groove:vertical {{
        width: 6px;
        background: {BORDER};
        border-radius: 3px;
    }}
    
    QSlider::add-page:vertical {{
        background: {ACCENT_BLUE};
        border-radius: 3px;
    }}
    
    QSlider::handle:vertical {{
        background: {TEXT_PRIMARY};
        width: 14px;
        height: 14px;
        margin: 0 -4px;
        border-radius: 7px;
    }}
    
    QSlider::handle:vertical:hover {{
        background: {BORDER_HOVER};
    }}

    /* Progress Bar */
    QProgressBar {{
        border: 1px solid {BORDER};
        border-radius: 4px;
        text-align: center;
        background-color: {BG_DARKEST};
        color: {TEXT_PRIMARY};
        font-weight: bold;
        height: 18px;
    }}
    
    QProgressBar::chunk {{
        background-color: {ACCENT_GREEN};
        width: 8px;
    }}

    /* ScrollBars (Thin 8px, Dark) */
    QScrollBar:vertical {{
        background-color: {BG_DARKEST};
        width: 8px;
        margin: 0px;
    }}
    
    QScrollBar::handle:vertical {{
        background-color: {BG_CARD};
        min-height: 20px;
        border-radius: 4px;
    }}
    
    QScrollBar::handle:vertical:hover {{
        background-color: {BORDER_HOVER};
    }}
    
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        background: none;
        height: 0px;
    }}
    
    QScrollBar:horizontal {{
        background-color: {BG_DARKEST};
        height: 8px;
        margin: 0px;
    }}
    
    QScrollBar::handle:horizontal {{
        background-color: {BG_CARD};
        min-width: 20px;
        border-radius: 4px;
    }}
    
    QScrollBar::handle:horizontal:hover {{
        background-color: {BORDER_HOVER};
    }}
    
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        background: none;
        width: 0px;
    }}
    """
