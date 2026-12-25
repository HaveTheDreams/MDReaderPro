"""Compact find bar for the reading view and the Markdown editor.

The bar is a plain QWidget hosted above the central splitter (not a QToolBar):
QToolBar does not lay out widgets that were hidden when addWidget() was called,
which used to collapse the bar to a 100x30 stub with no visible input field.
"""
from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)


class FindBar(QWidget):
    find_requested = Signal(str, bool, bool)  # text, case_sensitive, backward
    close_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("FindBar")
        self.hide()
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 6, 10, 6)
        row.setSpacing(8)

        self.entry = QLineEdit(self)
        self.entry.setObjectName("FindEntry")
        self.entry.setPlaceholderText("查找…  (Enter 下一个 · Shift+Enter 上一个 · Esc 关闭)")
        self.entry.setMinimumWidth(260)
        self.entry.setMaximumWidth(520)
        self.entry.setClearButtonEnabled(True)
        self.entry.installEventFilter(self)
        self.entry.textChanged.connect(self._emit_find)
        self.entry.returnPressed.connect(lambda: self._emit_find(False))
        row.addWidget(self.entry)

        self.case_box = QCheckBox("区分大小写", self)
        self.case_box.toggled.connect(lambda _v: self._emit_find(False))
        row.addWidget(self.case_box)

        self.prev_btn = QPushButton("上一个", self)
        self.next_btn = QPushButton("下一个", self)
        self.prev_btn.setToolTip("Shift+Enter / F3 跳到上一个匹配")
        self.next_btn.setToolTip("Enter / Shift+F3 跳到下一个匹配")
        self.prev_btn.clicked.connect(lambda: self._emit_find(True))
        self.next_btn.clicked.connect(lambda: self._emit_find(False))
        row.addWidget(self.prev_btn)
        row.addWidget(self.next_btn)

        self.count_label = QLabel("", self)
        self.count_label.setObjectName("FindStatus")
        self.count_label.setMinimumWidth(92)
        row.addWidget(self.count_label)
        row.addStretch(1)

        close = QPushButton("关闭", self)
        close.setToolTip("Esc")
        close.clicked.connect(self.close_requested.emit)
        row.addWidget(close)

    # --- API ---------------------------------------------------------------
    def show_bar(self, initial_text=""):
        self.show()
        if initial_text and initial_text != self.entry.text():
            self.entry.setText(initial_text)
        # The container was just shown; deferring lets Qt finish the layout and
        # activate the window before we request keyboard focus.
        QTimer.singleShot(0, self._focus_entry)

    def _focus_entry(self):
        win = self.window()
        if win is not None:
            win.activateWindow()
        self.entry.setFocus(Qt.FocusReason.OtherFocusReason)
        self.entry.selectAll()

    def set_message(self, text):
        self.count_label.setText(text)

    def case_sensitive(self):
        return self.case_box.isChecked()

    def query(self):
        return self.entry.text()

    def _emit_find(self, backward=False):
        # bool from QLineEdit.textChanged / QCheckBox.toggled must not be
        # mistaken for the "backward" argument.
        if not isinstance(backward, bool):
            backward = False
        self.find_requested.emit(self.entry.text(), self.case_box.isChecked(), backward)

    # --- Keyboard ----------------------------------------------------------
    def eventFilter(self, obj, event):
        if obj is self.entry and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            if key == Qt.Key.Key_Escape:
                self.close_requested.emit()
                return True
            if key in (Qt.Key.Key_F3, Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if key == Qt.Key.Key_F3:
                    backward = shift
                else:
                    backward = shift
                self.find_requested.emit(
                    self.entry.text(), self.case_box.isChecked(), backward
                )
                return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close_requested.emit()
            return
        super().keyPressEvent(event)


def find_flags(case_sensitive=False, backward=False):
    flags = QWebEnginePage.FindFlags()
    if case_sensitive:
        flags |= QWebEnginePage.FindFlag.FindCaseSensitively
    if backward:
        flags |= QWebEnginePage.FindFlag.FindBackward
    return flags
