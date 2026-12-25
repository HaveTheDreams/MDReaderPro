# MD Reader Pro 第三轮迭代设计方案

基于前两轮已交付能力（拖放修复、设置系统、大纲 Dock、自定义 CSL/Word 导出、引用跳转、分栏编辑与实时渲染、@ 补全）。

## 1. 需求拆解

| # | 需求 | 实现要点 |
| --- | --- | --- |
| 1 | 可设置 bib 文件路径，让论文引用自动补全可用 | 设置新增「默认 BibTeX 文件」（支持 `;` 分隔多项、浏览选择）；补全候选 = 文档 YAML 声明 + 设置中的 bib；渲染时自动追加 `--bibliography`，无 YAML 也能解析引用。bib key 解析按 `(路径, mtime, size)` 缓存，避免每次按键重读大文件 |
| 2 | 大纲跳转时编辑器同步跳转到同一位置 | 点击大纲标题 → 预览滚动 + 编辑器定位到对应 Markdown 标题行并居中高亮；标题匹配支持 pandoc slug、规范化文本、`{#id}` 兜底；编辑器光标移动时也反向同步大纲选中项 |
| 3 | Word 渲染子图不可用修复 | 内置 crossref 配置打开 `subfigGrid: true`（官方子图网格方案）：Word 导出生成两列表格 + 每图 `a`/`b` 子图编号 + 总 caption；HTML 同步受益，CSS 去边框美化 |
| 4 | 内置 pandoc-crossref 公式编号带章节且右对齐 | 内置 `crossref-zh.yaml` 升级：`chapters: true`、`chaptersDepth: 1`、`autoEqnLabels: true`、`tableEqns: true`；渲染追加 `--top-level-division=chapter`；Word 默认表格右对齐编号，HTML 表格 CSS 去边框 + 公式居中 / 编号右对齐；设置中可开关与调章节深度 |
| 5 | 顶层按钮 / 快捷键 / 右键 / CSS 美观 / 大小与打开速度 | 借鉴 GitHub 开源项目（见 §2）重构菜单栏、图标工具栏、标准快捷键、自定义右键菜单、查找栏、主题与 QSS、渲染缓存与精简 HTML、异步渲染、打包布局优化 |

## 2. GitHub 开源参考（已调研）

| 仓库 | 借鉴点 |
| --- | --- |
| [lierdakil/pandoc-crossref](https://github.com/lierdakil/pandoc-crossref) `docs/index.md` | `subfigGrid` 子图表格、`chapters`/`chaptersDepth`/`autoEqnLabels`/`tableEqns` 章节公式编号与右对齐（官方默认 `eqnBlockTemplate` 已含右对齐单元格）、`--top-level-division=chapter` |
| [OffLine911/MarkView](https://github.com/OffLine911/MarkView) | 图标 + 文字工具栏、Ctrl+O/F/B/+/-/0/F11 快捷键表、自定义右键菜单、缩放与最近文件 |
| [NeleBiH/NZ-MDmaster](https://github.com/NeleBiH/NZ-MDmaster) | 菜单栏（文件/编辑/视图/帮助）、亮/暗主题 CSS 变量、状态栏字数统计、Alt+Left/Right 导航、F5 重新加载 |
| [berkacunas/Glyph](https://github.com/berkacunas/Glyph) | 外部 CSS 驱动的预览样式、独立样式配置、查找与导出分离 |
| [notolog/notolog-editor](https://github.com/notolog/notolog-editor) | 编辑器外观主题与自适应行号 / 平滑交互思路 |

保持自研实现，不引入新 Python 依赖，避免许可与体积负担。

## 3. 关键实测结论

1. 当前 `--embed-resources` 使示例 HTML 达 **3.3 MB**；改为内联 CSS + 将图片相对路径重写为绝对 `file:///` URL 后可降至约 **60 KB**，显著降低加载耗时。
2. 默认 `tableEqns: true` 在 Word 中生成两列表格：公式居中、`(1.1)` 编号单元格 `<w:jc w:val="right"/>`，无需自定义 raw OOXML 模板（避免重复 `<w:pPr>` 兼容风险）；在 HTML 中生成 90%/10% 两列表格且右对齐，配合 CSS 即可无边框美化。
3. `subfigGrid: true` 在 Word 中生成 `FigureTable` + 子图 `CaptionedFigure` 与 `a`/`b` 的 `ImageCaption`，修复此前两张图挤在同一段、无子图标签的问题。
4. `chapters: true` 对图/表/式统一按章编号（如 `1.1`、`1.2`），如需只影响公式 pandoc-crossref 无独立开关；通过设置开关可随时恢复原编号。
5. `QWebEnginePage.findText(text, flags, callback)` 在当前 PySide6/QtWebEngine 中可用，支持实现查找栏。

## 4. 方案设计

### 4.1 配置扩展（`app/settings.py`, `app/settings_dialog.py`）
新增键（全部带默认值兼容旧 settings.json）：
- `bib_paths: str` — 默认 BibTeX 文件，多个用 `;` 分隔
- `crossref_chapters: bool = True`、`crossref_chapters_depth: int = 1`
- `crossref_auto_eqn_labels: bool = True`、`equation_right_align: bool = True`、`crossref_subfig_grid: bool = True`
- `theme: "light" | "dark"`、`zoom: int = 100`、`recent_files: list[str]`、`window_geometry: str`

设置对话框重排为 4 组：渲染引擎、参考文献（BibTeX 路径 + CSL + 引用跳转开关）、交叉引用与公式（章节编号/深度/自动公式编号/右对齐/子图网格/crossref YAML）、界面与外观（主题、缩放、最近文件清空）与 Word 导出。

### 4.2 渲染管线（`app/renderer.py`, `app/html_hooks.py`, `assets/crossref-zh.yaml`）
- `_crossref_yaml_arg(settings)`：未指定自定义 `crossref_yaml` 时，以内置 YAML 为基准叠加设置项，写入缓存 `crossref-resolved.yaml` 并传 `-M crossrefYaml=...`；指定自定义 YAML 时完全尊重用户文件。
- `crossref_chapters` 为真时追加 `--top-level-division=chapter`。
- `--bibliography` 追加设置中的 bib 路径（与 YAML 中已有路径去重）。
- 移除 `--embed-resources` 与 `--css`；`html_hooks.apply(html_path, settings, md_dir)` 负责：
  - 内联 CSS（含主题变量、公式表格无边框、子图网格美化、打印样式）
  - 将相对 `img src` 重写为绝对 `file:///` URL
  - 引用上标跳转脚本（沿用）+ 代码块复制按钮 + 公式表格 class 标记
- **HTML 渲染缓存**：键为 `(md_path, mtime_ns, settings_fingerprint)`，命中则直接返回已注入 hooks 的缓存 HTML，秒开重复文档；设置保存即改变 fingerprint 自动失效。

### 4.3 大纲 ↔ 编辑器双向定位（`app/editor.py`, `app/window.py`）
- `completion`/`editor` 中新增 `find_heading_line(md_text, heading)`：规范化标题文本（去 Markdown 标记、去行首编号、去 `{#id}`），按 pandoc slug 与文本双重匹配 `^#{1,6}\s+`。
- `EditorPanel.jump_to_heading(heading)`：移动光标到标题行首、`setCenterCursor(True)`、临时行高亮（1.5 s）。
- `MainWindow._jump_to_heading()` 同时触发预览跳转与编辑器定位；编辑器 `cursorPositionChanged` 经 debounce 反向同步大纲选中项（不触发跳转，避免循环）。

### 4.4 界面与交互（`app/window.py`, `app/ui_style.py`, `app/theme.css`）
- 菜单栏：文件（打开/最近文件/保存/导出 Word/退出）、编辑（编辑预览切换/查找/插入引用与图表示例）、视图（大纲/缩放/主题/全屏/重新渲染）、帮助（快捷键/关于）。
- 工具栏：标准图标 + 文字（打开、保存、编辑、查找、大纲、缩放 -/百分比/+、导出 Word、设置、关于），tooltip 标注快捷键；随主题应用 QSS。
- 快捷键：`Ctrl+O` 打开、`Ctrl+S` 保存、`Ctrl+M` 编辑切换、`Ctrl+F` 查找、`Ctrl+E` 导出 Word、`Ctrl+B` 大纲、`Ctrl+,` 设置、`Ctrl+/-/0` 缩放、`F5` 重新渲染、`F11` 全屏、`Ctrl+Q` 退出、`Alt+Left/Right` 后退/前进、`Esc` 关闭查找栏。
- 查找栏：作为**内容区顶部的独立 `QWidget` 容器**（`QVBoxLayout` 中位于 splitter 上方），不放入 `QToolBar`；`QLineEdit` + 区分大小写 + 上一个/下一个 + 状态 + 关闭。阅读视图调用 `page().findText`，编辑视图调用 `QPlainTextEdit.find`。`QApplication` 级 eventFilter 兜底捕获 `Ctrl+F`/`F3`/`Esc`，避免 WebEngine 原生子窗口吞快捷键；打开时预填选中文本，重新打开保留查询并重新高亮。
- 补全弹窗：`QCompleter.setPopup(CompletionPopup)` 自定义 `QListView`，`showEvent` 按内容自适应宽度（360–760 px）、30 px 行高 delegate、最多 12 项；`complete()` 传入宽矩形避免 Qt 用 1 px 的 `cursorRect()` 宽度。候选为 `(key, detail)` 双列：bib 标题或交叉引用类型；显式连接 popup `activated`/`clicked` 并处理 `Enter`/`Tab`，兼容 QCompleter 不转发自定义 popup 信号的情况。
- 自定义右键菜单（阅读区）：返回/前进、复制/全选、查找、在编辑器中打开、打开所在文件夹、导出 Word、缩放、设置；编辑区右键扩展「插入」子菜单。
- 状态栏：当前文件、标题数、字数/字符数、缩放百分比、保存状态。
- 外观：现代扁平 QSS（浅色/深色）+ 预览 CSS 变量体系，改进标题层级、表格三线表、代码块、引用、公式、脚注、TOC、子图与响应式宽度。
- 异步渲染：`QRunnable` + `QThreadPool` 后台执行 pandoc，避免打开/实时渲染阻塞 UI；通过 token 丢弃过期结果。

### 4.5 启动速度与体积
- 缓存命中免 pandoc；HTML 从 ~3.3 MB 降至 ~60 KB；懒加载设置对话框与编辑面板；异步渲染防界面卡死。
- 打包布局二选一（用户确认）：
  - **onedir（推荐）**：`dist/MDReaderPro/MDReaderPro.exe` + `pandoc/` + `assets/`，冷启动约 2–3 s（onefile 每次需解压 ~360 MB 耗时 ~15 s），总体积更小。
  - **onefile**：保持单个 `dist/MDReaderPro.exe`，便携但冷启动仍约 15 s。

## 5. 风险与应对

| 风险 | 应对 |
| --- | --- |
| `chapters: true` 改变图/表编号样式 | 默认开启但设置可一键关闭；文档自带 `crossrefYaml` 时完全按文档 |
| 大 bib 文件导致补全卡顿 | 按 `(路径, mtime, size)` 缓存 key；候选上限 120 |
| `file:///` 图片被 WebEngine 拦截 | 使用 `Path.as_uri()` 生成规范 URL，必要时启用 `LocalContentCanAccessFileUrls` |
| 异步渲染快速连续输入导致结果乱序 | 递增 token，回调中校验 token 是否最新 |
| 重复 `<w:pPr>` 等 OOXML 风险 | 采用 pandoc-crossref 官方默认 `tableEqns` 表格模板，不注入自定义 raw OOXML |
| 打包后资源路径 | `paths.app_dir()` 兼容源码与 frozen，onedir 下 `sys._MEIPASS` 即 exe 所在目录 |

## 6. 验收标准

1. 设置 bib 路径后，无 YAML `bibliography` 的文档也能 `@` 补全文献 key 并正确渲染引用。
2. 点击大纲标题，预览与编辑器同时定位到对应位置，编辑器高亮该标题行。
3. Word 导出含子图的两列表格与 `a`/`b` 子图标签；公式编号带章节且右对齐（HTML 与 Word 均验证）。
4. 工具栏/菜单/快捷键/右键菜单、查找栏、主题切换、缩放均可用；视觉与交互明显改善。
5. HTML 体积显著下降、重复打开命中缓存、冷启动与渲染不阻塞 UI；打包产物启动验证通过。

## 7. 文件变更清单

- 新增：`app/ui_style.py`、`app/findbar.py`（或并入 window.py）、`assets/theme.css`（可选）
- 修改：`app/settings.py`、`app/settings_dialog.py`、`app/renderer.py`、`app/html_hooks.py`、`app/completion.py`、`app/editor.py`、`app/outline.py`、`app/window.py`、`assets/preview.css`、`assets/crossref-zh.yaml`、`main.py`、`build_exe.py`、`README.md`、`DESIGN.md`、`TASK.md`
