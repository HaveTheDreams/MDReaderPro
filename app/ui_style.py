"""Application-wide Qt stylesheets (light / dark, GitHub-inspired)."""
from PySide6.QtGui import QColor

LIGHT_QSS = """
QWidget {
  font-family: "Segoe UI", "Microsoft YaHei", sans-serif;
  font-size: 13px;
  color: #1f2328;
}
QMainWindow, QDialog { background: #f6f8fa; }
QMenuBar { background: #ffffff; border-bottom: 1px solid #d8dee4; padding: 2px 6px; }
QMenuBar::item { padding: 5px 10px; border-radius: 5px; }
QMenuBar::item:selected { background: #ddf4ff; color: #0969da; }
QMenu { background: #ffffff; border: 1px solid #d8dee4; border-radius: 7px; padding: 5px; }
QMenu::item { padding: 6px 26px 6px 12px; border-radius: 5px; }
QMenu::item:selected { background: #ddf4ff; color: #0969da; }
QMenu::separator { height: 1px; background: #e6eaef; margin: 5px 8px; }
QToolBar { background: #ffffff; border-bottom: 1px solid #d8dee4; spacing: 3px; padding: 5px 8px; }
QToolButton { border: 1px solid transparent; border-radius: 6px; padding: 4px 8px; color: #1f2328; }
QToolButton:hover { background: #f3f4f6; border-color: #d8dee4; }
QToolButton:pressed, QToolButton:checked { background: #ddf4ff; border-color: #b6e3ff; color: #0969da; }
QToolButton:disabled { color: #a0a8b0; }
QStatusBar { background: #ffffff; border-top: 1px solid #d8dee4; color: #59636e; }
QDockWidget { titlebar-close-icon: none; }
QDockWidget::title {
  background: #ffffff; border-bottom: 1px solid #d8dee4;
  padding: 7px 10px; text-align: left; font-weight: 600; color: #1f2328;
}
QTreeWidget, QListWidget, QPlainTextEdit, QLineEdit, QSpinBox, QComboBox {
  background: #ffffff; border: 1px solid #d8dee4; border-radius: 6px;
  padding: 4px 6px; selection-background-color: #ddf4ff; selection-color: #1f2328;
}
QTreeWidget::item, QListWidget::item { padding: 4px 4px; border-radius: 4px; }
QTreeWidget::item:hover, QListWidget::item:hover { background: #f3f4f6; }
QTreeWidget::item:selected, QListWidget::item:selected { background: #ddf4ff; color: #0969da; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border-color: #0969da; }
QPushButton {
  background: #f6f8fa; border: 1px solid #d8dee4; border-radius: 6px;
  padding: 5px 12px; color: #1f2328;
}
QPushButton:hover { background: #eef2f6; border-color: #c5ced8; }
QPushButton:pressed { background: #ddf4ff; }
QPushButton:default { background: #0969da; border-color: #0969da; color: #ffffff; }
QPushButton:default:hover { background: #0860c4; }
QGroupBox {
  border: 1px solid #d8dee4; border-radius: 8px; margin-top: 12px;
  padding: 14px 12px 10px; background: #ffffff; font-weight: 600;
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #1f2328; }
QCheckBox { spacing: 7px; }
QCheckBox::indicator { width: 15px; height: 15px; border: 1px solid #c9d1d9; border-radius: 4px; background: #fff; }
QCheckBox::indicator:checked { background: #0969da; border-color: #0969da; }
QSplitter::handle { background: #d8dee4; width: 3px; }
QSplitter::handle:hover { background: #0969da; }
QWidget#FindBar { background: #ffffff; border-bottom: 1px solid #d8dee4; }
QLabel#FindStatus { color: #59636e; padding-left: 4px; }
QListView#CompletionPopup {
  background: #ffffff; border: 1px solid #d8dee4; border-radius: 8px;
  padding: 4px; outline: none;
}
QListView#CompletionPopup::item {
  padding: 5px 10px; border-radius: 5px; min-height: 22px; color: #1f2328;
}
QListView#CompletionPopup::item:hover { background: #f3f4f6; }
QListView#CompletionPopup::item:selected { background: #ddf4ff; color: #0969da; }
QScrollBar:vertical { width: 10px; background: transparent; margin: 2px; }
QScrollBar::handle:vertical { background: #c9d1d9; border-radius: 5px; min-height: 24px; }
QScrollBar::handle:vertical:hover { background: #8c959f; }
QScrollBar:horizontal { height: 10px; background: transparent; margin: 2px; }
QScrollBar::handle:horizontal { background: #c9d1d9; border-radius: 5px; min-width: 24px; }
"""

DARK_QSS = """
QWidget {
  font-family: "Segoe UI", "Microsoft YaHei", sans-serif;
  font-size: 13px;
  color: #e6edf3;
}
QMainWindow, QDialog { background: #0d1117; }
QMenuBar { background: #161b22; border-bottom: 1px solid #30363d; padding: 2px 6px; }
QMenuBar::item { padding: 5px 10px; border-radius: 5px; }
QMenuBar::item:selected { background: #1f6feb; color: #ffffff; }
QMenu { background: #161b22; border: 1px solid #30363d; border-radius: 7px; padding: 5px; }
QMenu::item { padding: 6px 26px 6px 12px; border-radius: 5px; }
QMenu::item:selected { background: #1f6feb; color: #ffffff; }
QMenu::separator { height: 1px; background: #30363d; margin: 5px 8px; }
QToolBar { background: #161b22; border-bottom: 1px solid #30363d; spacing: 3px; padding: 5px 8px; }
QToolButton { border: 1px solid transparent; border-radius: 6px; padding: 4px 8px; color: #e6edf3; }
QToolButton:hover { background: #21262d; border-color: #30363d; }
QToolButton:pressed, QToolButton:checked { background: #132540; border-color: #1f6feb; color: #58a6ff; }
QToolButton:disabled { color: #6e7681; }
QStatusBar { background: #161b22; border-top: 1px solid #30363d; color: #9198a1; }
QDockWidget::title {
  background: #161b22; border-bottom: 1px solid #30363d;
  padding: 7px 10px; text-align: left; font-weight: 600; color: #e6edf3;
}
QTreeWidget, QListWidget, QPlainTextEdit, QLineEdit, QSpinBox, QComboBox {
  background: #0d1117; border: 1px solid #30363d; border-radius: 6px;
  padding: 4px 6px; selection-background-color: #1f6feb; selection-color: #ffffff;
}
QTreeWidget::item, QListWidget::item { padding: 4px 4px; border-radius: 4px; }
QTreeWidget::item:hover, QListWidget::item:hover { background: #21262d; }
QTreeWidget::item:selected, QListWidget::item:selected { background: #1f6feb; color: #ffffff; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border-color: #58a6ff; }
QPushButton {
  background: #21262d; border: 1px solid #30363d; border-radius: 6px;
  padding: 5px 12px; color: #e6edf3;
}
QPushButton:hover { background: #30363d; }
QPushButton:pressed { background: #132540; }
QPushButton:default { background: #1f6feb; border-color: #1f6feb; color: #ffffff; }
QGroupBox {
  border: 1px solid #30363d; border-radius: 8px; margin-top: 12px;
  padding: 14px 12px 10px; background: #161b22; font-weight: 600;
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #e6edf3; }
QCheckBox { spacing: 7px; }
QCheckBox::indicator { width: 15px; height: 15px; border: 1px solid #484f58; border-radius: 4px; background: #0d1117; }
QCheckBox::indicator:checked { background: #1f6feb; border-color: #1f6feb; }
QSplitter::handle { background: #30363d; width: 3px; }
QSplitter::handle:hover { background: #58a6ff; }
QWidget#FindBar { background: #161b22; border-bottom: 1px solid #30363d; }
QLabel#FindStatus { color: #9198a1; padding-left: 4px; }
QListView#CompletionPopup {
  background: #161b22; border: 1px solid #30363d; border-radius: 8px;
  padding: 4px; outline: none;
}
QListView#CompletionPopup::item {
  padding: 5px 10px; border-radius: 5px; min-height: 22px; color: #e6edf3;
}
QListView#CompletionPopup::item:hover { background: #21262d; }
QListView#CompletionPopup::item:selected { background: #1f6feb; color: #ffffff; }
QScrollBar:vertical { width: 10px; background: transparent; margin: 2px; }
QScrollBar::handle:vertical { background: #484f58; border-radius: 5px; min-height: 24px; }
QScrollBar::handle:vertical:hover { background: #6e7681; }
QScrollBar:horizontal { height: 10px; background: transparent; margin: 2px; }
QScrollBar::handle:horizontal { background: #484f58; border-radius: 5px; min-width: 24px; }
"""


def is_dark(theme):
    if theme == "dark":
        return True
    if theme == "system":
        # Windows registry: AppsUseLightTheme = 0 means dark mode.
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            ) as key:
                return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
        except Exception:
            return False
    return False


def effective_theme(theme):
    return "dark" if is_dark(theme) else "light"


def apply(app, theme):
    app.setStyleSheet(DARK_QSS if is_dark(theme) else LIGHT_QSS)
    return effective_theme(theme)


def highlight_color(dark=False):
    return QColor("#1f6feb" if dark else "#0969da")
