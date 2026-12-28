# MD Reader Pro

基于 Python (PySide6) + pandoc 的 Markdown 阅读与编辑器，离线支持 LaTeX 公式、带章节编号的右对齐公式、pandoc-crossref 交叉引用与子图网格、BibTeX/CSL 论文引用，提供大纲双向定位、实时编辑渲染、查找、主题切换与 Word (.docx) 导出。

## 目录结构

| 路径 | 说明 |
| --- | --- |
| `main.py` | 程序入口（命令行打开、导出 Word 与右键菜单开关） |
| `app/renderer.py` | pandoc 渲染管线（文件 / 内存文本 → HTML、DOCX）、crossref 配置合成与渲染缓存 |
| `app/window.py` | PySide6 主窗口（菜单栏、工具栏、快捷键、右键菜单、查找、大纲、分栏编辑、异步渲染） |
| `app/editor.py` | Markdown 编辑器、`@` 补全、行内引用高亮 / 悬停 / Ctrl+单击定义、标题行定位与行高亮 |
| `app/completion.py` | Pandoc Citer 风格文献补全与悬停文档：BibTeX / CSL JSON 字段解析（含 mtime 缓存）、子串检索、pandoc-crossref 标签标题解析与官方语法模板 |
| `app/html_hooks.py` | 内联 CSS、绝对图片 URL、引用上标跳转、公式表格与代码复制按钮 |
| `app/outline.py` | 可停靠大纲树 |
| `app/settings.py` / `app/settings_dialog.py` | 设置持久化与分组设置对话框 |
| `app/ui_style.py` / `app/findbar.py` | 浅色 / 深色 QSS 主题与查找栏 |
| `app/registry.py` / `app/paths.py` | Windows 右键菜单注册、源码与打包资源路径解析 |
| `assets/preview.css` | 阅读视图样式（GitHub 风格，含浅/深色变量、公式与子图美化） |
| `assets/crossref-zh.yaml` | 内置中文交叉引用与章节公式 / 子图网格配置 |
| `assets/*.csl` | 默认 GB/T 7714—2015 引用样式 |
| `pandoc/` | pandoc 3.15 与 pandoc-crossref.exe（二进制未入库，见下） |
| `build_exe.py` | 一键生成 onedir 目录版 |
| `samples/` | 示例论文章节（含 bib、CSL、图片、Word 模板，未入库） |

> 仓库不包含 `pandoc/` 下的 `pandoc.exe`、`pandoc-crossref.exe` 与 `samples/` 示例文档：前者超出 GitHub 单文件体积限制，后者为本地论文学术素材。编译打包前请自行把对应 Windows 可执行文件放入 `pandoc/`。

## 构建与运行

```bash
pip install -r requirements.txt
python build_exe.py
```

产物为 **目录版**：`dist/MDReaderPro/MDReaderPro.exe`（同目录含 `pandoc/` 与 `assets/`）。相比之前的单文件 exe（约 278 MB、每次启动需解压约 15 秒），目录版冷启动约 2–3 秒、主程序仅约 2 MB，且保留便携性（整个 `MDReaderPro` 文件夹可一起拷贝）。重复构建时 `build_exe.py` 会保留 `dist/MDReaderPro/settings.json`；若从旧版单文件升级，会自动把 `dist/settings.json` 迁移到新目录。

命令行用法：

```bash
dist\MDReaderPro\MDReaderPro.exe "D:\path\to\file.md"
dist\MDReaderPro\MDReaderPro.exe --export-docx "file.md" -o "out.docx"
dist\MDReaderPro\MDReaderPro.exe --register       # 注册 .md 右键菜单
dist\MDReaderPro\MDReaderPro.exe --unregister     # 取消右键菜单
```

## 使用方式

1. **打开 .md**：拖入 `.md` / `.markdown` / `.mdown` 文件到窗口任意位置（含阅读区），或 `Ctrl+O`，或命令行传入路径。支持中文与空格路径；「文件 → 最近文件」保留最近 10 个文档。
   > 若以「管理员身份运行」启动 exe，Windows UIPI 会阻止普通权限资源管理器拖入，请正常双击启动。
2. **大纲双向定位**：左侧大纲按标题层级展示，点击条目即滚动到预览对应位置并高亮；**编辑模式下编辑器同时定位到对应 Markdown 标题行并居中高亮**。反之，编辑时移动光标到大纲对应标题也会同步选中。`Ctrl+B` 切换大纲。阅读视图不再在正文开头生成 HTML 目录（与左侧大纲重复）。
3. **引用跳转**：点击正文中蓝色虚线下划线的数字引用上标，滚动并高亮文末对应参考文献；**鼠标悬停引用上标时，下方弹出被引文献的完整条目**（多条引用逐条列出）；可在设置中关闭跳转。
4. **编辑与实时渲染**：`Ctrl+M` 进入左编辑、右预览分栏；编辑器**按窗口宽度自动换行**（VS Code 式软换行，`WrapAtWordBoundaryOrAnywhere`，不出现横向滚动条）；修改后约 0.5 秒自动后台渲染（不阻塞界面），`Ctrl+S` 原子写保存；支持 `Ctrl+F` 查找、编辑区右键插入模板、未保存提示。**编辑区与渲染区按源码行双向同步滚动**（与 Markdown Preview Enhanced 类似：以标题、`{#fig:}` / `{#tbl:}` / `{#eq:}` / `{#lst:}` 为锚点做分段线性插值，滚动编辑区会带着预览走，滚动预览也会定位编辑器；软换行下按“首行可见源码行”换算，长段落换行不会错位）。
   - 输入 `@` 弹出补全，完整对齐 VS Code 扩展 **Pandoc Citer**：`@` 位于行首或空格 / `[` / `;` / `-` 之后触发，中文行内紧邻正文（如 `见@fig:x`）同样触发；`text@` 仍不触发以保护邮箱。`@` 后可输入任意非空白、非 `]` 的检索词，按**子串**匹配文献 key 以及设置中的「补全字段」（默认 `author` / `title` / `journal` / `container-title` / `publisher` / `booktitle` / `year`，`journaltitle`、`date` 自动映射），也可匹配 pandoc-crossref 标签及其图名 / 表题 / 章节标题；文献来自文档 YAML `bibliography`（支持单路径、内联列表、多行 / 块列表）、**根文档 `RootFile`** 与设置中的默认 BibTeX / CSL JSON 文件（配置路径漏写扩展名时自动尝试 `.json` / `.bib`）；选中后原地替换为 `@key`（`[@` 保持 `[` 前缀）。单独输入 `[` 不触发补全。
   - 候选框为自适应宽度的双列列表（360–760 px、行高 30 px、最多 12 项）：左侧 `@key`，右侧显示 BibTeX 标题（无标题时显示作者 / 期刊）或交叉引用的真实图名 / 表题 / 章节标题 / 公式；`↑`/`↓` 选择，`Enter` / `Tab` 或鼠标点击/双击确认，`Esc` 收起。输入 `[@fig:` 等类型前缀时只显示对应类型的标签。
   - **行内引用高亮 / 悬停 / 跳转定义**：编辑器把行内 `@key`、`[-@key]`、`[@key]` 与 `@fig:` / `@tbl:` / `@eq:` / `@lst:` / `@sec:` 标签按 Pandoc Citer 语法规则高亮（随浅 / 深色主题变色）；鼠标悬停在 `@key` / `[@key]` 上弹出该文献的完整字段（`Author:` / `Title:` / `Journal:` / `Year:` 等，按「补全字段」顺序），悬停交叉引用显示图名 / 表题 / 章节标题；`Ctrl+单击` 文献引用打开 bib 文件对应条目（状态栏提示第几行），`Ctrl+单击` 交叉引用跳到本文 `{#label}` 定义行并高亮。
   - 「编辑 → 插入 pandoc-crossref」菜单与**编辑区右键菜单**可插入引用、图、表、式、代码模板，自动生成不重复标签（编辑器顶部不再放置重复按钮）。
   - 实时渲染通过 stdin 传给 pandoc，不写临时 md；相对路径图片与 bib 正常解析。
5. **查找**：`Ctrl+F` 打开位于内容区顶部的独立查找栏（不占用工具栏，宽度随窗口铺满），阅读视图与编辑视图均支持；自动把当前选中文本填入查询框，重新打开时保留上次查询并立即重新高亮。可区分大小写、上一个/下一个（`Enter` / `Shift+Enter`、`F3` / `Shift+F3`）、`Esc` 关闭；阅读视图显示「第 N / 共 M 项」计数，页面加载中开始查找会在加载完成后自动重试。快捷键由应用级按键过滤器兜底，阅读区（WebEngine 子窗口）持有焦点时同样生效。
6. **缩放与主题**：`Ctrl+=` / `Ctrl+-` / `Ctrl+0` 调整预览与编辑器字号；「视图 → 切换深色 / 浅色」或设置中可选浅色 / 深色 / 跟随系统；`F11` 全屏；`F5` 重新渲染。
7. **自定义右键菜单**：阅读区右键提供 返回/前进、复制/全选、查找、在编辑器中打开、导出 Word、打开所在文件夹、缩放、设置。
8. **导出 Word**：工具栏或 `Ctrl+E`；保留章节编号、子图网格、右对齐公式编号与参考文献，并应用 Word 模板 / 目录选项。默认把正文引用上标变成 Word 内部超链接，点击即可跳到文后对应参考文献（`link-citations`，可在设置中关闭）。

### 快捷键一览

| 快捷键 | 功能 | 快捷键 | 功能 |
| --- | --- | --- | --- |
| `Ctrl+O` | 打开 | `Ctrl+S` | 保存 |
| `Ctrl+M` | 编辑 / 预览切换 | `Ctrl+F` | 查找 |
| `Ctrl+E` | 导出 Word | `Ctrl+B` | 大纲 |
| `Ctrl+,` | 设置 | `Ctrl+=` / `Ctrl+-` / `Ctrl+0` | 放大 / 缩小 / 重置 |
| `F5` | 重新渲染 | `F11` | 全屏 |
| `Alt+Left` / `Alt+Right` | 后退 / 前进 | `Ctrl+Q` | 退出 |
| `Enter` / `Shift+Enter` | 查找下一个 / 上一个 | `F3` / `Shift+F3` | 查找上一个 / 下一个 |
| `Esc` | 关闭查找栏 | `↑` / `↓` + `Enter` | 选择并插入补全候选 |

## 设置说明

「设置」（`Ctrl+,`）保存在 **exe 同目录的 `settings.json`**（便携绿色；目录不可写时自动回退 `%APPDATA%\MDReaderPro\settings.json`）。修改后当前文档自动重新渲染。对话框可拖动缩放并受屏幕可用尺寸限制，内容区支持鼠标滚轮与滚动条上下滚动（滚轮悬停在下拉框/数字框上同样滚动页面，不会误改选项），底部确定/取消按钮始终可见。

| 分组 | 选项 | 说明 |
| --- | --- | --- |
| 渲染引擎 | pandoc 路径 / crossref 路径 | 留空用内置；可指定匹配版本 |
| 渲染引擎 | 启用 pandoc-crossref / 语言 YAML | 关闭后不做自动编号；自定义 YAML 完全覆盖内置配置 |
| 渲染引擎 | **相对路径基准文件夹** | 章文件位于子目录（如 `chapters/`）而图片、`bibliography`、`csl`、`crossrefYaml` 等按论文根目录书写时，点「选择文件夹...」指定根目录（如 `D:\PDF-OCR\本科生毕业论文（设计）`）；pandoc 在该目录下运行并优先从此解析相对路径，Markdown 文件所在目录作为后备。留空则仅按文件所在目录解析 |
| 参考文献 | **默认 BibTeX 文件** | 可添加多个 `.bib` / `.bib.json`（`;` 分隔）；同时用于 `@` 补全与引用渲染，即使文档没有 YAML `bibliography` 也能使用 |
| 参考文献 | 根文档 / 补全字段 / 交叉引用补全 | 对应 PandocCiter 的 `RootFile` / `CitationFormat` / `CrossRefMode`：根文档提供共享 `bibliography`；补全字段决定 `@` 检索、候选提示与悬停文档使用的 BibTeX 字段；交叉引用补全可选 完整 / 仅标签 / 关闭 |
| 参考文献 | CSL 样式来源 / 自定义 CSL / 引用跳转开关 | 命令行 `--csl` 优先于文档 YAML |
| 交叉引用与公式 | 章节编号、章节层级（1–3）、自动公式编号、公式编号右对齐、子图网格 | 内置 `crossref-zh.yaml` 默认全部开启，对应 `chapters` / `chaptersDepth` / `autoEqnLabels` / `tableEqns` / `subfigGrid`；如需恢复旧编号可关闭 |
| 界面与外观 | 主题、预览缩放 | 浅色 / 深色 / 跟随系统，50%–250% |
| Word 导出 | Word 模板 / 目录 / 章节编号 / 引用跳转 | 对应 `--reference-doc` / `--toc` / `--number-sections` / `link-citations` |

## 渲染能力与开源参考

- **章节公式编号与右对齐**：`pandoc-crossref` 的 `chapters: true` + `autoEqnLabels: true` + `tableEqns: true` + `chapDelim: "-"`，并追加 `--top-level-division=chapter`。编号采用国标式样 `(5-1)`（图 / 表同样为 `5-1`）。公式排版对齐论文模板：**公式在正文宽度内居中、编号右对齐到右边距**。HTML 把 crossref 的两列表格压平（公式居中、编号绝对定位到右侧）；Word 导出后改写为**三列无边框表格**（左列留空 / 中列公式居中 / 右列编号右对齐，列宽 12%–76%–12%），并给公式内每个 OMML run 显式写入 `Cambria Math` + 12 pt，保证同一公式内字母等大；编号使用非断连字符，不会折行。
- **引用上标字体**：Word 导出后把正文引用数字上标（`vertAlign=superscript` 且内容为数字/括号）统一改为宋体（`w:rFonts` 的 ascii / hAnsi / eastAsia / cs 全为宋体），与论文模板一致；HTML 预览同样用 `SimSun/宋体` 渲染引用上标。
- **子图网格**：`subfigGrid: true` 让同一段落的多张图片在 Word 与 HTML 中生成两列表格及 `a`/`b` 子图标签，并合并到总图题。
- **独立编号并排图**：需要论文模板那种「两张图并排、各自编号、各自图名」（如 图2.9 原图 / 图2.10 分割后）时，不要用 `::: {#fig:xxx}` 子图分组，而是把每张图写成独立的图（**两张图之间空一行**，各写自己的 `{#fig:...}` 与 alt 图名）。相邻的独立图在 HTML 预览与 Word 导出中自动排成一行（Word 为无边框多列表格，每格一张图 + 自己的图名），`[@fig:...]` 分别指向各自编号；也可用 `::: {.fig-row}` 显式包裹。
- **LaTeX 公式**：pandoc 原生 MathML，离线显示，无需 MathJax CDN。
- **图片与体积优化**：不再使用 `--embed-resources`（示例 HTML 从 3.3 MB 降至约 50 KB），改为内联 CSS + 将相对图片路径解析为绝对 `file:///` URL；并按 `(文件修改时间, 设置指纹)` 缓存渲染结果，重复打开秒开。
- **论文引用**：`--citeproc` 读取文档 YAML 与设置中的 BibTeX，生成顺序编码引用与文后参考文献；点击上标可跳转。
- **开源参考**：[notZaki/PandocCiter](https://github.com/notZaki/PandocCiter)（`@` 补全触发规则、key + 文献字段子串检索、交叉引用标题提示、悬停文献信息、跳转 bib 定义、语法高亮规则及 `RootFile` / `CitationFormat` / `CrossRefMode` 配置）、[lierdakil/pandoc-crossref](https://github.com/lierdakil/pandoc-crossref)（章节编号、右对齐公式、子图网格官方方案）、[OffLine911/MarkView](https://github.com/OffLine911/MarkView)（图标工具栏、快捷键、右键菜单）、[NeleBiH/NZ-MDmaster](https://github.com/NeleBiH/NZ-MDmaster)（菜单栏、主题、状态栏、导航）、[berkacunas/Glyph](https://github.com/berkacunas/Glyph)（外部 CSS 样式与查找）、[notolog/notolog-editor](https://github.com/notolog/notolog-editor)（编辑器主题）。实现为自研，未引入新 Python 依赖。
- **本轮交互参考**：Qt 官方 `QCompleter::setPopup()` 文档与 Qt / StackOverflow 社区「自定义 `QListView` + `showEvent` 按内容自适应宽度」方案（修复候选框被 `cursorRect()` 压成 1 px 宽），以及 [marktext/marktext](https://github.com/marktext/marktext) / VSCode 的查找条交互（选中文本预填、重新打开保留查询、`Enter` / `Shift+Enter` 上下项、`Esc` 关闭）；查找栏不放在 `QToolBar` 内，避免 Qt 对隐藏 widget 不布局导致输入框被压缩。
