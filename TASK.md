# MD Reader Pro 任务清单

## 第三轮迭代（已完成）
- [x] T1 设置扩展：`bib_paths`、crossref 章节/公式编号/右对齐/子图网格、主题、缩放、最近文件、窗口几何；`settings_dialog.py` 分组重构与校验
- [x] T2 渲染管线：`crossref-zh.yaml` 升级章节公式编号与 subfigGrid；`--top-level-division=chapter`、`--bibliography`、内联 CSS + 绝对图片 URL、HTML 渲染缓存
- [x] T3 补全与文献：`completion.bib_keys()` 接入设置 bib 路径并加 mtime 缓存；渲染端同步注入设置 bib
- [x] T4 大纲 ↔ 编辑器双向定位：`find_heading_line()`、编辑器居中高亮跳转、光标反向同步大纲选中
- [x] T5 界面重构：菜单栏、图标工具栏、标准快捷键、查找栏、自定义右键菜单、状态栏、QSS 主题（浅/深）、预览 CSS 美化
- [x] T6 异步渲染与性能优化：QThreadPool 后台 pandoc + token 防乱序、懒加载设置对话框
- [x] T7 打包改为 onedir：`build_exe.py` 增加 devtools 资源清理、无用 Qt 模块裁剪与 UPX 压缩，迁移旧 settings.json；README 更新
- [x] T8 验证：核心逻辑、Word 子图与章节公式 OOXML 实测、GUI 冒烟、WebEngine JS 实测、目录版 exe 冷启动 3 秒与 Word 导出端到端验证

## 第四轮：交互修复（已完成）
- [x] T9 设置对话框：改为 QScrollArea + 固定底部按钮栏，按屏幕可用尺寸限制最大宽高并允许拖动缩放；滚轮事件从 QComboBox/QSpinBox 转发到滚动区，实测滚轮滚动 60px 且选项不被误改
- [x] T10 查找修复：`QWebEngineFindTextResult` 使用 `activeMatch`/`numberOfMatches`（原 `activeMatchOrdinal` 不存在）；`Ctrl+F` 设为 ApplicationShortcut；焦点延迟设置、Esc/F3 处理、空查询清除高亮、页面加载完成后自动重试查找
- [x] T11 编辑器精简：移除顶部 5 个重复插入按钮（保留编辑菜单与右键菜单插入入口），底部状态行给出提示
- [x] T12 补全加固与验证：单一 QStringListModel 复用、应用补全后关闭弹窗并清空模型、光标移动也刷新补全状态、精确匹配时不再弹窗；实测 `[` 不触发、`[@` 弹出 113 个候选、`[@peck` 收敛到 1 个、`[@fig:` 返回 `fig:auv`、应用后写入 `[@peckUseAutonomousUnderwater2024` 且弹窗关闭
- [x] T13 构建脚本保留 `dist/MDReaderPro/settings.json`（重复构建不再丢失配置）；重新打包并端到端验证

## 第五轮：查找栏与补全弹窗修复（已完成）
- [x] T14 查找栏布局：实测原实现把 `FindBar` 放进 `QToolBar` 后 widget 未参与布局（几何仅 `100×30`，输入框被压缩、焦点丢失）。改为内容区顶部的独立 `QWidget` 容器 + `QVBoxLayout`，实测查找栏 `1130×38`、输入框 `265×26`、焦点正确落在输入框
- [x] T15 快捷键兜底：安装 `QApplication` 级 eventFilter 捕获 `Ctrl+F` / `F3` / `Shift+F3` / `Esc`，解决 WebEngine 原生子窗口吞掉 QAction 快捷键；菜单/工具栏点击同样生效。支持选中文本预填、重新打开保留查询并立即重新查找、`Enter`/`Shift+Enter` 上下项、查找状态反馈与序号防乱序
- [x] T16 补全弹窗尺寸：实测 `QCompleter` 用 `cursorRect()` 宽度当弹窗宽度导致 `(550,240,1,71)`（1 px 宽、13 px 行高）。借鉴 Qt `setPopup()` 文档与社区自适应宽度方案，自定义 `CompletionPopup(QListView)` + `showEvent` 按内容计算宽高、固定 30 px 行高 delegate、最多 12 项、宽 360–760 px；`complete()` 传入宽矩形；QSS 补齐浅/深配色。实测 `760×160`、行高 30
- [x] T17 补全内容可读性：新增 `CompletionModel`（key + 详情）与双列 delegate，右侧显示 BibTeX 标题或「交叉引用 · 图/表/公式/代码/章节」；`completion.details()` 解析 bib `title`（按 mtime 缓存）与内联文献；显式连接 popup 的 `activated` / `clicked` 并在编辑器 `keyPressEvent` 处理 `Enter`/`Tab`，实测鼠标点击、双击、Enter 三种确认方式均正确写入 `[@key` 且弹窗关闭
- [x] T18 验证与交付：offscreen 全链路 GUI 冒烟（点击查找、Ctrl+F、F3、Esc、编辑模式查找、补全前缀过滤/激活/深色主题）、`py_compile`、重新打包 onedir exe

## 第六轮：滚动联动 / Word 引用跳转 / 公式编号格式（已完成）
- [x] T19 编辑区滚动联动预览：`verticalScrollBar().valueChanged` → 40 ms 单次定时器节流 → `window.scrollTo(0, ratio * (scrollHeight - innerHeight))`，按相对位置同步；仅在分栏编辑模式且页面就绪时生效。offscreen 实测编辑区滚动至 50% 时预览 `scrollY = 49241 / 98482 = 0.50`
- [x] T20 Word 引用上标可点击跳转：导出追加 `-M link-citations=true`（citeproc 生成指向 `ref-*` 的内部链接，pandoc docx writer 同步写出 `w:bookmarkStart`）。样例导出实测 63 个 `w:anchor` 全部能匹配到书签；新增设置 `docx_citation_links`（默认开启）与「Word 导出」分组复选框，关闭后无 anchor
- [x] T21 公式编号改为 `(5-1)`：内置 `crossref-zh.yaml` 的 `chapDelim` 由 `.` 改为 `-`（图 / 表同步为国标 `5-1`）；`settings.RENDER_REVISION` 纳入渲染指纹，避免复用旧缓存 HTML 仍显示 `(1.1)`。样例 HTML 实测编号 `(1-1)`…`(1-5)`
- [x] T22 重新打包：`python build_exe.py`（PyInstaller 6.22.3 + PySide6 6.12.1）产出 `dist/MDReaderPro`（426 MB，保留用户 `settings.json`、裁剪 74 个无用 Qt 模块、UPX 压缩 13 个二进制）。打包后实测：`--export-docx` 导出的 Word 63 个引用 anchor 全部匹配书签、图编号 `1-1`…；GUI 6 秒内正常启动

## 第七轮：MPE 式滚动联动 / Word 编号断行 / 引用悬停提示（已完成）
- [x] T23 滚动联动改为 MPE 式按源码行锚定：渲染页注入 `mdreader-scroll-script`（`__mdreaderSetMap` / `__mdreaderScrollToLine` / `__mdreaderTopLine`），Python 侧把「标题 + `{#fig:}`/`{#tbl:}`/`{#eq:}`/`{#lst:}`」转成 `(源码行 → 元素 id)` 映射，标题按文档顺序与渲染大纲**位置对齐**（避免 `## 1.1 小节` / `## 2.1 小节` 同名归一化后锚错）。双向：编辑区滚动 50 ms 节流下发 `scrollToLine`；预览侧 120 ms 轮询 `__mdreaderTopLine()`（QtWebEngine 不保证派发 scroll 事件，故不用监听器），差值 >1.5 行时回写编辑器并加 180 ms 抑制回声。offscreen 实测：编辑区到第 25 行 → 预览顶行 25.0；预览滚到 4200px（顶行 4.02）→ 编辑器第 4 行
- [x] T24 Word 公式编号断行修复：pandoc-crossref 的 tableEqns 把编号写成 OMML 数学且宽度仅 792 twips（约 1.4 cm），Word 会在连字符处折成 `(1-` / `2)`。导出后重写 docx：编号单元格改为普通文本运行 + `<w:noBreakHyphen/>`、`<w:noWrap/>`，编号列加宽到 1200 twips 并从公式列等量扣减。实测 2 个编号单元格全部重写、`noBreakHyphen/noWrap` 各 2 处、grid 6720/1200、document.xml 仍可解析
- [x] T25 引用上标悬停提示：`html_hooks` 增加 `.mdreader-cite-tip` 样式与 mouseover/mouseout 逻辑，直接从 `#ref-<key>` 读取文献条目文本，定位在引用上标正下方（超出右边界时左移），多篇引用分段显示，滚动时自动隐藏。实测 hover 后提示内容为 `[1] Peck C J, … The Use of Autonomous Underwater Vehicles`，mouseout 即移除
- [x] T26 重打包并回归：`build_exe.py` 重新产出 `dist/MDReaderPro`（426 MB，裁剪 74 个 Qt 模块 + UPX 13 个二进制，保留 `settings.json`）；README/TASK 同步，`RENDER_REVISION` 升到 3 使旧缓存 HTML 重新注入新脚本。打包后实测：`--export-docx` 生成的 docx 含 2 处 `noBreakHyphen`/`noWrap` 且编号列 1200 twips；GUI 渲染出的 HTML 含滚动脚本、悬停提示样式与 `(1-1)`/`(1-2)` 编号

## 第八轮：删除预览目录 / 公式排版对齐论文模板（已完成）
- [x] T27 移除阅读视图顶部目录：`_html_output_args` 去掉 `--toc` / `--toc-depth=3`（Word 目录仍由设置里的 `docx_toc` 控制）。实测渲染页 `#TOC` 数量为 0，左侧大纲与标题锚点不受影响
- [x] T28 公式位置对齐 `samples/李令麒论文定稿20250604.docx`：该论文为「公式居中于正文宽度 + 编号右对齐到右边距」的单段落排版（编号为 OMML 内 `#` 制表）。HTML 侧把 crossref 的 90%/10% 两列表格压平（`display:block` + 编号 `position:absolute;right:0`），真实窗口实测公式中心 268 与内容区中心 (28+508)/2=268 重合、编号右边缘 508 与内容右边缘一致；Word 侧导出后把 equation 表格改写为 `居中制表位(4153) + 右对齐制表位(8306)` 的单段落（公式 `<m:oMath>` 内联、编号 `(1-1)` 用 `<w:noBreakHyphen/>`），实测 2 个公式全部转换、`<w:tbl>` 归零、document.xml 可解析

## 第九轮：引用上标宋体 / 公式三列表格（已完成）
- [x] T29 Word 引用数字上标改宋体：`_fontify_citation_superscripts` 对含 `vertAlign=superscript` 且文本为数字/括号的 run 写入 `<w:rFonts ascii/hAnsi/eastAsia/cs="宋体"/>`（已有 rFonts 直接替换、有 rStyle 时插在其后，保持 OOXML 子元素顺序）。实测样例 3 个上标 run 全部为宋体；HTML 同步加 `.citation sup{font-family:SimSun}` 规则
- [x] T30 公式改为 `杨政玉 论文定稿20250604.docx` 的三列表格：解析参考文档确认其为「2765/2765/2765 三等分无边框表格 + 左列空 + 中列公式居中 + 右列编号右对齐 + 所有 run 显式 `sz=24`」。导出后把 crossref 表格改写为 12%/76%/12% 三列无边框表格（`tblBorders` 全 none、`tblLayout fixed`），并对公式内每个 `<m:r>` 注入 `Cambria Math + sz/szCs=24`，使同一公式字母等大；编号 `(1-1)` 保留非断连字符。实测 grid `996/6314/996`、左列无文本、中列 `jc=center`、右列 `jc=right`、6 个 math run 全部 24

## 第十轮：编辑区软换行（已完成）
- [x] T31 编辑器按窗口宽度自动换行：`CodeEditor` 开启 `LineWrapMode.WidgetWidth` + `WrapAtWordBoundaryOrAnywhere`（VS Code 式，长段落折行、无横向滚动）。连带修正滚动联动：只读方向改用 `cursorForPosition(QPoint(0,0)).blockNumber()` 取“首行可见源码行”；回写方向因软换行后滚动条按折行计数、`blockBoundingGeometry` 受惰性排版影响不可靠，改为 `QTextCursor + centerCursor()` 强制排版后做最多 6 次反馈校正（`bar.value() += target - 当前首行`），并用 `QSignalBlocker` 保证临时移动光标不触发 `cursorPositionChanged`（结束后恢复原光标）。实测长段落块高 108px（6 行折行）：`_scroll_editor_to_line(30)` → 首行 30、预览顶行 30.0003；预览滚到 3600px（顶行 8.1）→ 编辑器首行 8

## 第十一轮：论文式独立编号并排图 / 构建直接删除旧产物（已完成）
- [x] T32 验证独立编号子图：对比 `samples/李令麒论文定稿20250604.docx` 的 图2.9 原图 / 图2.10 分割后（两张图各自编号、各自图名并排）与 pandoc 输出——去掉 `::: {#fig:...}` 子图分组、每张图写成独立 `{#fig:...}` 图（中间空一行）即可分别编号并独立交叉引用；同一段落多图或表格内图片 crossref 不识别，不可行
- [x] T33 HTML 并排：`preview.css` 增加 `.mdreader-fig-row / div.fig-row` 横向弹性布局；`html_hooks` 注入独立的 `mdreader-figure-script`，把相邻顶层 `<figure>` 包成一行（按图片 `width=xx%` 作为弹性占比、图片铺满各自栏宽），`.fig-row` 容器同样处理。offscreen 实测两图同一行（top 一致、左右并排）且子图网格样例不受影响（rows=0）
- [x] T34 Word 并排：`renderer._rewrite_figure_rows` 把相邻的 `CaptionedFigure + ImageCaption` 段落组改写为无边框多列表格（列宽均分正文宽度、每格一图一图名，书签按 id 配对分别保留在格内或表格外）。实测两图导出为 2 列 4153/4153 无边框表格、单元格各含图与各自图名（图 1-1 原图 / 图 1-2 分割后）、单图不合并、书签配对平衡、模板 reference-doc 同样生效；样例 2.3 导出表格/图片数与改动前一致
- [x] T35 构建脚本改为直接删除：`build_exe.py` 的旧 `dist/MDReaderPro` 与 `_trim_unused_qt()` 裁剪的 Qt 模块由「移动到 mdreader_old_/mdreader_trim_ 备份目录」改为 `shutil.rmtree` / `os.remove` 直接删除，不再在 `D:\Github` 留下备份文件夹（本地 settings.json 仍在构建前临时备份、构建后恢复）

## 第十二轮：自动补全对齐 Pandoc Citer（已完成）
- [x] T36 触发与检索规则对齐 `notZaki/PandocCiter`：触发正则改为 `(?:^|[ ;\[-])@([^\]\s]*)$`（`text@` / `(@` 不触发，`text @` / `[@` / `;@` / `-@` 触发，query 可含中文等任意非空白非 `]` 字符）；检索由「key 前缀」改为「key + author/title/journal/container-title/publisher/booktitle/year 子串」，`journaltitle`/`date` 自动映射为 journal/year；标签正则允许 `{#fig:id width=47%}` 这类带属性写法
- [x] T37 文献解析升级：自写 BibTeX 字段解析（花括号嵌套、引号、`#` 拼接、多行值、`\{` 转义去保护括号），支持 CSL `.json` 文献与 YAML `bibliography` 块列表/多行列表；交叉引用提示改为真实标题（图 alt、表题、章节标题、代码 caption、公式源码），检索同时匹配标签与标题
- [x] T38 编辑器适配：`QCompleter` 自带前缀过滤会丢弃「非 key 前缀」命中（PySide6 未暴露 `filterAcceptsRow`），改为候选模型预过滤后 `setCompletionPrefix("")` 展示全部候选，`_completion_start` 仍记录 `@` 位置用于替换。offscreen 实测：`@` 126 项、`@auto` 7 项非前缀命中可见、`@安晓宇`（author 字段）1 项且 Enter 写入 `@AnXiaoYu...`、`[@平台` 命中 3 项（标题 + 两张图 alt）、`@fig:` 5 项显示真实图名、完整 key 精确匹配时收起弹窗；触发边界 `text@` 不弹、`text @`/`[@`/`;@`/`-@` 弹、`(@` 不弹

## 第十三轮：Pandoc Citer 功能完整迁移（已完成）
- [x] T39 行内引用补全与配置：触发规则增加「前一字符为非 ASCII（中文行内 `见@fig:x` 可触发）」，邮箱 `foo@bar` 仍不触发；`completion` 支持 `citation_format`（CitationFormat，控制检索/提示/悬停字段）、`root_file`（RootFile 共享 bibliography）、`crossref_mode`（full/minimal/none）、bib 路径省略扩展名时自动尝试 `.json` / `.bib`；设置对话框新增「根文档 / 补全字段 / 交叉引用补全」；条目解析保留全部字段并记录 bib 文件与起始行号（CSL JSON 定位 `"id"` 行）
- [x] T40 行内高亮 / 悬停 / 跳转定义：`CitationHighlighter`（QSyntaxHighlighter）按 PandocCiter 语法高亮 `@key`、`[-@key]`、`[@key]` 与 `@fig:` 等标签并随明暗主题变色；悬停 `@key` / `[@key]` / 交叉引用弹出 `completion.documentation()` 文档（`Author:` / `Title:` / `Journal:` / `Container-title:` / `Year:` 等）；`Ctrl+单击` 文献引用发出 `definition_requested(file, line, key)`，主窗口用系统默认程序打开 bib 并在状态栏提示行号；`Ctrl+单击` 交叉引用跳到本文 `{#label}` 定义行并高亮
- [x] T41 实测：`见@` 触发 126 项、`见@安晓宇` 1 项、`foo@bar.com` 不触发；高亮格式命中 `@key` / `@fig:auv`（邮箱不命中）；`documentation()` 输出 Author/Title/Journal/Container-title/Year；Ctrl+单击 bib 引用发出 `(毕业.bib, 5, AnXiaoYu...)`，Ctrl+单击 `@fig:auv` 光标跳至定义行 2 并加高亮；设置对话框读写 `citation_format` / `crossref_mode` 正常；`root_file` 实测章文件可检索主文档 bib；`crossref_mode=minimal/none` 分别返回空提示与不列交叉引用；`py_compile` 全部通过

## 第十四轮：章文件相对路径基准目录（已完成）
- [x] T42 相对路径基准文件夹：新增设置 `resource_root`（渲染指纹同步纳入），设置对话框支持「选择文件夹...」（`_PathRow(directory=True)`）并校验目录存在；`renderer` 以该目录作为 pandoc 工作目录与 `--resource-path` 首选、文件所在目录作为后备，图片重写与实时渲染（stdin）同步生效；`completion` 的 YAML `bibliography` 解析同样兼容基准目录。实测章文件 `D:\PDF-OCR\本科生毕业论文（设计）\20_写作\chapters\2.3_AUV设备与侧扫声呐工作原理.md`：设置基准为论文根目录后 HTML 5 张图片全部解析、29 处引用渲染、129 条补全 key（未设置时 0 条），Word 导出成功，原 samples 样例回归正常
