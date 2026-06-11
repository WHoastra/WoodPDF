"""Dark/light themes with Whoastra Labs accent colors."""

ACCENT = "#c98a4b"        # warm wood tone
ACCENT_HOVER = "#dfa05f"
ACCENT_DOWN = "#a86f38"

DARK = f"""
QWidget {{ background: #1e1f22; color: #d8d8d8; font-size: 13px; }}
QMainWindow::separator {{ background: #2b2d31; width: 4px; height: 4px; }}
QMenuBar {{ background: #232428; }}
QMenuBar::item:selected {{ background: #3a3c40; }}
QMenu {{ background: #2b2d31; border: 1px solid #3a3c40; }}
QMenu::item:selected {{ background: {ACCENT}; color: #1a1a1a; }}
QMenu::separator {{ height: 1px; background: #3a3c40; margin: 4px 8px; }}
QToolBar {{ background: #232428; border: none; spacing: 2px; padding: 3px; }}
QToolButton {{ background: transparent; border: none; border-radius: 4px; padding: 5px; }}
QToolButton:hover {{ background: #3a3c40; }}
QToolButton:checked {{ background: {ACCENT}; color: #1a1a1a; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: #232428; padding: 6px 14px; border: none;
    border-right: 1px solid #1a1b1e; }}
QTabBar::tab:selected {{ background: #1e1f22; border-bottom: 2px solid {ACCENT}; }}
QTabBar::close-button {{ image: none; }}
QStatusBar {{ background: #232428; color: #9a9a9a; }}
QScrollBar:vertical {{ background: #1e1f22; width: 12px; }}
QScrollBar::handle:vertical {{ background: #44464b; border-radius: 5px; min-height: 30px; margin: 2px; }}
QScrollBar::handle:vertical:hover {{ background: {ACCENT}; }}
QScrollBar:horizontal {{ background: #1e1f22; height: 12px; }}
QScrollBar::handle:horizontal {{ background: #44464b; border-radius: 5px; min-width: 30px; margin: 2px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QPlainTextEdit {{
    background: #2b2d31; border: 1px solid #3a3c40; border-radius: 4px; padding: 4px; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; }}
QComboBox QAbstractItemView {{ background: #2b2d31; selection-background-color: {ACCENT}; selection-color: #1a1a1a; }}
QPushButton {{ background: #3a3c40; border: none; border-radius: 4px; padding: 6px 14px; }}
QPushButton:hover {{ background: #46484d; }}
QPushButton:default {{ background: {ACCENT}; color: #1a1a1a; font-weight: 600; }}
QPushButton:default:hover {{ background: {ACCENT_HOVER}; }}
QListWidget, QTreeWidget, QTableWidget {{ background: #232428; border: none; }}
QListWidget::item:selected, QTreeWidget::item:selected {{ background: {ACCENT}; color: #1a1a1a; }}
QSplitter::handle {{ background: #2b2d31; }}
QGroupBox {{ border: 1px solid #3a3c40; border-radius: 4px; margin-top: 10px; padding-top: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 8px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 14px; height: 14px; }}
QSlider::groove:horizontal {{ height: 4px; background: #3a3c40; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {ACCENT}; width: 14px; margin: -5px 0; border-radius: 7px; }}
QProgressBar {{ background: #2b2d31; border: none; border-radius: 4px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QToolTip {{ background: #2b2d31; color: #d8d8d8; border: 1px solid {ACCENT}; }}
"""

LIGHT = f"""
QWidget {{ background: #f5f4f2; color: #2a2a2a; font-size: 13px; }}
QMenuBar {{ background: #eceae6; }}
QMenuBar::item:selected {{ background: #dcd9d3; }}
QMenu {{ background: #ffffff; border: 1px solid #d4d1cb; }}
QMenu::item:selected {{ background: {ACCENT}; color: #ffffff; }}
QToolBar {{ background: #eceae6; border: none; spacing: 2px; padding: 3px; }}
QToolButton {{ background: transparent; border: none; border-radius: 4px; padding: 5px; }}
QToolButton:hover {{ background: #dcd9d3; }}
QToolButton:checked {{ background: {ACCENT}; color: #ffffff; }}
QTabBar::tab {{ background: #eceae6; padding: 6px 14px; border-right: 1px solid #d4d1cb; }}
QTabBar::tab:selected {{ background: #f5f4f2; border-bottom: 2px solid {ACCENT}; }}
QStatusBar {{ background: #eceae6; color: #6a6a6a; }}
QScrollBar:vertical {{ background: #f5f4f2; width: 12px; }}
QScrollBar::handle:vertical {{ background: #c9c6c0; border-radius: 5px; min-height: 30px; margin: 2px; }}
QScrollBar::handle:vertical:hover {{ background: {ACCENT}; }}
QScrollBar:horizontal {{ background: #f5f4f2; height: 12px; }}
QScrollBar::handle:horizontal {{ background: #c9c6c0; border-radius: 5px; min-width: 30px; margin: 2px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QPlainTextEdit {{
    background: #ffffff; border: 1px solid #d4d1cb; border-radius: 4px; padding: 4px; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QPushButton {{ background: #e2dfd9; border: none; border-radius: 4px; padding: 6px 14px; }}
QPushButton:hover {{ background: #d4d1cb; }}
QPushButton:default {{ background: {ACCENT}; color: #ffffff; font-weight: 600; }}
QListWidget, QTreeWidget, QTableWidget {{ background: #ffffff; border: none; }}
QListWidget::item:selected, QTreeWidget::item:selected {{ background: {ACCENT}; color: #ffffff; }}
QSplitter::handle {{ background: #e2dfd9; }}
QGroupBox {{ border: 1px solid #d4d1cb; border-radius: 4px; margin-top: 10px; padding-top: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 8px; }}
QToolTip {{ background: #ffffff; color: #2a2a2a; border: 1px solid {ACCENT}; }}
"""

READING_BG = {"normal": None, "sepia": "#f4ecd8", "white": "#ffffff"}


def stylesheet(theme: str) -> str:
    if theme == "system":
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
            light, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            theme = "light" if light else "dark"
        except Exception:
            theme = "dark"
    return LIGHT if theme == "light" else DARK
