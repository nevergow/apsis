# 阶段 3 · 全局导航、画布与辅助面板

2026-12-28，基线为 `main` 的 `21d5685` 加上工作区中待提交的阶段 2 改动（阶段 3 改动前快照保留在本机 `tmp/ui-phase3/intake/phase2_before_p3.patch` 与 `status_before_p3.txt`）。沿用 Neil 在[第三版确认记录](UI_PHASE1_THIRD.md#确认记录2026-12-28)选定的方案 A，按[任务卡](UI_TASK_PROMPT.md)与[规范](UI_REFACTOR_SPEC.md)第 2.1 节、第三、五、六、七章及第十章（键盘与焦点）实施，继续保留 20 px 独立泳道标题行与信号行尾部留白。本次仅交付阶段 3，保留阶段 2 未提交改动与 `.dsh/`，待提交负责人独立提交，未启动阶段 4。

**使用入口**　运行 `.venv/bin/python gui/main.py`。顶部「文件 / 数据 / 视图 / 分析 / 工具 / 帮助」保持统一动作链路，「视图 → 恢复默认布局」一键复位面板与浮窗且不清空工程。画布浮动工具条新增紧凑「事件」下拉入口，直达事件检索、非模态事件标注、详细读数、公式编辑与绘图设置。按 `F11` 进入全幅画布，`Esc` 分层退出菜单、输入焦点、全幅或画布选中；`X` 键单独适配时间轴。

[工作区默认](assets/ui-phase3/01-workspace-default.png)　[三辅板并存](assets/ui-phase3/02-aux-coexist.png)　[全幅画布](assets/ui-phase3/03-full-canvas.png)　[事件检索浮窗](assets/ui-phase3/04a-float-events.png)　[事件标注浮窗](assets/ui-phase3/04b-float-annotations.png)　[详细读数浮窗](assets/ui-phase3/04c-float-readouts.png)　[信号统一菜单](assets/ui-phase3/05-signal-menu.png)　[画布与泳道菜单](assets/ui-phase3/06-canvas-menu.png)　[小屏英文深色](assets/ui-phase3/07-small-dark-en.png)　[重置布局后](assets/ui-phase3/08-after-reset.png)

## 改动与模块归属

| 范围 | 文件与行为 |
| --- | --- |
| 布局控制与多屏/损坏回退 | 新增纯叶模块 `gui/workspace_layout.py`（801 行）：`LAYOUT_SCHEMA_VERSION = 1` 与 `sanitize_layout_prefs()`（拦截非法 JSON、非 dict、不兼容 schema 版本、bool/NaN/Inf/越界尺寸并安全回退，同时保留语言、主题、工程历史、检索历史与常用条件）；`clamp_rect_to_screens()` 保证浮窗标题栏及停靠/关闭控件落在当前屏幕可见区；`WorkspaceLayoutController` 监听屏幕增删与可用区变化、处理 `F11` 全幅模式精准快照往返、持久化顶栏收放/读数高度/浮窗几何，以及 `reset_default_layout()`（退出全幅、停靠全部浮窗、恢复默认高度与列宽、仅清理 `ui_prefs.v1` 布局字段、严格保留工程与会话状态）。 |
| 非模态标注面板与共享事件菜单 | 新增 `gui/workspace_aux_dock.py`（855 行）：`AnnotationDockPanel`、`AnnotationDockWindow`（复用 `ViewRefFloatingWindow`）、带拖拽调高把手的停靠容器与 `AnnotationDockController`（停靠/浮出/隐藏/折叠/拖拽调高/重新停靠/多屏钳制/持久化，实时订阅 `AnnotationStore`）；抽离共享 `populate_event_context_menu()`（定位、设为 A/B 区间、添加/编辑/删除标注、导出时间段 CSV/批量导出、导出全部事件 CSV），统一服务事件检索、事件标注与工作区画布标注命中点。 |
| 浮窗 chrome 与底栏共存 | `gui/plot_view_panel_window.py` 为浮窗补齐 `geometry_changed`、几何恢复与多屏钳制（标题栏保持极简「标题 + ×」）；`gui/event_search_dock.py`、`gui/event_search_chrome.py`、`gui/event_search_panel.py`、`gui/event_search_strings.py` 接入统一事件右键菜单、底栏低调 `⋮` 与 `reset_layout_keeping_results()`，并在 `shutdown()` 清理 `QCompleter` 弹层；`gui/plot_live_readouts.py` 新增底栏 5 px 纵向拖拽调高把手、高度持久化/重置；`gui/plot_view.py` 新增 `attach_auxiliary_dock()` 与带重入守卫的 `_fit_bottom_docks()`，保障事件检索、事件标注与详细读数三者同开时底栏页脚与画布均不被裁切且不覆写用户停靠高度。 |
| 全局导航、画布工具条与快捷键 | `gui/workspace_controls.py` 去重工作台「数据」菜单中的「添加 DBC…」，新增「视图 → 恢复默认布局」、「视图 → 工作区面板」事件检索/事件标注入口，并将事件检索/事件标注/详细读数/公式/统计/绘图设置归并至画布底部工具条既有 `⋮` 菜单（同时修复关闭 `⋮` 菜单误弹出信号栏的遗留 Bug）；升级 `WorkspaceCommands.eventFilter`（`ShortcutOverride` 保护所有文本/数值输入框免受画布单键快捷键抢占，`Esc` 按弹出菜单 → 输入失焦 → 退出全幅 → 画布取消逐级生效）；`ToolbarGrip` 拖动贴屏防越界；`gui/plot_view.py` 将浮动工具条锚定在波形舞台 `_stage_stack.geometry()` 内并新增 `X` 键适配时间轴、`PlotCanvas.show_grid` 与 `show_enum_ticks`（纳入底图缓存键）；`gui/main_dialogs.py` 更新快捷键清单。 |
| 统一对象右键与 `⋯` 入口 | `gui/workspace_menus.py` 新增统一 `exec_signal_menu_for_key()`（左侧信号表右键、详细读数行右键、画布选中泳道 20 px 标题行右端 `⋯` 共享，顶层动作 ≤ 7 项，含线型/线宽与「移动泳道」共轴操作），完善 Y 轴「Y 轴设置」（含动态可切换的「枚举刻度 (N 项)」）与波形区「显示与泳道」子菜单；`gui/blf_widgets.py` 补充日志右键「绑定 DBC 数据库…」「重新解析信号」。左侧信号栏已按确认意见移除冗余的「数据源摘要条（含 ▾ 折叠图标）」与信号表头「⋮」按钮，保持阶段 1 确认的单层精简结构。 |
| 入口装配、打包与测试 | `gui/workspace_prototype.py`、`gui/main.py` 装配 `WorkspaceLayoutController` 与非模态 `annotations_dock`，工作区模式 `open_annotations_dialog()` 切入非模态面板，启动恢复经 `sanitize_layout_prefs()` 清洗，修正未展开转换页 `main_splitter` 写入非法尺寸 `[1, 2]`、纯净模式退出应用丢失侧栏状态、切英文重开管理窗按钮/文件名裁切、底部多辅板临时压缩覆写用户停靠高度等问题；`packaging/FastBLFConverter.spec` 登记 `workspace_layout` 与 `workspace_aux_dock`；新增 `tests/test_workspace_phase3_navigation_aux.py`（688 行，7 项）与 `tests/test_workspace_lifecycle_persistence.py`（真入口生命周期、反向恢复、关闭→销毁→重启持久化及窄栏防截断回归，4 项）。未改 Rust 内核、未改既有已跟踪测试。 |

### 实现时自行决定的细节（用户未逐项指定）

- **保留裸 `MainWindow()` 兼容路径**：与阶段 2 保持一致，直接实例化 `MainWindow()` 仍走既有菜单与标注菜单文案（保证 `test_commercial_menu_ui.py`、`test_event_search_annotations.py` 等既有测试零修改通过），正式入口 `build_main_window()` 装配完整阶段 1–3 工作台与非模态事件标注面板。
- **低存在感 `⋯` 的放置位置**：遵循 Neil 在阶段 1 确认的「信号行尾部不放齿轮/× 图标」约定，信号对象菜单的显式按钮放在左侧信号栏标题栏与选中泳道 20 px 标题行最右端，既提供非右键显式入口，又保持信号行尾部留白和波形曲线零遮挡；顶层信号菜单继续控制在 ≤ 7 项（满足 `test_workspace_prototype.py` 菜单精简断言）。
- **底部三辅板并存时的高度分配**：同时展开事件检索、事件标注与详细读数时，由 `PreviewWorkspace._fit_bottom_docks()` 按可用舞台高度动态下限压缩（事件检索保留结果表与底栏按钮、标注默认 148 px / 最小 108 px、读数默认 126 px）并预留最小画布高度，优先避免按钮被窗口裁切；同时收紧了浮动工具条锚点到 `_stage_stack.geometry()`，防止底栏挤压时工具条漂移到时间尺上方。
- **按 Neil 逐项精简确认落地**：移除了左侧信号栏的冗余数据源摘要条（`LeftSourceSummaryBar`）与信号栏表头 `⋮`、画布工具条单独「事件」按钮（归并至既有 `⋮` 菜单）、全部浮窗标题栏 `[停靠]` 按钮（仅保留 `×`）以及管理窗左栏外层 `∨ 数据源` 总标题条；空工程引导恢复为阶段 1 的 3 个按钮。保留排序 `⇅`、选中泳道右端 `⋯`、事件检索底栏 `⋮`、管理窗信号库筛选与 `ƒ+`、非模态事件标注面板、实时读数 5 px 拖拽调高条及时间轴左端单位按钮。
- **未展示分栏不覆写配置**：仅当 `main_splitter` 实际布局有效（各段 ≥ 200 px）时写入 `ui_prefs.v1`，避免隐藏转换页返回 `[1, 2]` 触发误报损坏布局回退。

## Real macOS Cocoa 验证与指标

环境：macOS 26.5.2 arm64，Python 3.12.7，PySide6 6.12.0，Rust 内核 `2.0.7`，Qt `cocoa` 真实窗口，DPR `1.0`。样本：`fixtures/multi_channel.blf` 配双路 `fixtures/demo.dbc`，加载 4 条信号分为 3 条泳道（含 1 组双信号共轴「车速共轴」与 1 条带枚举映射信号），开启 A/B 游标，写入 1 条事件标注并实际检出 1 条事件。脚本与实测 JSON：`tmp/ui-phase3/cocoa_verify.py`、`tmp/ui-phase3/cocoa-verify-clean.log`。

| 场景（Cocoa 真实窗口，DPR 1.0） | 窗口 / 客户区 | 净绘图区 | 画布控件占比 | 核对结果与截图 |
| --- | --- | ---: | ---: | --- |
| 默认工作区（左栏 + A/B 游标） | 1500×880 / 1500×839 | 53.96% | 74.29% | 顶栏、左栏、20 px 泳道标题、选中泳道 `⋯` 与「事件」工具按钮完整清晰 · [默认](assets/ui-phase3/01-workspace-default.png) |
| 三辅板底部并存（事件检索 + 标注 + 详细读数） | 1500×880 / 1500×839 | — | 画布高 320 px | 检出 `events_found=1`，事件检索页脚、标注区、读数表与波形均无裁切，工具条未盖时间尺 · [并存](assets/ui-phase3/02-aux-coexist.png) |
| 全幅模式（`F11`） | 1500×880 / 1500×880 | **82.24%** | **100.00%** | 顶栏、左栏、三底部辅板与浮动工具条全收起；退出后精确恢复进入前全部面板状态 · [全幅](assets/ui-phase3/03-full-canvas.png) |
| 浮窗弹出、模拟副屏拔出钳制与重新停靠 | 1500×880 | — | — | 三个浮窗标题栏均仅单「停靠」键；移至假想副屏 `x=4200` 后触发钳制 `unplug_clamped_count=3` 全回主屏；重新停靠成功 · [事件](assets/ui-phase3/04a-float-events.png) / [标注](assets/ui-phase3/04b-float-annotations.png) / [读数](assets/ui-phase3/04c-float-readouts.png) |
| 对象菜单（信号 + 画布/泳道） | 1500×880 | — | — | 信号菜单顶层紧凑无膨胀，画布/泳道含「显示与泳道」子菜单与网格/配色/重置入口 · [信号菜单](assets/ui-phase3/05-signal-menu.png) / [画布菜单](assets/ui-phase3/06-canvas-menu.png) |
| 小屏 + 深色主题 + 英文切换 | 1366×768 | — | — | `Reset default layout`、`Events`、`Annotations` 热切换完整，`zero_cjk=true` · [小屏深色英文](assets/ui-phase3/07-small-dark-en.png) |
| 重置默认布局后 | 1500×880 | — | — | 退出全幅并恢复默认停靠；工程、信号、共轴分组、标注、检索结果与会话完整保留（`reset_preserves_project=true`） · [重置后](assets/ui-phase3/08-after-reset.png) |

## 回归、构建与复核命令

全部命令均在本机实际执行，日志留存于被忽略目录 `tmp/ui-phase3/` 与 `tmp/ui-phase1/sol-p3-delivery/run-ymn9csbg/`：

| 门禁 | 实际结果 | 日志路径 |
| --- | --- | --- |
| 阶段 3 新增专项与真入口持久化闭环用例（11 项，30s 单用例超时） | **11/11 passed**（10.96s，0 warning） | `tmp/ui-phase3/lifecycle-and-p3.log` |
| 阶段 3 优先回归 + 商业菜单/原型/阶段 2/实时读数 | **78/78 passed**（28.79s，2 条来自阶段 2 既有 `QDragEnterEvent` 弃用提示） | `tmp/ui-phase3/targeted-3.log` |
| 全量 Pytest（30s 单用例 C 级超时看门狗，release 内核） | **364/364 passed，skipped=0**（207.80s，最慢单用例 22.80s） | `tmp/ui-phase3/full-pytest-timeout30.log` |
| Acceptance 端到端验收 + 9 项 GUI 自检 + Git guard | **56/56 + 9/9 + Git guard 全 PASS** | `tmp/ui-phase3/verify-accept-selftests.log` / `tmp/ui-phase1/sol-p3-verify-final/run-ayjfvugs/` |
| Real macOS Cocoa 窄栏/排序/长文本/管理窗/折叠条防截断几何审计 | **0 issues**（中浅 + 英深 14 张真机截图目视核对通过） | `tmp/ui-phase3/verify-render/audit_report.json` |
| Rust 工作区测试（`crates/` 未改动） | **228/228 passed**（128 unit + 96 e2e + 4 wide_resample_guard；4 项大文件 `--ignored` 未跑） | `tmp/ui-phase3/cargo-test.log` |
| PyInstaller 隔离打包 + macOS 目录版 & `.app` 自检 | **PASS**（两者均输出 `SELFTEST_OK version=2.0.7 kernel=yes`） | `tmp/ui-phase3/pyi/{build,onedir,app}.log` |
| 静态门禁（`compileall` / 双模式导入 / `git diff --check` / Git guard） | **全 PASS** | `tmp/ui-phase3/verify-python.log` |

```sh
# 1. 阶段 3 新增测试与优先回归
export FBLF_CONFIG_DIR="$PWD/tmp/ui-phase3/cfg" FAST_BLF_LOG_DIR="$PWD/tmp/ui-phase3/logs" FBLF_NO_AUTO_UPDATE=1 FBLF_NO_RESTORE_WORKSPACE=1
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -v tests/test_workspace_phase3_navigation_aux.py
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_event_search_panel.py tests/test_event_search_annotations.py tests/test_time_range_matrix.py tests/test_commercial_menu_ui.py tests/test_workspace_prototype.py tests/test_workspace_phase2_workbench.py tests/test_u5_live_readouts.py

# 2. 真实 macOS Cocoa 交互验证与截图（10 张写入 docs/assets/ui-phase3/）
.venv/bin/python tmp/ui-phase3/cocoa_verify.py

# 3. 静态与双模式导入检查
.venv/bin/python -m compileall -q gui tests/test_workspace_phase3_navigation_aux.py
(cd gui && ../.venv/bin/python -c 'import main, workspace_layout, workspace_aux_dock, workspace_controls, workspace_menus, workspace_prototype')
.venv/bin/python -c 'from gui import main, workspace_layout, workspace_aux_dock, workspace_controls, workspace_menus, workspace_prototype'
git diff --check

# 4. 全量 Python / Acceptance / 9 项 GUI 自检 / Git guard
.venv/bin/python tmp/ui-phase1/verify.py sol-p3-delivery --only pytest acceptance selftest selftest-deep selftest-config selftest-fill selftest-parse selftest-progress selftest-progress-monotonic selftest-plot selftest-plot-perf

# 5. Rust 工作区回归
DYLD_FALLBACK_LIBRARY_PATH=/opt/anaconda3/lib RUST_TEST_THREADS=1 cargo test --workspace

# 6. PyInstaller 隔离打包与双产物启动自检
p="$PWD/tmp/ui-phase3/pyi"
export QT_QPA_PLATFORM=offscreen FBLF_CONFIG_DIR="$p/smoke-cfg" FAST_BLF_LOG_DIR="$p/smoke-log" PYINSTALLER_CONFIG_DIR="$p/pyi-cache"
.venv/bin/pyinstaller --noconfirm --distpath "$p/pyi-dist" --workpath "$p/pyi-work" packaging/FastBLFConverter.spec
"$p/pyi-dist/FastBLFConverter/FastBLFConverter" --selftest
"$p/pyi-dist/FastBLFConverter.app/Contents/MacOS/FastBLFConverter" --selftest
```

## 缺口与未验证项

- **Windows 平台与打包**：未验证（无 Windows 设备；Windows 高 DPI、标题栏融合及 Windows PyInstaller 产物需在 Windows 实机或阶段 5 全局验收复核）。
- **物理双屏热插拔**：未用真实物理副屏拔线验证（当前通过 `QGuiApplication.screenRemoved` 监听 + 离屏假想坐标 `x=4200` 触发 `WorkspaceLayoutController._clamp_all_floats_to_screens()` 在 Cocoa 真实浮窗与单元测试中完成验证）。
- **1920×1080 实机最大化与高 DPI（125% / 150% / 200%）**：未在对应物理显示器实测（本机 Cocoa 逻辑 DPR 为 1.0，实机验证覆盖 1500×880 与 1366×768）。
- **百万帧 / 万级信号库 / 百曲线性能压测**：本阶段未改 Rust 解码与查询路径（仅将 `show_grid`、`show_enum_ticks` 纳入画布底图缓存键），未重跑 2.4M 帧压测与 4 项大文件 Rust `--ignored` 性能测试，留待阶段 5 全局验收统一对照。
- **阶段边界**：未实施阶段 4（外部数据导入预览一致性与批量导出复制/空选保护）与阶段 5（`docs/UI_EXTENSION_GUIDE.md`）。

## 交接状态

- 工作区包含**阶段 2 + 阶段 3** 的未提交改动与既有 `.dsh/`，无 commit、无 push、无发版。
- 阶段 2（`8ecacfb`）和阶段 3 已分别提交至本地。阶段 4 交付记录见[外部数据导入与批量导出](UI_PHASE4_IMPORT_EXPORT.md)。
