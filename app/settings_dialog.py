"""Settings dialog for pandoc, bibliography, crossref, CSL, appearance and Word export."""
import os

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from . import settings as app_settings


class _PathRow(QWidget):
    """Line edit plus a '浏览...' button for choosing one or more local files."""

    def __init__(self, parent, placeholder="", file_filter="所有文件 (*)", multiple=False,
                 directory=False):
        super().__init__(parent)
        self.file_filter = file_filter
        self.multiple = multiple
        self.directory = directory
        self.edit = QLineEdit(self)
        self.edit.setPlaceholderText(placeholder)
        self.edit.setMinimumWidth(300)
        btn = QPushButton("添加..." if multiple else ("选择文件夹..." if directory else "浏览..."), self)
        btn.clicked.connect(self._browse)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.edit, 1)
        row.addWidget(btn)
        if multiple:
            clear = QPushButton("清空", self)
            clear.clicked.connect(lambda: self.edit.setText(""))
            row.addWidget(clear)

    def _browse(self):
        current = self.edit.text().strip()
        if self.directory:
            start_dir = current if current and os.path.isdir(current) else ""
            chosen = QFileDialog.getExistingDirectory(self, "选择文件夹", start_dir)
            if chosen:
                self.edit.setText(os.path.abspath(chosen))
            return
        existing = app_settings.split_paths(current) if self.multiple else []
        start_dir = (
            os.path.dirname(existing[-1]) if existing
            else (os.path.dirname(current) if current and os.path.isfile(current) else "")
        )
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择文件", start_dir, self.file_filter
        )
        if not paths:
            return
        abs_paths = [os.path.abspath(p) for p in paths]
        if self.multiple:
            merged = existing + [p for p in abs_paths if p not in existing]
            self.edit.setText(";".join(merged))
        else:
            self.edit.setText(abs_paths[0])

    def value(self):
        return self.edit.text().strip()

    def set_value(self, text):
        self.edit.setText(text or "")


class SettingsDialog(QDialog):
    """Scrollable, resizable settings dialog bounded by the available screen geometry."""

    def __init__(self, current_settings=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("设置 — MD Reader Pro")
        self.setSizeGripEnabled(True)
        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else None
        max_w = max(560, (avail.width() - 80) if avail else 900)
        max_h = max(400, (avail.height() - 120) if avail else 700)
        self.setMinimumWidth(min(560, max_w))
        self.setMaximumWidth(max_w)
        self.setMaximumHeight(max_h)
        self._values = dict(app_settings.DEFAULTS)
        self._values.update(current_settings or app_settings.load())

        # Everything above the button row lives inside a scroll area so the
        # dialog never grows beyond the screen and the wheel always scrolls.
        content = QWidget(self)
        form_root = QVBoxLayout(content)
        form_root.setContentsMargins(4, 4, 10, 4)
        form_root.setSpacing(10)

        # --- 渲染引擎 ---
        engine = QGroupBox("渲染引擎", content)
        form = QFormLayout(engine)
        self.pandoc_row = _PathRow(content, "留空则使用内置 pandoc", "可执行文件 (*.exe);;所有文件 (*)")
        self.crossref_enabled = QCheckBox("启用 pandoc-crossref（图 / 表 / 式交叉引用）", content)
        self.crossref_row = _PathRow(content, "留空则使用内置 pandoc-crossref", "可执行文件 (*.exe);;所有文件 (*)")
        self.crossref_yaml_row = _PathRow(content, "留空则使用内置配置（可在下方自定义章节/公式/子图）", "YAML 文件 (*.yaml *.yml);;所有文件 (*)")
        self.resource_root_row = _PathRow(
            content,
            "留空则相对于 Markdown 文件所在目录（章文件在子目录时选论文根目录）",
            directory=True,
        )
        self.resource_root_row.setToolTip(
            "相对路径基准文件夹：pandoc 在此目录下运行并优先从这里解析图片、\n"
            "bibliography、csl、crossrefYaml 等相对路径；文件所在目录作为后备。\n"
            "例如章节位于 chapters/ 下，而引用的资源写成 20_写作/assets/... 或 00_配置/毕业.bib 时，"
            "选择论文根目录即可。"
        )
        form.addRow("pandoc 路径:", self.pandoc_row)
        form.addRow(self.crossref_enabled)
        form.addRow("crossref 路径:", self.crossref_row)
        form.addRow("crossref 语言 YAML:", self.crossref_yaml_row)
        form.addRow("相对路径基准:", self.resource_root_row)
        form_root.addWidget(engine)

        # --- 参考文献与引用 ---
        cite_box = QGroupBox("参考文献与引用", content)
        cite_form = QFormLayout(cite_box)
        self.bib_row = _PathRow(
            content, "添加 .bib 文件供 @ 补全与引用解析（多个用 ; 分隔）",
            "BibTeX 文件 (*.bib);;所有文件 (*)", multiple=True,
        )
        self.csl_mode = QComboBox(content)
        self.csl_mode.addItem("跟随文档 YAML（未指定则用内置 GB/T 7714）", app_settings.CSL_DOCUMENT)
        self.csl_mode.addItem("始终使用内置 GB/T 7714", app_settings.CSL_BUILTIN)
        self.csl_mode.addItem("始终使用自定义 CSL 文件", app_settings.CSL_CUSTOM)
        self.csl_row = _PathRow(content, "选择 .csl 文件", "CSL 样式 (*.csl);;所有文件 (*)")
        self.root_file_row = _PathRow(
            content, "含 bibliography 的主文档（章文件可共用，对应 PandocCiter.RootFile）",
            "Markdown (*.md *.markdown);;所有文件 (*)",
        )
        self.citation_format = QLineEdit(content)
        self.citation_format.setPlaceholderText(
            "author, title, journal, container-title, publisher, booktitle, year"
        )
        self.citation_format.setToolTip(
            "对应 PandocCiter.CitationFormat：@ 补全检索、候选提示与悬停文档使用的 BibTeX 字段（英文逗号分隔）"
        )
        self.crossref_mode = QComboBox(content)
        self.crossref_mode.addItem("完整（显示图名 / 表题 / 章节标题 / 公式）", "full")
        self.crossref_mode.addItem("仅标签（不解析标题）", "minimal")
        self.crossref_mode.addItem("不提示交叉引用", "none")
        self.citation_jump = QCheckBox("点击数字引用上标跳转到对应参考文献", content)
        cite_form.addRow("默认 BibTeX:", self.bib_row)
        cite_form.addRow("样式来源:", self.csl_mode)
        cite_form.addRow("自定义 CSL:", self.csl_row)
        cite_form.addRow("根文档:", self.root_file_row)
        cite_form.addRow("补全字段:", self.citation_format)
        cite_form.addRow("交叉引用补全:", self.crossref_mode)
        cite_form.addRow(self.citation_jump)
        form_root.addWidget(cite_box)

        # --- 交叉引用与公式 ---
        xref_box = QGroupBox("交叉引用与公式编号（内置配置）", content)
        xref_form = QFormLayout(xref_box)
        self.crossref_chapters = QCheckBox("公式 / 图表编号自动带章节号（如 2.3-1）", content)
        self.chapters_depth = QSpinBox(content)
        self.chapters_depth.setRange(1, 3)
        self.chapters_depth.setToolTip("标题层级：1 = 一级标题，2 = 一/二级标题")
        self.auto_eqn_labels = QCheckBox("所有展示公式自动编号（autoEqnLabels）", content)
        self.equation_right_align = QCheckBox("公式编号右对齐（tableEqns）", content)
        self.subfig_grid = QCheckBox("子图网格排版（Word 与 HTML 启用 a/b 子图标签）", content)
        xref_form.addRow(self.crossref_chapters)
        xref_form.addRow("章节编号层级:", self.chapters_depth)
        xref_form.addRow(self.auto_eqn_labels)
        xref_form.addRow(self.equation_right_align)
        xref_form.addRow(self.subfig_grid)
        note = QLabel("若上方指定了自定义 crossref YAML，则完全以该文件为准。", content)
        note.setStyleSheet("color: #6b7280; font-size: 11px;")
        xref_form.addRow(note)
        form_root.addWidget(xref_box)

        # --- 外观 ---
        ui_box = QGroupBox("界面与外观", content)
        ui_form = QFormLayout(ui_box)
        self.theme = QComboBox(content)
        self.theme.addItem("浅色主题", app_settings.THEME_LIGHT)
        self.theme.addItem("深色主题", app_settings.THEME_DARK)
        self.theme.addItem("跟随系统", app_settings.THEME_SYSTEM)
        self.zoom = QSpinBox(content)
        self.zoom.setRange(50, 250)
        self.zoom.setSuffix(" %")
        ui_form.addRow("主题:", self.theme)
        ui_form.addRow("预览缩放:", self.zoom)
        form_root.addWidget(ui_box)

        # --- Word 导出 ---
        docx_box = QGroupBox("Word 导出", content)
        docx_form = QFormLayout(docx_box)
        self.ref_doc_row = _PathRow(content, "留空则使用 pandoc 默认样式", "Word 模板 (*.docx);;所有文件 (*)")
        self.docx_toc = QCheckBox("导出时插入目录 (--toc)", content)
        self.docx_number_sections = QCheckBox("自动章节编号 (--number-sections)", content)
        self.docx_citation_links = QCheckBox("引用上标可点击跳转到参考文献 (link-citations)", content)
        docx_form.addRow("Word 模板:", self.ref_doc_row)
        docx_form.addRow(self.docx_toc)
        docx_form.addRow(self.docx_number_sections)
        docx_form.addRow(self.docx_citation_links)
        form_root.addWidget(docx_box)

        hint = QLabel(
            "配置文件: " + app_settings.portable_path() + "\n"
            "若程序目录不可写，将自动保存在 APPDATA 目录。修改设置后当前文档会自动重新渲染。",
            content,
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #6b7280; font-size: 11px;")
        form_root.addWidget(hint)
        form_root.addStretch(1)

        scroll = QScrollArea(self)
        scroll.setObjectName("SettingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setWidget(content)
        self.scroll = scroll

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        reset = QPushButton("恢复默认", self)
        reset.clicked.connect(self._reset_defaults)
        buttons.addButton(reset, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)
        root.addWidget(scroll, 1)
        root.addWidget(buttons)

        self.resize(min(720, max_w), min(620, max_h))
        # Combo boxes / spin boxes consume wheel events by default; forward
        # them to the scroll area's viewport so the wheel always scrolls.
        for widget in self.findChildren(QWidget):
            if isinstance(widget, (QComboBox, QSpinBox)):
                widget.installEventFilter(self)
        self._load(self._values)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Wheel and isinstance(obj, (QComboBox, QSpinBox)):
            QApplication.sendEvent(self.scroll.viewport(), event)
            return True
        return super().eventFilter(obj, event)

    def _load(self, values):
        self.pandoc_row.set_value(values.get("pandoc_exe", ""))
        self.crossref_enabled.setChecked(bool(values.get("crossref_enabled", True)))
        self.crossref_row.set_value(values.get("crossref_exe", ""))
        self.crossref_yaml_row.set_value(values.get("crossref_yaml", ""))
        self.resource_root_row.set_value(values.get("resource_root", ""))
        self.bib_row.set_value(values.get("bib_paths", ""))
        self.root_file_row.set_value(values.get("root_file", ""))
        self.citation_format.setText(
            values.get("citation_format", app_settings.DEFAULTS["citation_format"])
        )
        mode = values.get("crossref_mode", "full")
        idx = self.crossref_mode.findData(mode)
        self.crossref_mode.setCurrentIndex(idx if idx >= 0 else 0)
        self.crossref_chapters.setChecked(bool(values.get("crossref_chapters", True)))
        self.chapters_depth.setValue(int(values.get("crossref_chapters_depth", 1)))
        self.auto_eqn_labels.setChecked(bool(values.get("crossref_auto_eqn_labels", True)))
        self.equation_right_align.setChecked(bool(values.get("equation_right_align", True)))
        self.subfig_grid.setChecked(bool(values.get("crossref_subfig_grid", True)))
        mode = values.get("csl_mode", app_settings.CSL_DOCUMENT)
        idx = self.csl_mode.findData(mode)
        self.csl_mode.setCurrentIndex(idx if idx >= 0 else 0)
        self.csl_row.set_value(values.get("csl_path", ""))
        self.citation_jump.setChecked(bool(values.get("citation_jump_enabled", True)))
        theme = values.get("theme", app_settings.THEME_LIGHT)
        idx = self.theme.findData(theme)
        self.theme.setCurrentIndex(idx if idx >= 0 else 0)
        self.zoom.setValue(int(values.get("zoom", 100)))
        self.ref_doc_row.set_value(values.get("docx_reference_doc", ""))
        self.docx_toc.setChecked(bool(values.get("docx_toc", False)))
        self.docx_number_sections.setChecked(bool(values.get("docx_number_sections", False)))
        self.docx_citation_links.setChecked(bool(values.get("docx_citation_links", True)))

    def _reset_defaults(self):
        self._load(app_settings.DEFAULTS)

    def _collect(self):
        return {
            "pandoc_exe": self.pandoc_row.value(),
            "crossref_enabled": self.crossref_enabled.isChecked(),
            "crossref_exe": self.crossref_row.value(),
            "crossref_yaml": self.crossref_yaml_row.value(),
            "crossref_chapters": self.crossref_chapters.isChecked(),
            "crossref_chapters_depth": self.chapters_depth.value(),
            "crossref_auto_eqn_labels": self.auto_eqn_labels.isChecked(),
            "equation_right_align": self.equation_right_align.isChecked(),
            "crossref_subfig_grid": self.subfig_grid.isChecked(),
            "bib_paths": self.bib_row.value(),
            "resource_root": self.resource_root_row.value(),
            "root_file": self.root_file_row.value(),
            "citation_format": self.citation_format.text().strip(),
            "crossref_mode": self.crossref_mode.currentData(),
            "csl_mode": self.csl_mode.currentData(),
            "csl_path": self.csl_row.value(),
            "citation_jump_enabled": self.citation_jump.isChecked(),
            "docx_reference_doc": self.ref_doc_row.value(),
            "docx_toc": self.docx_toc.isChecked(),
            "docx_number_sections": self.docx_number_sections.isChecked(),
            "docx_citation_links": self.docx_citation_links.isChecked(),
            "theme": self.theme.currentData(),
            "zoom": self.zoom.value(),
            "recent_files": self._values.get("recent_files", []),
            "window_geometry": self._values.get("window_geometry", ""),
        }

    def _accept(self):
        values = self._collect()
        checks = []
        if values["pandoc_exe"]:
            checks.append(("pandoc", values["pandoc_exe"]))
        if values["crossref_enabled"] and values["crossref_exe"]:
            checks.append(("pandoc-crossref", values["crossref_exe"]))
        if values["crossref_yaml"]:
            checks.append(("交叉引用语言文件", values["crossref_yaml"]))
        if values["resource_root"] and not os.path.isdir(values["resource_root"]):
            QMessageBox.warning(
                self, "路径无效", "相对路径基准文件夹不存在:\n" + values["resource_root"]
            )
            return
        if values["root_file"]:
            checks.append(("根文档", values["root_file"]))
        if values["csl_mode"] == app_settings.CSL_CUSTOM and values["csl_path"]:
            checks.append(("CSL 文件", values["csl_path"]))
        if values["docx_reference_doc"]:
            checks.append(("Word 模板", values["docx_reference_doc"]))
        for label, path in checks:
            if not os.path.isfile(path):
                QMessageBox.warning(self, "路径无效", label + " 不存在:\n" + path)
                return
        for bib in app_settings.split_paths(values["bib_paths"]):
            if not os.path.isfile(bib):
                QMessageBox.warning(self, "路径无效", "BibTeX 文件不存在:\n" + bib)
                return
        self.values = values
        self.accept()
