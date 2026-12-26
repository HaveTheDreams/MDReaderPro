"""Markdown source editor with citation / pandoc-crossref completion and outline sync."""
import re

from PySide6.QtCore import (
    QAbstractListModel,
    QModelIndex,
    QPoint,
    QRect,
    QSignalBlocker,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFontMetrics,
    QKeySequence,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
    QTextOption,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCompleter,
    QLabel,
    QListView,
    QMenu,
    QPlainTextEdit,
    QStyle,
    QStyledItemDelegate,
    QTextEdit,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from . import completion, ui_style

# Pandoc Citer trigger rule: '@' at the start of a line or after space / '['
# / ';' / '-'; the query may contain any text except whitespace and ']'.
# A preceding non-ASCII character (e.g. Chinese prose: "见@fig:x") also
# triggers so inline citations work in Chinese sentences, while `text@`
# still never triggers (protects e-mail addresses).
_TOKEN_RE = re.compile(r"(?:^|[ ;\[-]|[^\x00-\x7F])@([^\]\s]*)$")
# Pandoc Citer syntax grammar: inline `@key` / `[-@key]` / `[@key]` and
# crossref labels `@fig:...`.
_HIGHLIGHT_RULES = (
    (re.compile(r"(^|[\s(])(-?@[^\s\]{},~#%\\'\"=()]+)"), 2),
    (re.compile(r"(\[)(-?@[^\s\]{},~#%\\'\"=()]+)"), 2),
    (re.compile(r"@(?:fig|tbl|sec|eq|lst):\w+"), 0),
)
_HOVER_TOKEN_RE = re.compile(r"@([\w.:\-]+)")
_HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*$")
_SLUG_CLEAN_RE = re.compile(r"[^\w\u4e00-\u9fff-]+", re.UNICODE)

_POPUP_MIN_WIDTH = 360
_POPUP_MAX_WIDTH = 760
_POPUP_MAX_ITEMS = 12
_ROW_HEIGHT = 30


def _slug(text):
    """Approximate the pandoc auto-identifier slug for a heading."""
    return _SLUG_CLEAN_RE.sub("", text.strip().lower())


def _normalize_heading(text):
    """Strip Markdown emphasis, trailing attributes and leading numeric prefixes."""
    text = re.sub(r"\s*\{#[^}]*\}\s*$", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[*_`~]", "", text)
    text = re.sub(r"^\s*(?:\d+(?:\.\d+)*)[.、\s]+", "", text)
    return " ".join(text.split()).strip()


def find_heading_line(md_text, heading):
    """Return the 0-based source line matching a rendered heading, or None."""
    if not md_text or not heading:
        return None
    target_norm = _normalize_heading(heading.get("text", ""))
    target_slug = _slug(heading.get("text", ""))
    anchor = (heading.get("id") or "").lower()
    explicit = anchor if ("{" + anchor + "}") in md_text else None

    best = None
    for idx, line in enumerate(md_text.splitlines()):
        m = _HEADING_RE.match(line)
        if not m:
            continue
        raw = m.group(2)
        norm = _normalize_heading(raw)
        slug = _slug(norm)
        if explicit and ("{#" + explicit + "}") in raw:
            return idx
        if anchor and slug == anchor:
            return idx
        if target_norm and norm == target_norm:
            return idx
        if target_slug and slug == target_slug:
            return idx
        if best is None and target_norm and (target_norm in norm or norm in target_norm) and len(norm) > 2:
            best = idx
    return best


def current_heading_for_line(md_text, line_no):
    """Return {'level': int, 'text': str, 'line': int} of the last heading before line_no."""
    found = None
    for idx, line in enumerate(md_text.splitlines()):
        if idx > line_no:
            break
        m = _HEADING_RE.match(line)
        if m:
            found = {"level": len(m.group(1)), "text": _normalize_heading(m.group(2)), "line": idx}
    return found


class CitationHighlighter(QSyntaxHighlighter):
    """Colour inline citations / crossrefs like Pandoc Citer's grammar."""

    def __init__(self, document):
        super().__init__(document)
        self._dark = False

    def set_dark(self, dark):
        dark = bool(dark)
        if dark == self._dark:
            return
        self._dark = dark
        self.rehighlight()

    def highlightBlock(self, text):
        fmt = QTextCharFormat()
        fmt.setForeground(QColor("#58a6ff" if self._dark else "#0969da"))
        for pattern, group in _HIGHLIGHT_RULES:
            for match in pattern.finditer(text):
                start, end = match.span(group)
                if end > start:
                    self.setFormat(start, end - start, fmt)


class CompletionModel(QAbstractListModel):
    """Rows of (key, detail). DisplayRole/EditRole hold the pure key."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = []

    def set_items(self, items):
        self.beginResetModel()
        self._items = list(items)
        self.endResetModel()

    def stringList(self):
        # Kept for parity with QStringListModel used in earlier revisions.
        return [key for key, _ in self._items]

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._items)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self._items):
            return None
        key, detail = self._items[index.row()]
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return key
        if role == Qt.ItemDataRole.UserRole:
            return detail
        if role == Qt.ItemDataRole.ToolTipRole:
            return key + ("\n" + detail if detail else "")
        return None


class CompletionDelegate(QStyledItemDelegate):
    """Two-column row: '@key' on the left, human-readable detail on the right."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dark = False
        self._details = {}

    def set_dark(self, dark):
        self._dark = bool(dark)

    def sizeHint(self, option, index):
        return QSize(super().sizeHint(option, index).width(), _ROW_HEIGHT)

    def paint(self, painter, option, index):
        key = index.data(Qt.ItemDataRole.DisplayRole) or ""
        detail = self._details.get(key, "")
        painter.save()
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        if selected:
            painter.fillRect(option.rect, QColor("#1f6feb" if self._dark else "#ddf4ff"))
        rect = QRect(option.rect).adjusted(10, 0, -10, 0)
        fm = painter.fontMetrics()
        detail_w = fm.horizontalAdvance(detail) + 18 if detail else 0
        text_w = rect.width() - min(detail_w, int(rect.width() * 0.58))
        main = QRect(rect.left(), rect.top(), max(40, text_w), rect.height())
        if selected:
            pen = QColor("#ffffff" if self._dark else "#0969da")
        else:
            pen = QColor("#e6edf3" if self._dark else "#1f2328")
        painter.setPen(pen)
        painter.drawText(
            main, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            fm.elidedText("@" + key, Qt.TextElideMode.ElideMiddle, main.width()),
        )
        if detail:
            painter.setPen(QColor("#c9d1d9" if (selected and self._dark) else (
                "#9198a1" if self._dark else "#59636e")))
            painter.drawText(
                rect, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, detail
            )
        painter.restore()


class CompletionPopup(QListView):
    """Adaptive-width completion list.

    Qt's QCompleter sizes the popup from the rect passed to complete(); when
    that rect is cursorRect() (~1 px wide) the popup collapses to a sliver.
    Following the common Qt/StackOverflow pattern we supply a wide rect *and*
    resize from content in showEvent(), plus a fixed comfortable row height.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("CompletionPopup")
        self._details = {}
        self._delegate = None

    def configure(self, delegate):
        self._delegate = delegate
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setUniformItemSizes(True)
        self.setSpacing(0)
        self.setMinimumWidth(_POPUP_MIN_WIDTH)
        self.setMaximumWidth(_POPUP_MAX_WIDTH)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.setItemDelegate(delegate)

    def set_details(self, details):
        self._details = details or {}
        if self._delegate is not None:
            self._delegate._details = self._details

    def showEvent(self, event):
        super().showEvent(event)
        self._fit_to_content()

    def _fit_to_content(self):
        model = self.model()
        rows = model.rowCount() if model else 0
        if rows <= 0:
            return
        fm = QFontMetrics(self.font())
        longest = 0
        for row in range(rows):
            key = model.index(row, 0).data(Qt.ItemDataRole.DisplayRole) or ""
            detail = self._details.get(key, "")
            longest = max(
                longest,
                fm.horizontalAdvance("@" + key) + fm.horizontalAdvance(detail) + 70,
            )
        width = max(_POPUP_MIN_WIDTH, min(_POPUP_MAX_WIDTH, longest))
        row_h = max(_ROW_HEIGHT, self.sizeHintForRow(0))
        height = min(_POPUP_MAX_ITEMS, rows) * row_h + 10
        self.resize(width, height)


class MarkdownEditor(QPlainTextEdit):
    """Plain-text Markdown editor with '@' triggered reference completion."""

    save_requested = Signal()
    cursor_heading_changed = Signal(object)
    # (bib_file, line, cite_key) emitted by Ctrl+Click "go to definition".
    definition_requested = Signal(str, int, str)

    def __init__(self, parent=None, context_provider=None, settings_provider=None):
        super().__init__(parent)
        self.context_provider = context_provider or (lambda: ("", ""))
        self.settings_provider = settings_provider or (lambda: {})
        self._completion_start = -1
        self._applying = False
        self._highlight_timer = QTimer(self)
        self._highlight_timer.setSingleShot(True)
        self._highlight_timer.timeout.connect(self._clear_line_highlight)
        self.setTabStopDistance(24)
        # Soft wrap like VS Code: long lines wrap at the editor width instead of
        # scrolling horizontally.
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        # Hover documentation and Ctrl+Click definition for inline citations.
        self.viewport().setMouseTracking(True)
        self._hover_token = ""
        self._highlighter = CitationHighlighter(self.document())
        self.refresh_highlight_theme()

        self._completion_model = CompletionModel(self)
        self.completer = QCompleter(self._completion_model, self)
        self.completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer.setMaxVisibleItems(_POPUP_MAX_ITEMS)
        self.completer.setCompletionRole(Qt.ItemDataRole.EditRole)
        self.completer.setWidget(self)
        # setPopup() must be called before tuning the view's properties.
        self.completer.setPopup(CompletionPopup())
        self._completion_delegate = CompletionDelegate(self.completer.popup())
        self.completer.popup().configure(self._completion_delegate)
        self.completer.activated.connect(self._apply_completion)
        # QCompleter does not always forward activated/clicked from a popup
        # supplied via setPopup(); wire the view directly as well so Enter,
        # arrow keys and mouse selection all insert the highlighted key.
        self.completer.popup().activated.connect(self._on_popup_activated)
        self.completer.popup().clicked.connect(self._on_popup_activated)
        self.textChanged.connect(self._update_completion)
        self.cursorPositionChanged.connect(self._on_cursor_moved)
        self.cursorPositionChanged.connect(self._update_completion)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Save):
            self.save_requested.emit()
            return
        if self._hover_token:
            self._hover_token = ""
            QToolTip.hideText()
        popup = self.completer.popup()
        if popup.isVisible() and event.key() in (
            Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Tab,
        ):
            index = popup.currentIndex()
            if not index.isValid():
                model = self.completer.completionModel()
                if model.rowCount():
                    index = model.index(0, 0)
            if index.isValid():
                self._on_popup_activated(index)
                return
        super().keyPressEvent(event)

    def refresh_highlight_theme(self):
        settings = self.settings_provider() or {}
        self._highlighter.set_dark(ui_style.is_dark(settings.get("theme", "light")))

    # --- Pandoc Citer hover / go-to-definition -----------------------------
    def _token_at(self, block_text, column):
        for match in _HOVER_TOKEN_RE.finditer(block_text):
            if match.start() <= column <= match.end():
                return match.group(1)
        return ""

    def _token_at_position(self, pos):
        cursor = self.cursorForPosition(pos)
        text = cursor.block().text()
        column = cursor.positionInBlock()
        return self._token_at(text, column) or self._token_at(text, max(0, column - 1))

    def _documentation_for(self, token):
        md_text, source_path = self.context_provider()
        settings = self.settings_provider() or {}
        candidate = token
        while candidate:
            doc = completion.documentation(md_text, source_path, candidate, settings)
            if doc:
                return doc
            if candidate[-1] in ".:-":
                candidate = candidate[:-1]
            else:
                break
        return ""

    def _update_hover_tip(self, pos):
        token = self._token_at_position(pos)
        if token == self._hover_token:
            return
        self._hover_token = token
        if not token:
            QToolTip.hideText()
            return
        doc = self._documentation_for(token)
        if doc:
            QToolTip.showText(
                self.viewport().mapToGlobal(pos) + QPoint(14, 18), doc, self.viewport()
            )
        else:
            QToolTip.hideText()

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        if event.buttons() == Qt.MouseButton.NoButton:
            self._update_hover_tip(event.position().toPoint())

    def leaveEvent(self, event):
        self._hover_token = ""
        QToolTip.hideText()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if (event.button() == Qt.MouseButton.LeftButton
                and event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            token = self._token_at_position(event.position().toPoint())
            if token and self._activate_definition(token):
                event.accept()
                return
        super().mousePressEvent(event)

    def _activate_definition(self, token):
        md_text, source_path = self.context_provider()
        settings = self.settings_provider() or {}
        candidate = token
        while candidate:
            info = completion.entry_info(md_text, source_path, candidate, settings)
            if info:
                if info["kind"] == "bib":
                    self.definition_requested.emit(
                        info.get("file", ""), int(info.get("line", 1) or 1), candidate
                    )
                    return True
                if info["kind"] == "crossref":
                    return self._jump_to_label(candidate)
                return False
            if candidate[-1] in ".:-":
                candidate = candidate[:-1]
            else:
                break
        return False

    def _jump_to_label(self, label):
        pattern = re.compile(r"\{#" + re.escape(label) + r"(?=[\s}])")
        for idx, line in enumerate(self.toPlainText().splitlines()):
            if pattern.search(line):
                block = self.document().findBlockByNumber(idx)
                cursor = QTextCursor(block)
                self.setTextCursor(cursor)
                self.centerCursor()
                self.ensureCursorVisible()
                fmt = QTextCharFormat()
                fmt.setBackground(QColor("#ddf4ff"))
                selection = QTextEdit.ExtraSelection()
                selection.format = fmt
                selection.cursor = QTextCursor(block)
                selection.cursor.movePosition(
                    QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor
                )
                self.setExtraSelections([selection])
                self._highlight_timer.start(1600)
                return True
        return False

    def _on_popup_activated(self, index):
        if not index.isValid():
            return
        key = (index.data(Qt.ItemDataRole.EditRole)
               or index.data(Qt.ItemDataRole.DisplayRole) or "")
        self._apply_completion(key)

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu()
        menu.addSeparator()
        insert = menu.addMenu("插入 pandoc-crossref")
        for label, kind in (
            ("论文引用 @", "cite"),
            ("图 {#fig:...}", "fig"),
            ("表 {#tbl:...}", "tbl"),
            ("公式 {#eq:...}", "eq"),
            ("代码 {#lst:...}", "lst"),
        ):
            act = insert.addAction(label)
            act.triggered.connect(lambda _checked=False, k=kind: self.insert_snippet(k))
        menu.exec(event.globalPos())

    def _on_cursor_moved(self):
        self.cursor_heading_changed.emit(
            current_heading_for_line(self.toPlainText(), self.textCursor().blockNumber())
        )

    def _update_completion(self):
        # Triggered both by typing and by moving the cursor onto an existing
        # [@token, so completion always reflects the current caret position.
        if self._applying:
            return
        popup = self.completer.popup()
        cursor = self.textCursor()
        if not cursor.hasSelection() and cursor.positionInBlock() <= 400:
            before = cursor.block().text()[: cursor.positionInBlock()]
            match = _TOKEN_RE.search(before)
            if match:
                prefix = match.group(1)
                start = cursor.position() - len(prefix) - 1
                md_text, source_path = self.context_provider()
                settings = self.settings_provider()
                items = completion.candidates(md_text, source_path, prefix, settings)
                # A single exact match means the key is already complete.
                complete = len(items) == 1 and items[0].lower() == prefix.lower()
                if items and not complete:
                    details = completion.details(md_text, source_path, settings)
                    rows = [(key, details.get(key, "")) for key in items]
                    self._completion_model.set_items(rows)
                    # Rows are already filtered by completion.candidates()
                    # (substring match over key + author/title/journal/year,
                    # like Pandoc Citer); clear Qt's own prefix filter so
                    # matches that do not start with the typed query survive.
                    self.completer.setCompletionPrefix("")
                    self._completion_start = start
                    self._completion_delegate.set_dark(
                        ui_style.is_dark(settings.get("theme", "light"))
                    )
                    popup.set_details({key: detail for key, detail in rows})
                    rect = self.cursorRect()
                    # Qt derives popup width from this rect; cursorRect() is
                    # only ~1 px wide, so always hand it a usable width.
                    wide = QRect(
                        rect.left(), rect.top(), _POPUP_MIN_WIDTH,
                        max(1, rect.height()),
                    )
                    self.completer.complete(wide)
                    return
        popup.hide()
        self._completion_start = -1
        self._completion_model.set_items([])
        popup.set_details({})

    def _apply_completion(self, selected):
        if isinstance(selected, QModelIndex):
            selected = self.completer.completionModel().data(
                selected, Qt.ItemDataRole.EditRole
            ) or ""
        if self._completion_start < 0 or not selected:
            return
        end = self.textCursor().position()
        cursor = self.textCursor()
        cursor.setPosition(self._completion_start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        self._applying = True
        try:
            cursor.insertText("@" + selected)
        finally:
            self._applying = False
        self._completion_start = -1
        self.completer.popup().hide()
        self._completion_model.set_items([])

    def insert_snippet(self, kind):
        text = completion.snippet(kind, self.toPlainText())
        if not text:
            return
        cursor = self.textCursor()
        if kind != "cite" and cursor.positionInBlock() > 0 and not text.startswith("\n"):
            cursor.insertText("\n")
        cursor.insertText(text)
        self.setFocus()
        if kind == "cite":
            self._update_completion()

    def jump_to_heading(self, heading):
        """Locate and highlight the Markdown heading corresponding to an outline item."""
        line = find_heading_line(self.toPlainText(), heading)
        if line is None:
            return False
        block = self.document().findBlockByNumber(line)
        cursor = QTextCursor(block)
        self.setTextCursor(cursor)
        self.centerCursor()
        self.ensureCursorVisible()
        fmt = QTextCharFormat()
        fmt.setBackground(QColor("#ddf4ff"))
        selection = QTextEdit.ExtraSelection()
        selection.format = fmt
        selection.cursor = QTextCursor(block)
        selection.cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        self.setExtraSelections([selection])
        self._highlight_timer.start(1600)
        return True

    def _clear_line_highlight(self):
        self.setExtraSelections([])


class EditorPanel(QWidget):
    """Editor plus a slim status line.

    Insert actions live in the window's 编辑 menu and the editor right-click
    menu; keeping them off the top strip avoids a redundant button row.
    """

    _HINT = "Ctrl+S 保存 · 输入 @ 补全文献与交叉引用 · 悬停查看文献信息 · Ctrl+单击跳转定义"

    def __init__(self, parent=None, context_provider=None, settings_provider=None):
        super().__init__(parent)
        self._dirty = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.editor = MarkdownEditor(self, context_provider, settings_provider)
        layout.addWidget(self.editor, 1)

        self.status = QLabel(self._HINT, self)
        self.status.setContentsMargins(8, 2, 8, 4)
        layout.addWidget(self.status)

    def set_context_provider(self, provider):
        self.editor.context_provider = provider

    def set_text(self, text):
        blocker = QSignalBlocker(self.editor)
        self.editor.setPlainText(text)
        self.set_dirty(False)

    def get_text(self):
        return self.editor.toPlainText()

    def set_dirty(self, dirty):
        self._dirty = dirty
        self.status.setText(("● 未保存 · " if dirty else "") + self._HINT)

    def jump_to_heading(self, heading):
        return self.editor.jump_to_heading(heading)

    def insert_snippet(self, kind):
        self.editor.insert_snippet(kind)
