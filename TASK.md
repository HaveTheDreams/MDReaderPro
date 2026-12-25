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
