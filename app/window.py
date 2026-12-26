"""Main PySide6 window: menus, toolbar, shortcuts, context menu, outline, editor, find and export."""
import base64
import json
import os
import re

from PySide6.QtCore import (
    QEvent,
    QObject,
    QPoint,
    QRunnable,
    QSignalBlocker,
    Qt,
    QThreadPool,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSplitter,
    QStatusBar,
    QStyle,
    QToolBar,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView

from . import renderer, settings as app_settings, ui_style
from .editor import EditorPanel, _normalize_heading
from .findbar import FindBar, find_flags
from .outline import OutlineDock

MD_EXTENSIONS = (".md", ".markdown", ".mdown")
LIVE_RENDER_DELAY_MS = 500
MAX_RECENT = 10
# Editor -> preview sync is throttled to one JS scroll per tick; the reverse
# direction polls the preview scroll state so it stays event-free on the JS side.
SCROLL_SYNC_INTERVAL_MS = 50
PREVIEW_POLL_INTERVAL_MS = 120


class _TaskSignals(QObject):
    done = Signal(int, object, object)  # token, error, payload


class _RenderTask(QRunnable):
    """Run pandoc outside the GUI thread so opening/typing never freezes the UI."""

    def __init__(self, token, mode, payload, settings):
        super().__init__()
        self.token = token
        self.mode = mode
        self.payload = payload
        self.settings = settings
        self.signals = _TaskSignals()

    def run(self):
        err = None
        result = None
        try:
            if self.mode == "file":
                html, err = renderer.render_html(self.payload, self.settings)
                result = (html, renderer.extract_headings(html)) if not err else None
            elif self.mode == "text":
                text, source_path = self.payload
                html, err = renderer.render_text(text, source_path, self.settings)
                result = (html, renderer.extract_headings(html)) if not err else None
            elif self.mode == "docx":
                md_path, out_path = self.payload
                result, err = renderer.export_docx(md_path, out_path, self.settings)
        except Exception as exc:  # pragma: no cover - defensive
            err = str(exc)
        self.signals.done.emit(self.token, err, result)


_HEADING_LINE_RE = re.compile(r"^ {0,3}#{1,6}\s+\S")


def source_heading_lines(text):
    """0-based source lines of ATX headings, skipping fenced code blocks.

    Headings are matched positionally against the rendered outline, which is
    how scroll anchors avoid ambiguity when several headings share a title
    (e.g. "## 1.1 小节" / "## 2.1 小节" both normalise to "小节").
    """
    lines = []
    fence = False
    for index, line in enumerate(text.splitlines()):
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            fence = not fence
            continue
        if not fence and _HEADING_LINE_RE.match(line):
            lines.append(index)
    return lines


def welcome_html(dark=False):
    bg = "#0d1117" if dark else "#f6f8fa"
    surface = "#161b22" if dark else "#ffffff"
    text = "#e6edf3" if dark else "#1f2328"
    muted = "#9198a1" if dark else "#59636e"
    border = "#30363d" if dark else "#d8dee4"
    accent = "#58a6ff" if dark else "#0969da"
    return """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
body{font-family:"Segoe UI","Microsoft YaHei",sans-serif;color:%s;background:%s;
 margin:0;padding:72px 24px;text-align:center}
.box{max-width:640px;margin:0 auto;background:%s;border:1px solid %s;
 border-radius:12px;padding:40px 48px;box-shadow:0 8px 28px rgba(0,0,0,.06)}
h1{margin:0 0 10px;font-size:26px;letter-spacing:.01em}
.sub{color:%s;margin:0 0 24px}
code{background:%s;border:1px solid %s;padding:2px 6px;border-radius:5px;color:%s}
ul{text-align:left;line-height:2.1;color:%s;padding-left:22px;margin:0}
li::marker{color:%s}
</style></head><body><div class="box">
<h1>MD Reader Pro</h1>
<p class="sub">将 <code>.md</code> 文件拖入窗口，或按 <code>Ctrl+O</code> 打开</p>
<ul>
<li>离线 LaTeX 公式、章节编号与右对齐公式编号</li>
<li>pandoc-crossref 图 / 表 / 式交叉引用与子图网格</li>
<li>BibTeX + CSL 论文引用，点击引用上标跳转参考文献</li>
<li>左侧大纲点击跳转，编辑器同步定位；<code>Ctrl+M</code> 实时编辑渲染</li>
<li><code>@</code> 自动补全论文引用与交叉引用标签</li>
<li><code>Ctrl+E</code> 一键导出 Word (.docx)</li>
</ul></div></body></html>""" % (text, bg, surface, border, muted, bg, border, accent, text, accent)


class MainWindow(QMainWindow):
    def __init__(self, start_file=None):
        super().__init__()
        self.current_file = None
        self.current_html = None
        self.settings = app_settings.load()
        self._headings = []
        self._pending_heading = None
        self._pending_scroll_y = None
        self._page_ready = False
        self._dirty = False
        self._edit_mode = False
        self._render_token = 0
        self._active_tasks = set()
        self._task_modes = {}
        self._syncing_outline = False
        self._last_find_text = ""
        self._find_seq = 0
        self._last_sync_line = -1.0
        self._suppress_editor_sync = False

        self.setWindowTitle("MD Reader Pro")
        self.setAcceptDrops(True)
        dark = ui_style.apply(QApplication.instance(), self.settings.get("theme", "light"))
        geom = self.settings.get("window_geometry", "")
        if geom:
            try:
                self.restoreGeometry(base64.b64decode(geom.encode("ascii")))
            except Exception:
                self.setGeometry(100, 70, 1400, 900)
        else:
            self.setGeometry(100, 70, 1400, 900)

        self.view = QWebEngineView(self)
        self.view.setAcceptDrops(False)
        self.view.installEventFilter(self)
        self.view.loadFinished.connect(self._on_load_finished)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._show_view_context_menu)

        # EditorPanel is lightweight; SettingsDialog is imported lazily on demand.
        self.editor_panel = EditorPanel(
            self,
            context_provider=self._editor_context,
            settings_provider=lambda: self.settings,
        )
        self.editor_panel.editor.save_requested.connect(self.save_editor)
        self.editor_panel.editor.textChanged.connect(self._on_editor_changed)
        self.editor_panel.editor.cursor_heading_changed.connect(self._on_editor_heading)
        self.editor_panel.editor.definition_requested.connect(self._open_citation_definition)

        # Split-mode scroll sync: scrolling the editor scrolls the preview to the
        # same relative position. Throttled because dragging the scrollbar emits
        # valueChanged far more often than the web view can usefully scroll.
        self._preview_sync_timer = QTimer(self)
        self._preview_sync_timer.setSingleShot(True)
        self._preview_sync_timer.setInterval(SCROLL_SYNC_INTERVAL_MS)
        self._preview_sync_timer.timeout.connect(self._sync_preview_scroll)
        self.editor_panel.editor.verticalScrollBar().valueChanged.connect(self._queue_preview_sync)

        # Reverse direction: poll the preview scroll state (line number) so
        # scrolling the rendered page also moves the editor.
        self._preview_poll_timer = QTimer(self)
        self._preview_poll_timer.setInterval(PREVIEW_POLL_INTERVAL_MS)
        self._preview_poll_timer.timeout.connect(self._poll_preview_scroll)

        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.splitter.addWidget(self.editor_panel)
        self.splitter.addWidget(self.view)
        self.splitter.setHandleWidth(3)
        self.editor_panel.hide()
        # The central widget (find bar + splitter) is assembled in
        # _setup_find_bar() so the find bar is never parented to a QToolBar.

        self.setStatusBar(QStatusBar())
        self.status_file = QLabel("就绪")
        self.status_info = QLabel("")
        self.status_zoom = QLabel("")
        self.statusBar().addWidget(self.status_file, 1)
        self.statusBar().addPermanentWidget(self.status_info)
        self.statusBar().addPermanentWidget(self.status_zoom)
        self.view.setHtml(welcome_html(dark), QUrl("about:blank"))

        self.outline = OutlineDock(self, on_select=self._jump_to_heading)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.outline)
        self.outline.setMinimumWidth(210)
        self.outline.set_headings([])

        self.live_timer = QTimer(self)
        self.live_timer.setSingleShot(True)
        self.live_timer.timeout.connect(self._render_live)

        self._setup_menus_and_toolbar()
        self._setup_find_bar()
        self._apply_zoom()
        if start_file:
            self.open_file(start_file)

    # --- UI construction ---------------------------------------------------
    def _icon(self, name):
        return self.style().standardIcon(getattr(QStyle.StandardPixmap, name))

    def _action(self, text, slot, shortcut=None, icon=None, checkable=False, parent=None):
        act = QAction(text, parent or self)
        if icon:
            act.setIcon(self._icon(icon))
        if shortcut:
            act.setShortcut(shortcut)
            act.setToolTip("%s  (%s)" % (text, shortcut))
        else:
            act.setToolTip(text)
        act.setCheckable(checkable)
        act.triggered.connect(slot)
        return act

    def _setup_menus_and_toolbar(self):
        bar = QToolBar("主工具栏", self)
        bar.setMovable(False)
        bar.setObjectName("MainToolBar")
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        bar.setIconSize(self._icon("SP_DialogOpenButton").availableSizes()[0])
        self.addToolBar(bar)

        file_menu = self.menuBar().addMenu("文件(&F)")
        edit_menu = self.menuBar().addMenu("编辑(&E)")
        view_menu = self.menuBar().addMenu("视图(&V)")
        help_menu = self.menuBar().addMenu("帮助(&H)")

        # File menu + toolbar
        self.open_action = self._action("打开", self.pick_file, "Ctrl+O", "SP_DialogOpenButton", parent=file_menu)
        file_menu.addAction(self.open_action)
        bar.addAction(self.open_action)

        self.recent_menu = file_menu.addMenu("最近文件")
        self._refresh_recent_menu()

        self.save_action = self._action("保存", self.save_editor, "Ctrl+S", "SP_DialogSaveButton", parent=file_menu)
        self.save_action.setEnabled(False)
        file_menu.addAction(self.save_action)
        bar.addAction(self.save_action)

        file_menu.addSeparator()
        self.export_action = self._action("导出 Word", self.export_word, "Ctrl+E", "SP_DialogSaveAllButton", parent=file_menu)
        file_menu.addAction(self.export_action)
        bar.addAction(self.export_action)
        quit_action = self._action("退出", self.close, "Ctrl+Q", parent=file_menu)
        file_menu.addAction(quit_action)

        bar.addSeparator()
        # Edit menu + toolbar
        self.edit_action = self._action("编辑", self.toggle_edit_mode, "Ctrl+M", "SP_FileIcon", True, file_menu)
        edit_menu.addAction(self.edit_action)
        bar.addAction(self.edit_action)

        self.find_action = self._action("查找", self.toggle_find_bar, "Ctrl+F", "SP_FileDialogInfoView", parent=edit_menu)
        # ApplicationShortcut so Ctrl+F works even when the web view or the
        # editor has keyboard focus.
        self.find_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        edit_menu.addAction(self.find_action)
        bar.addAction(self.find_action)

        insert_menu = edit_menu.addMenu("插入 pandoc-crossref")
        for label, kind in (
            ("论文引用 @", "cite"), ("图 {#fig:...}", "fig"), ("表 {#tbl:...}", "tbl"),
            ("公式 {#eq:...}", "eq"), ("代码 {#lst:...}", "lst"),
        ):
            act = QAction(label, self)
            act.triggered.connect(lambda _checked=False, k=kind: self._insert_snippet(k))
            insert_menu.addAction(act)

        bar.addSeparator()
        # View menu + toolbar
        self.outline_action = self._action("大纲", self.toggle_outline, "Ctrl+B", "SP_FileDialogContentsView", True, view_menu)
        self.outline_action.setChecked(True)
        view_menu.addAction(self.outline_action)
        bar.addAction(self.outline_action)

        zoom_in = self._action("放大", self.zoom_in, "Ctrl+=", "SP_ArrowUp", parent=view_menu)
        zoom_out = self._action("缩小", self.zoom_out, "Ctrl+-", "SP_ArrowDown", parent=view_menu)
        zoom_reset = self._action("重置缩放", self.zoom_reset, "Ctrl+0", None, parent=view_menu)
        view_menu.addActions([zoom_in, zoom_out, zoom_reset])
        bar.addSeparator()
        for act in (zoom_out, zoom_in):
            bar.addAction(act)
            btn = bar.widgetForAction(act)
            if btn:
                btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.zoom_label = QLabel("100%", self)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.zoom_label.setMinimumWidth(48)
        bar.addWidget(self.zoom_label)

        view_menu.addSeparator()
        self.theme_action = self._action("切换深色 / 浅色", self.toggle_theme, None, parent=view_menu)
        view_menu.addAction(self.theme_action)
        view_menu.addAction(self._action("全屏", self.toggle_fullscreen, "F11", parent=view_menu))
        view_menu.addAction(self._action("重新渲染", self.refresh, "F5", parent=view_menu))
        view_menu.addAction(self._action("后退", self.view.back, "Alt+Left", parent=view_menu))
        view_menu.addAction(self._action("前进", self.view.forward, "Alt+Right", parent=view_menu))

        bar.addSeparator()
        settings_action = self._action("设置", self.open_settings, "Ctrl+,", "SP_FileDialogDetailedView", parent=help_menu)
        help_menu.addAction(settings_action)
        bar.addAction(settings_action)
        about_action = self._action("关于", self.show_about, None, "SP_MessageBoxInformation", parent=help_menu)
        help_menu.addAction(about_action)
        bar.addAction(about_action)
        help_menu.addSeparator()
        help_menu.addAction(self._action("快捷键说明", self.show_shortcuts, None, parent=help_menu))

        self.outline.visibilityChanged.connect(self.outline_action.setChecked)

    def _setup_find_bar(self):
        self.find_bar = FindBar(self)
        self.find_bar.find_requested.connect(self._do_find)
        self.find_bar.close_requested.connect(self._close_find_bar)

        self.find_host = QWidget(self)
        self.find_host.setObjectName("FindHost")
        host_layout = QVBoxLayout(self.find_host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(0)
        host_layout.addWidget(self.find_bar)

        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.find_host)
        layout.addWidget(self.splitter, 1)
        self.setCentralWidget(central)
        self.find_host.hide()

        # QWebEngineView owns a native child widget which can swallow QAction
        # shortcuts. An application-level filter guarantees Ctrl+F / F3 / Esc
        # work no matter which widget currently owns the keyboard focus.
        QApplication.instance().installEventFilter(self)

    def _refresh_recent_menu(self):
        self.recent_menu.clear()
        recent = self.settings.get("recent_files", [])
        if not recent:
            act = QAction("（无）", self)
            act.setEnabled(False)
            self.recent_menu.addAction(act)
            return
        for path in recent:
            act = QAction(path, self)
            act.triggered.connect(lambda _checked=False, p=path: self.open_file(p))
            self.recent_menu.addAction(act)
        self.recent_menu.addSeparator()
        clear = QAction("清空记录", self)
        clear.triggered.connect(self._clear_recent)
        self.recent_menu.addAction(clear)

    def _clear_recent(self):
        self.settings["recent_files"] = []
        self._refresh_recent_menu()
        self._persist_preferences()

    def _remember_file(self, path):
        recent = [p for p in self.settings.get("recent_files", []) if p != path]
        recent.insert(0, path)
        self.settings["recent_files"] = recent[:MAX_RECENT]
        self._refresh_recent_menu()
        self._persist_preferences()

    def _persist_preferences(self):
        try:
            app_settings.save(self.settings)
        except OSError:
            pass

    # --- State helpers -----------------------------------------------------
    def _editor_context(self):
        return self.editor_panel.get_text(), self.current_file or ""

    def _start_task(self, mode, payload):
        self._render_token += 1
        token = self._render_token
        self._task_modes[token] = mode
        task = _RenderTask(token, mode, payload, dict(self.settings))
        task.signals.done.connect(self._on_task_done)
        self._active_tasks.add(task)
        QThreadPool.globalInstance().start(task)
        return token

    def _on_task_done(self, token, err, result):
        # Signal carries sender indirectly; find matching task to clean up.
        for task in list(self._active_tasks):
            if task.token == token:
                self._active_tasks.discard(task)
                break
        mode = self._task_modes.pop(token, "open")
        if token != self._render_token:
            return
        if err:
            self._status("操作失败: " + err.splitlines()[0])
            if mode in ("open", "file"):
                QMessageBox.warning(self, "渲染失败", err)
            elif mode == "docx":
                QMessageBox.warning(self, "导出失败", err)
            return
        if mode == "docx":
            self._status("已导出: " + result)
            reply = QMessageBox.question(
                self, "导出完成", "Word 文档已生成:\n" + result + "\n\n是否打开所在文件夹？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(result)))
            return
        html_path, headings = result
        self.current_html = html_path
        self._headings = headings
        self.outline.set_headings(headings)
        if mode in ("open", "file"):
            self.setWindowTitle("MD Reader Pro — " + os.path.basename(self.current_file))
            self.status_file.setText(os.path.basename(self.current_file))
            self._remember_file(self.current_file)
            self._status("已渲染: " + self.current_file)
        else:
            self._status("已实时渲染 · " + os.path.basename(self.current_file))
        self._update_status_info()
        self._load_html(html_path)

    def _status(self, message):
        self.statusBar().showMessage(message)

    def _update_status_info(self):
        self.status_info.setText("%d 个标题" % len(self._headings))
        self.status_zoom.setText("%d%%" % self.settings.get("zoom", 100))

    # --- File operations ---------------------------------------------------
    def pick_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "打开 Markdown 文件", "", "Markdown (*.md *.markdown *.mdown);;所有文件 (*)"
        )
        if path:
            self.open_file(path)

    def open_file(self, path):
        path = os.path.abspath(path)
        if not path.lower().endswith(MD_EXTENSIONS):
            QMessageBox.warning(self, "不支持的文件", "请选择 .md 或 .markdown 文件:\n" + path)
            return
        if self._edit_mode and self._dirty and not self._confirm_save():
            return
        self.current_file = path
        self.status_file.setText("正在渲染 " + os.path.basename(path) + "…")
        self._status("正在渲染: " + os.path.basename(path))
        if self._edit_mode:
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    self.editor_panel.set_text(f.read())
            except OSError as exc:
                QMessageBox.warning(self, "读取失败", str(exc))
        self._start_task("file", path)

    def _load_html(self, html_path):
        self._page_ready = False
        self._pending_scroll_y = None
        self.view.setUrl(QUrl.fromLocalFile(html_path))

    def refresh(self):
        if not self.current_file:
            return
        if self._edit_mode and self._dirty:
            self._render_live()
        elif self.current_file:
            self._start_task("file", self.current_file)
            self._status("正在重新渲染…")

    def _on_editor_changed(self):
        self._dirty = True
        self.editor_panel.set_dirty(True)
        self.save_action.setEnabled(True)
        self.live_timer.start(LIVE_RENDER_DELAY_MS)

    def _capture_scroll(self):
        self.view.page().runJavaScript(
            "window.scrollY", lambda value: setattr(self, "_pending_scroll_y", value)
        )

    def _render_live(self):
        if not self._edit_mode or not self.current_file:
            return
        self._capture_scroll()
        self._start_task("text", (self.editor_panel.get_text(), self.current_file))

    def save_editor(self):
        if not self._edit_mode or not self.current_file:
            return
        path = self.current_file
        tmp = path + ".mdreader.tmp"
        try:
            with open(tmp, "w", encoding="utf-8", newline="") as f:
                f.write(self.editor_panel.get_text())
            os.replace(tmp, path)
        except OSError as exc:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            QMessageBox.warning(self, "保存失败", str(exc))
            return
        self._dirty = False
        self.editor_panel.set_dirty(False)
        self.save_action.setEnabled(False)
        self._status("已保存: " + path)

    def _confirm_save(self):
        if not self._dirty:
            return True
        reply = QMessageBox.question(
            self, "未保存的修改",
            "是否保存对 " + os.path.basename(self.current_file or "") + " 的修改？",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
        )
        if reply == QMessageBox.StandardButton.Save:
            self.save_editor()
            return True
        if reply == QMessageBox.StandardButton.Discard:
            self._dirty = False
            self.editor_panel.set_dirty(False)
            self.save_action.setEnabled(False)
            return True
        return False

    def closeEvent(self, event):
        if self._dirty and not self._confirm_save():
            event.ignore()
            return
        try:
            self.settings["window_geometry"] = base64.b64encode(self.saveGeometry()).decode("ascii")
        except Exception:
            pass
        self._persist_preferences()
        super().closeEvent(event)

    # --- Editing / navigation ----------------------------------------------
    def toggle_edit_mode(self):
        if self._edit_mode:
            if self._dirty and not self._confirm_save():
                return
            self._edit_mode = False
            self.edit_action.setChecked(False)
            self.save_action.setEnabled(False)
            self.live_timer.stop()
            self._preview_sync_timer.stop()
            self._preview_poll_timer.stop()
            self.editor_panel.hide()
            self._status("已退出编辑模式")
            if self.current_file:
                self._start_task("file", self.current_file)
            return
        if not self.current_file:
            QMessageBox.information(self, "提示", "请先打开一个 Markdown 文件")
            self.edit_action.setChecked(False)
            return
        try:
            with open(self.current_file, "r", encoding="utf-8", errors="replace") as f:
                self.editor_panel.set_text(f.read())
        except OSError as exc:
            QMessageBox.warning(self, "读取失败", str(exc))
            return
        self._edit_mode = True
        self.edit_action.setChecked(True)
        self.editor_panel.show()
        self.splitter.setSizes([int(self.width() * 0.42), int(self.width() * 0.58)])
        self._refresh_scroll_map()
        self._preview_poll_timer.start()
        self._status("编辑模式 — 修改后自动实时渲染，Ctrl+S 保存，输入 @ 补全")

    def _insert_snippet(self, kind):
        if not self._edit_mode:
            self.toggle_edit_mode()
        if self._edit_mode:
            self.editor_panel.insert_snippet(kind)

    def _on_load_finished(self, ok):
        self._page_ready = True
        self._apply_zoom()
        if not ok:
            return
        self._refresh_scroll_map()
        if self._pending_heading:
            heading, self._pending_heading = self._pending_heading, None
            self._jump_to_heading(heading)
            return
        if self._pending_scroll_y is not None:
            y, self._pending_scroll_y = self._pending_scroll_y, None
            self.view.page().runJavaScript("window.scrollTo(0, %s);" % float(y))
        # A search started while the page was still loading returns 0 matches;
        # retry once the document is ready.
        if self.find_bar.isVisible() and self._last_find_text and not self._edit_mode:
            self._do_find(self._last_find_text, self.find_bar.case_box.isChecked(), False)
        # While editing, the editor is the source of truth: realign the freshly
        # loaded preview with the current editor line instead of leaving it at
        # whatever offset the page happened to restore.
        if self._edit_mode:
            self._sync_preview_scroll()

    def _jump_to_heading(self, heading):
        if not heading:
            return
        if self._syncing_outline:
            return
        self.outline.select_by_heading(heading)
        if self._edit_mode:
            self.editor_panel.jump_to_heading(heading)
        if not self.current_html:
            return
        if not self._page_ready:
            self._pending_heading = heading
            return
        anchor = heading.get("id", "")
        if anchor:
            lookup = "var el=document.getElementById(%s);" % json.dumps(anchor, ensure_ascii=False)
        else:
            lookup = (
                "var el=Array.prototype.find.call("
                "document.querySelectorAll('h1,h2,h3,h4,h5,h6'),"
                "function(e){return e.textContent.trim()===%s;});"
            ) % json.dumps(heading.get("text", ""), ensure_ascii=False)
        js = (
            "(function(){%sif(!el)return false;"
            "el.scrollIntoView({behavior:'auto',block:'start'});"
            "el.classList.remove('mdreader-focus');void el.offsetWidth;"
            "el.classList.add('mdreader-focus');"
            "setTimeout(function(){el.classList.remove('mdreader-focus');},1800);"
            "return true;})()"
        ) % lookup
        self.view.page().runJavaScript(js)

    def _on_editor_heading(self, info):
        """Sync the outline selection when the editor cursor enters another heading."""
        if not info or not self._edit_mode or self._syncing_outline:
            return
        target = info["text"].lower()
        for heading in self._headings:
            if _normalize_heading(heading["text"]).lower() == target:
                self._syncing_outline = True
                self.outline.select_by_heading(heading)
                self._syncing_outline = False
                return

    def _queue_preview_sync(self, *_args):
        """Schedule a preview scroll after the editor scrollbar moved."""
        if self._suppress_editor_sync or not self._edit_mode or not self._page_ready:
            return
        self._preview_sync_timer.start()

    def _refresh_scroll_map(self):
        """Publish source-line -> element-id anchors used by the preview sync.

        Headings and pandoc-crossref labels (fig / tbl / eq / lst) give enough
        anchors to align long documents, mirroring Markdown Preview Enhanced.
        """
        if not self._page_ready or not self.current_file:
            return
        if self._edit_mode:
            text = self.editor_panel.get_text()
        else:
            try:
                with open(self.current_file, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except OSError:
                return
        anchors = []
        for heading, line in zip(self._headings, source_heading_lines(text)):
            anchor_id = heading.get("id") or ""
            if anchor_id:
                anchors.append({"line": line, "id": anchor_id})
        for match in re.finditer(r"\{#((?:fig|tbl|eq|lst):[^}\s]+)\}", text):
            anchors.append({
                "line": text.count("\n", 0, match.start()),
                "id": match.group(1),
            })
        anchors.sort(key=lambda item: item["line"])
        payload = {"lines": text.count("\n") + 1, "anchors": anchors}
        self.view.page().runJavaScript(
            "window.__mdreaderSetMap && window.__mdreaderSetMap(%s);"
            % json.dumps(payload, ensure_ascii=False)
        )
        self._last_sync_line = -1.0

    def _editor_top_line(self):
        """Source line of the first visible editor row (works with soft wrap)."""
        editor = self.editor_panel.editor
        return editor.cursorForPosition(QPoint(0, 0)).blockNumber()

    def _scroll_editor_to_line(self, line):
        """Scroll the editor so the given source line sits at the viewport top.

        With soft wrap the scrollbar counts wrapped rows and QPlainTextEdit lays
        text out lazily, so block geometry can't be converted to a scrollbar
        value. centreCursor() forces the layout, then a few feedback steps align
        the requested line exactly at the top.
        """
        editor = self.editor_panel.editor
        target = max(0, int(line))
        block = editor.document().findBlockByNumber(target)
        if not block.isValid():
            return
        saved = editor.textCursor()
        blocker = QSignalBlocker(editor)
        editor.setTextCursor(QTextCursor(block))
        editor.centerCursor()
        editor.setTextCursor(saved)
        del blocker
        bar = editor.verticalScrollBar()
        for _ in range(6):
            current = self._editor_top_line()
            if current == target:
                break
            value = bar.value()
            step = target - current
            bar.setValue(max(bar.minimum(), min(bar.maximum(), value + step)))
            if bar.value() == value:
                break

    def _sync_preview_scroll(self):
        """Scroll the preview to the element matching the editor's top line."""
        if self._suppress_editor_sync or not self._edit_mode or not self._page_ready:
            return
        line = self._editor_top_line()
        self._last_sync_line = float(line)
        self.view.page().runJavaScript(
            "window.__mdreaderScrollToLine && window.__mdreaderScrollToLine(%d);" % line
        )

    def _poll_preview_scroll(self):
        """Bring the editor to the line the user scrolled the preview to."""
        if not self._edit_mode or not self._page_ready:
            return

        def _apply(line):
            if self._suppress_editor_sync or line is None:
                return
            try:
                line = float(line)
            except (TypeError, ValueError):
                return
            if abs(line - self._last_sync_line) <= 1.5:
                return
            if abs(self._editor_top_line() - line) <= 1:
                return
            self._suppress_editor_sync = True
            self._scroll_editor_to_line(line)
            self._last_sync_line = float(int(round(line)))
            QTimer.singleShot(180, self._release_editor_sync)

        self.view.page().runJavaScript(
            "window.__mdreaderTopLine ? window.__mdreaderTopLine() : null",
            _apply,
        )

    def _release_editor_sync(self):
        self._suppress_editor_sync = False

    def toggle_outline(self):
        self.outline.setVisible(not self.outline.isVisible())

    # --- Find --------------------------------------------------------------
    def toggle_find_bar(self):
        if self.find_bar.isVisible():
            self._close_find_bar()
            return
        seed = ""
        if self._edit_mode:
            seed = self.editor_panel.editor.textCursor().selectedText()
        else:
            try:
                seed = self.view.page().selectedText() or ""
            except (AttributeError, RuntimeError):
                seed = ""
        seed = seed.strip().splitlines()[0][:200] if seed.strip() else ""
        self.find_host.show()
        self.find_bar.show_bar(seed)
        query = seed or self.find_bar.query()
        if query:
            self._do_find(query, self.find_bar.case_sensitive(), False)
        self._status("查找 — Enter 下一个，Shift+Enter / F3 上一个，Esc 关闭")

    def _close_find_bar(self):
        self.find_bar.hide()
        self.find_host.hide()
        self.find_bar.set_message("")
        self.view.page().findText("")

    def _do_find(self, text, case_sensitive, backward):
        self._last_find_text = text
        self._find_seq += 1
        seq = self._find_seq
        if not text:
            self.find_bar.set_message("")
            self.view.page().findText("")
            return
        if self._edit_mode:
            flags = QTextDocumentFindFlags(case_sensitive, backward)
            editor = self.editor_panel.editor
            found = editor.find(text, flags)
            if not found:
                cursor = editor.textCursor()
                cursor.movePosition(cursor.MoveOperation.Start)
                editor.setTextCursor(cursor)
                found = editor.find(text, flags)
            self.find_bar.set_message("已定位" if found else "无匹配")
            return
        self.find_bar.set_message("查找中…")
        flags = find_flags(case_sensitive, backward)

        def _on_found(result):
            if seq != self._find_seq:
                return
            try:
                count = result.numberOfMatches()
                active = result.activeMatch()
            except (AttributeError, RuntimeError):
                count, active = 0, 0
            self.find_bar.set_message("%d / %d" % (active, count) if count else "无匹配")

        try:
            self.view.page().findText(text, flags, _on_found)
        except (RuntimeError, TypeError):
            self.find_bar.set_message("查找不可用")

    # --- Zoom / theme / fullscreen -----------------------------------------
    def _apply_zoom(self):
        zoom = max(50, min(250, int(self.settings.get("zoom", 100))))
        self.view.page().setZoomFactor(zoom / 100.0)
        font = self.editor_panel.editor.font()
        font.setPointSize(max(8, int(round(10 * zoom / 100.0))))
        self.editor_panel.editor.setFont(font)
        self.zoom_label.setText("%d%%" % zoom)
        self.status_zoom.setText("%d%%" % zoom)

    def _set_zoom(self, value):
        self.settings["zoom"] = max(50, min(250, value))
        self._apply_zoom()
        self._persist_preferences()

    def zoom_in(self):
        self._set_zoom(self.settings.get("zoom", 100) + 10)

    def zoom_out(self):
        self._set_zoom(self.settings.get("zoom", 100) - 10)

    def zoom_reset(self):
        self._set_zoom(100)

    def toggle_theme(self):
        current = self.settings.get("theme", "light")
        self.settings["theme"] = "dark" if current == "light" else "light"
        self._apply_theme()
        self._persist_preferences()
        if self.current_file:
            self.refresh()

    def _apply_theme(self):
        dark = ui_style.apply(QApplication.instance(), self.settings.get("theme", "light"))
        self.editor_panel.editor.refresh_highlight_theme()
        self.view.setHtml(welcome_html(dark), QUrl("about:blank")) if not self.current_file else None

    def _open_citation_definition(self, path, line, key):
        if path and os.path.isfile(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
            self._status("已打开文献定义: %s（%s 第 %d 行）" % (
                key, os.path.basename(path), line))
        else:
            self._status("未找到文献定义: " + key)

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    # --- Settings / export / help ------------------------------------------
    def open_settings(self):
        from .settings_dialog import SettingsDialog  # lazy import: faster startup

        dlg = SettingsDialog(self.settings, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            written = app_settings.save(dlg.values)
        except OSError as exc:
            QMessageBox.warning(self, "设置保存失败", str(exc))
            return
        self.settings = dict(dlg.values)
        self.status_file.setText(os.path.basename(self.current_file) if self.current_file else "就绪")
        self._status("设置已保存: " + written)
        self._apply_theme()
        self._apply_zoom()
        self._refresh_recent_menu()
        if self.current_file:
            self.refresh()

    def export_word(self):
        if not self.current_file:
            QMessageBox.information(self, "提示", "请先打开一个 Markdown 文件")
            return
        if self._edit_mode and self._dirty and not self._confirm_save():
            return
        default = os.path.splitext(self.current_file)[0] + ".docx"
        out, _ = QFileDialog.getSaveFileName(
            self, "导出 Word 文档", default, "Word 文档 (*.docx)"
        )
        if not out:
            return
        if not out.lower().endswith(".docx"):
            out += ".docx"
        self._status("正在导出 Word…")
        self._start_task("docx", (self.current_file, os.path.abspath(out)))

    def show_about(self):
        QMessageBox.information(
            self, "关于 MD Reader Pro",
            "基于 PySide6 + pandoc 3.15 + pandoc-crossref + citeproc\n"
            "支持 Markdown、带章节编号的右对齐公式、子图网格、论文引用跳转、"
            "大纲双向定位、实时编辑与 Word 导出。\n\n"
            "右键菜单可通过 --register / --unregister 命令行参数注册。",
        )

    def show_shortcuts(self):
        lines = [
            ("Ctrl+O", "打开 Markdown 文件"),
            ("Ctrl+S", "保存编辑内容"),
            ("Ctrl+E", "导出 Word"),
            ("Ctrl+M", "进入 / 退出编辑模式"),
            ("Ctrl+F", "查找（预览或编辑器，自动填入选中文本）"),
            ("Enter / Shift+Enter", "查找下一个 / 上一个"),
            ("F3 / Shift+F3", "查找上一个 / 下一个"),
            ("Esc", "关闭查找栏"),
            ("Ctrl+B", "显示 / 隐藏大纲"),
            ("Ctrl+,", "打开设置"),
            ("Ctrl+= / Ctrl+- / Ctrl+0", "放大 / 缩小 / 重置缩放"),
            ("F5", "重新渲染当前文档"),
            ("F11", "全屏 / 退出全屏"),
            ("Alt+Left / Alt+Right", "后退 / 前进"),
            ("Ctrl+Q", "退出程序"),
            ("输入 @", "补全论文引用与交叉引用标签"),
        ]
        text = "\n".join("%-26s %s" % (key, desc) for key, desc in lines)
        QMessageBox.information(self, "快捷键说明", text)

    # --- Context menu ------------------------------------------------------
    def _show_view_context_menu(self, pos):
        self._build_view_context_menu().exec(self.view.mapToGlobal(pos))

    def _build_view_context_menu(self):
        menu = QMenu(self)
        back = menu.addAction("后退")
        back.setEnabled(self.view.history().canGoBack())
        back.triggered.connect(self.view.back)
        fwd = menu.addAction("前进")
        fwd.setEnabled(self.view.history().canGoForward())
        fwd.triggered.connect(self.view.forward)
        menu.addSeparator()
        copy = menu.addAction("复制")
        copy.triggered.connect(
            lambda: self.view.page().triggerAction(QWebEnginePage.WebAction.Copy)
        )
        select_all = menu.addAction("全选")
        select_all.triggered.connect(
            lambda: self.view.page().triggerAction(QWebEnginePage.WebAction.SelectAll)
        )
        menu.addAction("查找…", self.toggle_find_bar, "Ctrl+F")
        menu.addSeparator()
        menu.addAction("在编辑器中打开", self.toggle_edit_mode, "Ctrl+M")
        menu.addAction("导出 Word…", self.export_word, "Ctrl+E")
        if self.current_file:
            menu.addAction("打开所在文件夹", self._open_containing_folder)
        menu.addSeparator()
        menu.addAction("放大", self.zoom_in)
        menu.addAction("缩小", self.zoom_out)
        menu.addAction("重置缩放", self.zoom_reset)
        menu.addSeparator()
        menu.addAction("设置…", self.open_settings, "Ctrl+,")
        return menu

    def _open_containing_folder(self):
        if self.current_file:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self.current_file)))

    # --- Drag & drop -------------------------------------------------------
    # QWebEngineView accepts drops by default and consumes events before they
    # reach QMainWindow. Intercept them on the view with an event filter so
    # dropping onto the reading area works the same as dropping on the frame.
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and self._handle_global_key(event):
            return True
        if obj is self.view and event.type() in (
            QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop,
        ):
            if self._handle_drop_event(event):
                return True
        return super().eventFilter(obj, event)

    def _handle_global_key(self, event):
        """Catch find shortcuts even when a QWebEngine child has focus."""
        key = event.key()
        mods = event.modifiers()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        if ctrl and key == Qt.Key.Key_F:
            self.toggle_find_bar()
            return True
        if key == Qt.Key.Key_F3 and self.find_bar.isVisible():
            self._do_find(self.find_bar.query(), self.find_bar.case_sensitive(), shift)
            return True
        if key == Qt.Key.Key_Escape and self.find_bar.isVisible():
            self._close_find_bar()
            return True
        return False

    def dragEnterEvent(self, event):
        if not self._handle_drop_event(event):
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if not self._handle_drop_event(event):
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if not self._handle_drop_event(event):
            super().dropEvent(event)

    @staticmethod
    def _md_paths_from_urls(urls):
        result = []
        for url in urls:
            if not url.isLocalFile():
                continue
            path = url.toLocalFile()
            if path.lower().endswith(MD_EXTENSIONS) and os.path.isfile(path):
                result.append(path)
        return result

    def _handle_drop_event(self, event):
        mime = event.mimeData()
        if not mime or not mime.hasUrls():
            return False
        paths = self._md_paths_from_urls(mime.urls())
        if event.type() == QEvent.Type.Drop:
            if paths:
                self.open_file(paths[0])
                if len(paths) > 1:
                    self._status(
                        "已打开 " + os.path.basename(paths[0])
                        + "（忽略其余 " + str(len(paths) - 1) + " 个文件）"
                    )
                event.acceptProposedAction()
            else:
                QMessageBox.warning(self, "不支持的文件", "请拖入 .md 或 .markdown 文件")
                event.ignore()
            return True
        if paths:
            event.acceptProposedAction()
        else:
            event.ignore()
        return True


def QTextDocumentFindFlags(case_sensitive, backward):
    from PySide6.QtGui import QTextDocument
    flags = QTextDocument.FindFlags()
    if case_sensitive:
        flags |= QTextDocument.FindFlag.FindCaseSensitively
    if backward:
        flags |= QTextDocument.FindFlag.FindBackward
    return flags
