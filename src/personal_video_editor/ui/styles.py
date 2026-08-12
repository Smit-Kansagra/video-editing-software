"""Dark theme QSS stylesheet for the Personal AI Video Editor."""

# Color constants
BG_DARKEST = "#121212"
BG_DARK = "#1B1B1B"
BG_MEDIUM = "#262626"
BG_CARD = "#2B2B2B"
ACCENT_BLUE = "#4CC2FF"
ACCENT_GREEN = "#3FB950"
ACCENT_ORANGE = "#D29922"
ACCENT_RED = "#F85149"
ACCENT_PURPLE = "#BC8CFF"
TEXT_PRIMARY = "#E8E8E8"
TEXT_SECONDARY = "#A2A2A2"
TEXT_MUTED = "#5D5D5D"
BORDER = "#383838"
BORDER_HOVER = "#4CC2FF"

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

    /* Professional NLE workspace chrome */
    QWidget {{
        font-family: "Segoe UI", Arial, sans-serif;
        font-size: 9pt;
    }}

    QWidget#editorRoot {{
        background-color: #151515;
    }}

    QFrame#workspaceBar {{
        background-color: #202020;
        border-bottom: 1px solid #090909;
        min-height: 44px;
        max-height: 44px;
    }}

    QLabel#brandMark {{
        background-color: #5F39C6;
        color: white;
        font-weight: 800;
        font-size: 10pt;
        border-radius: 3px;
        qproperty-alignment: AlignCenter;
    }}

    QLabel#projectTitle {{
        color: #D5D5D5;
        font-weight: 600;
    }}

    QPushButton#workspaceTab {{
        background: transparent;
        border: none;
        border-bottom: 2px solid transparent;
        border-radius: 0;
        color: #969696;
        min-height: 40px;
        padding: 0 13px;
        font-weight: 600;
    }}

    QPushButton#workspaceTab:hover {{ color: #E8E8E8; }}
    QPushButton#workspaceTab:checked {{
        color: #FFFFFF;
        border-bottom: 2px solid #4CC2FF;
    }}

    QPushButton#shortsWorkspaceTab {{
        background-color: #35215D;
        color: #DCCBFF;
        border: 1px solid #6847A8;
        border-radius: 4px;
        min-height: 28px;
        padding: 0 16px;
        font-weight: 800;
        letter-spacing: 1px;
    }}

    QPushButton#shortsWorkspaceTab:hover {{
        background-color: #472D79;
        border-color: #BC8CFF;
        color: white;
    }}

    QPushButton#shortsWorkspaceTab:checked {{
        background-color: #6F42C1;
        border-color: #BC8CFF;
        color: white;
    }}

    QPushButton#quickExportButton {{
        background-color: #5F39C6;
        color: white;
        border: none;
        border-radius: 3px;
        padding: 5px 14px;
        font-weight: 600;
    }}

    QPushButton#quickExportButton:hover {{ background-color: #7350D2; }}

    QFrame#toolRail {{
        background-color: #1D1D1D;
        border-right: 1px solid #090909;
        min-width: 44px;
        max-width: 44px;
    }}

    QPushButton#toolButton {{
        background: transparent;
        color: #BDBDBD;
        border: 1px solid transparent;
        border-radius: 3px;
        padding: 0;
        font-weight: 700;
    }}

    QPushButton#toolButton:hover {{ background: #333333; color: white; }}
    QPushButton#toolButton:checked {{
        background: #333333;
        color: #4CC2FF;
        border-color: #474747;
    }}

    QFrame#panelHeader {{
        background-color: #242424;
        border-bottom: 1px solid #0D0D0D;
        min-height: 31px;
        max-height: 31px;
    }}

    QFrame#panelHeader QLabel {{
        color: #D0D0D0;
        font-size: 8pt;
        font-weight: 700;
    }}

    QFrame#panelHeader QLabel#panelMeta {{
        color: #808080;
        font-weight: 400;
    }}

    QFrame#transportBar {{
        background-color: #202020;
        border-top: 1px solid #333333;
        border-bottom: 1px solid #090909;
    }}

    QFrame#transportBar QPushButton {{
        background: transparent;
        border: none;
        color: #D7D7D7;
        padding: 3px 5px;
    }}

    QFrame#transportBar QPushButton:hover {{ background: #353535; }}

    QLabel#dropPlaceholder {{
        color: #808080;
        font-size: 12pt;
        font-weight: 600;
        letter-spacing: 1px;
    }}

    QFrame#videoDisplayFrame {{
        background-color: #050505;
        border: none;
        border-radius: 0;
    }}

    QFrame#timelineFrame {{
        background-color: #171717;
        border: none;
        border-radius: 0;
        border-top: 1px solid #080808;
    }}

    QScrollBar#timelineScrollBar:horizontal {{
        background-color: #111111;
        height: 13px;
        margin: 1px 4px 3px 60px;
        border-top: 1px solid #292929;
    }}

    QScrollBar#timelineScrollBar::handle:horizontal {{
        background-color: #555555;
        min-width: 36px;
        border-radius: 4px;
    }}

    QScrollBar#timelineScrollBar::handle:horizontal:hover {{
        background-color: #4CC2FF;
    }}

    QPlainTextEdit#instructionEditor {{
        margin: 0 8px;
        background-color: #171717;
        border: 1px solid #3B3B3B;
        border-radius: 2px;
    }}

    QScrollArea#cardScrollArea {{
        margin: 0 8px;
        border: 1px solid #303030;
        border-radius: 2px;
    }}

    QFrame#cardFrame {{
        background-color: #282828;
        border: 1px solid #393939;
        border-radius: 2px;
    }}

    QFrame#cardFrame:hover {{ border-color: #5A5A5A; }}

    QSplitter::handle {{ background-color: #090909; }}
    QSplitter::handle:hover {{ background-color: #4CC2FF; }}

    QFrame#shortsHeader {{
        background-color: #1E1A26;
        border-bottom: 1px solid #3E3154;
        min-height: 52px;
        max-height: 52px;
    }}

    QLabel#shortsTitle {{
        color: #D8C4FF;
        font-size: 15pt;
        font-weight: 900;
        letter-spacing: 2px;
    }}

    QPushButton#aiDirectorButton {{
        background-color: #6F42C1;
        color: white;
        border: 1px solid #A879FF;
        border-radius: 4px;
        padding: 6px 14px;
        font-weight: 800;
    }}
    QPushButton#aiDirectorButton:hover {{ background-color: #8557D6; }}

    QGroupBox#shortsCard {{
        background-color: #222222;
        border: 1px solid #3A3A3A;
        border-radius: 5px;
        margin-top: 13px;
        padding: 12px 7px 7px 7px;
        font-weight: 700;
    }}

    QGroupBox#shortsCard::title {{
        subcontrol-origin: margin;
        left: 9px;
        color: #BC8CFF;
        padding: 0 5px;
    }}

    QFrame#shortsPreviewPanel {{ background-color: #101010; }}
    QFrame#verticalPreview {{
        background-color: #000000;
        border: 2px solid #4A376A;
        border-radius: 8px;
    }}
    QScrollArea#shortsControls {{ border: none; border-right: 1px solid #090909; }}
    """
