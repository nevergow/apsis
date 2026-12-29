# 阶段 2 · 左侧数据与信号工作台

2026-12-28，基线为 `main` 的 `21d5685` 加上接手时 Antigravity Carbon 的未提交工作。Neil 在[第三版确认记录](UI_PHASE1_THIRD.md#确认记录2026-12-28)选定方案 A。按[任务卡](UI_TASK_PROMPT.md)及[规范第四章](UI_REFACTOR_SPEC.md#四统一左侧数据与信号工作台)实施，保留 20 px 独立泳道标题行。本次仅交付阶段 2，待提交负责人独立提交。

**使用入口**　运行 `.venv/bin/python gui/main.py`。左栏保留当前信号、读数和来源摘要。点击摘要管理文件，点击 ＋ 或按 Ctrl+K 搜索信号，Ctrl+Shift+D 打开管理窗口。管理窗口可与画布同时操作。按 F5 解析。打开「详细读数」查看宽表，两个表都可单独浮出，关闭后回到原位。

[当前信号与波形](assets/ui-phase2/03-signals.png)　[双游标窄栏](assets/ui-phase2/04-ab.png)　[信号库](assets/ui-phase2/02-library.png)　[全部向上折叠](assets/ui-phase2/05-all-fold.png)　[详细读数浮窗](assets/ui-phase2/15-float.png)

## 变更与状态归属

| 范围 | 文件与行为 |
| --- | --- |
| 工作台与来源 | `gui/main.py` 负责装配和路由。`gui/workspace_prototype.py` 复用第三版工作台，`gui/workspace_sources.py` 复用原日志、外部源和 DBC 控件。空工程可以直接打开工程、添加日志、添加 DBC 或导入外部数据。管理窗口记住大小、分栏、日志与外部数据比例、折叠和固定状态。两组折叠后各 34 px，空白留在底部。摘要保留缺文件、未绑定、待解析及解析错误，拖入文件时提示接收目标。 |
| 统一库 | `gui/signal_tree.py`、`gui/external_signal_tree.py`、`gui/workspace_library.py` 在原树和搜索代理上叠加来源、通道和单位筛选。报文名和通配符与全部、有数据、已选组合使用。MDF 使用现有虚拟通道 100。复用公式编辑器的目录指纹及变量库绑定，未绑定变量提示原因。通过勾选、双击、拖放或右键加入泳道。 |
| 当前信号 | `gui/plot_selected_panel.py`、`gui/plot_selected_list.py`、`gui/workspace_signal_sort.py` 保留实际泳道顺序，同级显示排序保持共轴层级。隐藏只改变可见性，0、无样本、已隐藏、待加载及错误有不同表示。Y、A、B 和 ΔY 只在排序或刷新时重新取数。 |
| 拖放及恢复 | `gui/workspace_signal_sort_drag.py` 先按落点预览插入或加入共轴，拒绝不可用来源及枚举与连续值混合共轴。提交后同步行、画布、读数和高度。原工程快照保存实际顺序、共轴、参考线、显示参数和视窗。通过稳定键恢复各视图，修正开工程后 F5 意外全选。 |
| 共享读数 | `gui/plot_live_readouts.py`、`gui/plot_view.py` 复用 PlotSession 和同一份游标数据。读取列表的实际列宽确定首次浮出宽度，后续沿用窗口缩放。隐藏后详细读数显示横线。 |
| 构建与测试 | `packaging/FastBLFConverter.spec` 显式登记四个模块。接续 `tests/test_workspace_phase2_workbench.py`，按真实 DBC、变量字段、视图 API 和正式入口校正样本，扩充为 12 项。既有已跟踪测试未改。 |

### 实现时自行决定的细节

- 正式入口 `build_main_window()` 安装已确认的工作台。保留 `--workspace-prototype` 的独立评审配置和标题。直接实例化 `MainWindow()` 仍是未装配的底层窗口，允许沿用原有嵌入及测试路径。
- 按方案 A，在管理窗口调节来源与信号库的分栏比例，在主窗口调节当前信号与画布宽度。首次成功加载且无异常时自动收起未固定的来源栏，手动收放优先。
- 数值排序默认降序，组以排序后首个有效子项参与同级比较。相同值沿用实际顺序，缺值和非有限值放末尾。表格筛选或非默认排序时锁定重排，清空筛选、恢复默认顺序后可拖放。筛选、折叠与排序按视图在内存中保存，工程只还原实际布局。
- 同一信号树在预览和现有导出页之间切换时，分别保留预览成员与导出页的勾选。没有增加阶段 4 的复制、导入预览或导出功能。未改 Rust、解码算法、工程格式、快捷键方案和依赖。

## 前后核对

接手时保存的补丁与未跟踪代码副本在本机 `tmp/ui-phase2/intake/`。接手版定向回归 25 项通过、5 项失败，涉及固定状态、变量参数、隐藏行、夹具信号键和视图 API。全量 Pytest 在旧菜单测试等待交互，终止该次测试并保留日志。恢复入口分层后，原用例和正式工作台用例均纳入回归。

macOS 26.5.2 arm64，Python 3.12.7，PySide6 6.12.0，内核 2.0.7。Qt Cocoa 真实窗口，单屏可用区 2560×960，DPR 1，非最大化。使用本地生成的 BLF、DBC 文件及 Qt 测试事件。图像来自窗口和控件抓取。下表「接手」是 Carbon 的在制版本，阶段 1 的历史对照见[第三版实测](UI_PHASE1_THIRD.md)。

| 场景 | 接手 | 交付 |
| --- | --- | --- |
| 空工程 | [原入口](assets/ui-phase2/before-empty.png) | [四个直接入口](assets/ui-phase2/01-empty.png) · [未绑定提示](assets/ui-phase2/09-anomaly.png) |
| 数据源与信号库 | [原分栏](assets/ui-phase2/before-library.png) | [展开](assets/ui-phase2/02-library.png) · [收起来源](assets/ui-phase2/06-closed.png) · [全部折叠](assets/ui-phase2/05-all-fold.png) · [英文深色](assets/ui-phase2/08-dark-open.png) |
| 1920×900，左栏 316 px | [净绘图区 55.96%](assets/ui-phase2/before-signals.png) | [55.96%](assets/ui-phase2/03-signals.png)，画布控件 72.73%，泳道矩形 63.69% |
| 1366×768，左栏 270 px | [净绘图区 48.75%](assets/ui-phase2/before-ab.png) | [48.75%](assets/ui-phase2/04-ab.png) · [展开底部宽表 33.48%](assets/ui-phase2/07-detail.png) · [英文深色](assets/ui-phase2/10-small-dark.png) |

画布对照使用 240 万帧、6 个报文、24 个信号，选择 4 条分成 3 条泳道。净面积为视口中可见的绘图条带面积之和除以客户区面积。常规、窄栏 A/B、底部宽表三种状态下保存的前四行游标数据与接手时一致。净绘图区与 Neil 确认的阶段 1 常规基线一致，仍低于最初的 70% 目标。

- 实机复核 `multi_channel.blf` 和两路 `demo.dbc`，依次执行[通配符搜索](assets/ui-phase2/11-homonyms.png)、[只隐藏 Ch1 的 Spd](assets/ui-phase2/12-hidden.png)、[拖放预览](assets/ui-phase2/13-drag-preview.png)、[信号浮窗](assets/ui-phase2/14-float.png)、[详细读数浮窗](assets/ui-phase2/15-float.png)和[重新停靠](assets/ui-phase2/16-redock.png)。Ch2 在该采样点没有值，验证了它与 Ch1 隐藏状态的区别。
- 重开阶段 1 的 `Review.fbc` 副本，F5 后仅恢复原选的 4 条信号。时间窗 0–42 s，电压组保留双曲线，新增视图再切回后顺序一致。[旧工程恢复](assets/ui-phase2/restored.png)
- 自动化另覆盖同通道不同报文同名、MDF 与计算变量同名、稳定键筛选、移除与清空后复用会话、禁用不兼容目标、取消拖放、多视图与两页勾选隔离、缺失日志和 DBC、英文切换后计数及分区比例跨启动恢复。


## 加载与交互复测

**流式预览竞态，已修复。** 增加跨报文同名用例后，中间一次全量回归为 343 项通过、1 项失败。在缓存构建完成前移出信号，信号树已取消勾选，临时画布仍可能保留曲线。单独重复 20 次复现 3 次。现保留最新一批预览数据，按当前视图选择同步部分波形及最终会话，区分显式空集和未指定范围。重复 20 次均通过，另加移除单项和清空两种固定时序测试。见本机 `tmp/ui-phase2/{final,probe,tracefull,stream-repeat,stream-final}.log`。

### Cocoa 窗口

以毫秒列出中位数 / 最大值。1,250 报文、10,000 信号的 DBC，搜索与展开各 5 次，滚动 100 次。搜索含 150 ms 防抖。百条测试使用 `bench_large.blf` 配 `bench.dbc`，1,224,600 帧，100 条同时可见，每种操作 16 次。

| 操作 | 接手 | 交付 |
| --- | ---: | ---: |
| 万条 · 搜索含防抖 | 388.33 / 400.31 | 386.20 / 396.24 |
| 万条 · 全展开 | 72.23 / 89.24 | 79.96 / 98.02 |
| 万条 · 滚动 | 1.55 / 2.54 | 1.65 / 2.97 |
| 百条左栏 · 拖动 A | 20.29 / 25.06 | 20.16 / 40.88 |
| 百条左栏 · 更新读数 | 16.83 / 17.74 | 16.48 / 17.19 |
| 百条左栏 · 悬停 | 16.96 / 17.47 | 16.42 / 17.11 |
| 百条宽表 · 拖动 A | 22.00 / 23.95 | 21.76 / 49.91 |
| 百条宽表 · 更新读数 | 17.43 / 24.75 | 17.12 / 26.16 |
| 百条宽表 · 悬停 | 17.96 / 18.95 | 17.95 / 18.96 |
| 百条读数浮窗 · 拖动 A | 23.03 / 23.64 | 23.38 / 49.37 |
| 百条读数浮窗 · 更新读数 | 18.16 / 19.60 | 18.00 / 20.23 |
| 百条读数浮窗 · 悬停 | 19.53 / 21.50 | 20.08 / 21.41 |

万条信号全展开中位数比接手时增加 7.73 ms。百条曲线三种布局拖动 A 的中位数变化不超过 0.35 ms，但单次最长从 25.06 ms 增至 49.91 ms，首次交互波动仍需关注。

宽度 252 / 316 / 520 px 分别完整显示 16 / 16 / 24 行，与接手时一致。初始加载 1 次 `open_plot_session`、3 次 `add_signals`。从左栏打开宽表、浮出、回停和打开绘图设置后计数均未增加。计数在 Python 调用边界采集。原始记录在本机 `tmp/ui-phase2/after-{intake,stream}-{catalog,hundred}/stress.json`。

### 波形回归

同机离屏，客户区 1920×828、视口 1589×714，3 个进程各 6 次。与阶段 1 第三版同一夹具，每次校验 24 个尖峰的总览和局部极值，以及过期查询的丢弃。三轮全部通过。原始文件为 `tmp/ui-phase1/wave-r3-final-after{1,2,3}.json` 与 `tmp/ui-phase2/wave-after-stream-{1,2,3}.json`。本轮与全量测试同时运行，耗时受系统负载影响。

| 操作 | 第三版首帧 | 交付首帧 | 第三版稳定 | 交付稳定 |
| --- | ---: | ---: | ---: | ---: |
| 缩放 | 61.63 / 74.11 | 47.97 / 60.29 | 242.66 / 253.85 | 247.11 / 267.92 |
| 平移 | 65.95 / 77.30 | 47.29 / 54.98 | 240.68 / 253.48 | 246.92 / 258.09 |
| 悬停 | 12.19 / 18.53 | 7.27 / 18.46 | 27.63 / 37.59 | 16.78 / 26.89 |
| 拖动 A | 17.08 / 21.19 | 8.02 / 27.59 | 31.09 / 37.68 | 18.66 / 36.04 |
| 拖动 B | 13.60 / 19.07 | 9.83 / 20.43 | 25.56 / 33.65 | 19.21 / 39.20 |

缩放、平移首帧中位数下降，稳定时间中位数分别增加 4.45 和 6.24 ms。拖动 A/B 的最慢首帧高于第三版。以上为本机抽样，保留波动数据供下一阶段对照。

## 回归、构建与复核命令

- 定向 36/36 通过。Rust 工作区 228/228，另跑 release 的 4 个 ignored 用例，4/4 通过。首次交付 Pytest 346/346 通过，Acceptance 56/56 通过，9 项 GUI 自检均通过。目录版和 macOS 应用包均输出 `SELFTEST_OK version=2.0.7 kernel=yes`。导入双模式、编译、`git diff --check` 和回归前后工作树保护已核对。
- 本机证据在 `tmp/ui-phase2/`，含 `intake/target.log`、`baseline.log`、`target-stream.log`、`delivery.log`、`stream-final.log`、`stream-{native,actions,old}.log` 和 `stream/{build,onedir,app}.log`。完整回归日志在 `tmp/ui-phase1/sol-p2-delivery/run-hxyb3tzi/` 和 `tmp/ui-phase1/sol-p2-stream/run-8m3xw4t_/`。后一次针对流式预览修复和新增用例重跑全部 Python、验收和 GUI 自检。Qt 拖放测试有构造函数弃用警告，实机日志包含系统输入法和缺少 JetBrains Mono 时的回退提示。
- 下列本机命令在项目根目录执行。复用了阶段 1 的隔离验证脚本，临时探针和大文件留在本机 `tmp/`。回归脚本使用现有 release 内核，进度自检使用隔离的 debug wheel。图形探针在 Cocoa 下运行，应用包和目录版的启动自检使用 offscreen。

```sh
p=tmp/ui-phase2
export FBLF_CONFIG_DIR="$PWD/$p/config" FAST_BLF_LOG_DIR="$PWD/$p/logs" FBLF_NO_AUTO_UPDATE=1 FBLF_NO_RESTORE_WORKSPACE=1
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_signal_state_sync.py tests/test_legend_axis_groups.py tests/test_signal_search.py tests/test_workspace_phase2_workbench.py tests/test_workspace_prototype.py --tb=short
QT_QPA_PLATFORM=offscreen PYTHONPATH="$PWD/$p" .venv/bin/python -m pytest -q -s -p inspect_sync tests/test_workspace_phase2_workbench.py -k same_channel_different --tb=short
.venv/bin/python tmp/ui-phase1/verify.py sol-p2-delivery
.venv/bin/python tmp/ui-phase1/verify.py sol-p2-stream --only pytest acceptance selftest selftest-deep selftest-config selftest-fill selftest-parse selftest-progress selftest-progress-monotonic selftest-plot selftest-plot-perf
.venv/bin/python -u "$p/native.py" after-stream
.venv/bin/python -u "$p/actions.py" after-stream-actions
.venv/bin/python -u "$p/project_v2.py" after-stream-old
.venv/bin/python -u "$p/stress_v3.py" after-stream-catalog
.venv/bin/python -u "$p/stress_v3.py" after-stream-hundred
for i in 1 2 3; do .venv/bin/python "$p/wave.py" "wave-after-stream-$i"; done
.venv/bin/python "$p/metrics.py"
.venv/bin/python "$p/compare.py"
.venv/bin/python -m compileall -q gui tests/test_workspace_phase2_workbench.py
(cd gui && ../.venv/bin/python -c 'import main, workspace_library, workspace_sources, workspace_signal_sort, workspace_signal_sort_drag')
.venv/bin/python -c 'from gui import main, workspace_library, workspace_sources, workspace_signal_sort, workspace_signal_sort_drag'
p="$PWD/tmp/ui-phase2/stream"
export QT_QPA_PLATFORM=offscreen FBLF_CONFIG_DIR="$p/smoke-cfg" FAST_BLF_LOG_DIR="$p/smoke-log"
export PYINSTALLER_CONFIG_DIR="$p/pyi-cache" FBLF_NO_RESTORE_WORKSPACE=1 FBLF_NO_AUTO_UPDATE=1
.venv/bin/pyinstaller --noconfirm --distpath "$p/pyi-dist" --workpath "$p/pyi-work" packaging/FastBLFConverter.spec
"$p/pyi-dist/FastBLFConverter/FastBLFConverter" --selftest
"$p/pyi-dist/FastBLFConverter.app/Contents/MacOS/FastBLFConverter" --selftest
git diff --check
```

## 阶段 2 反馈复测 · Y 列与泳道分隔线

使用 macOS Cocoa、100% 缩放、1366×768 窗口，加载 `fixtures/bench_large.blf` 和 `fixtures/bench.dbc`，选中 Ch1 的 MSG_101 下 Sig0 至 Sig7。用 Qt 鼠标事件拖动，截图取自实际控件。

- **Y 列**　侧栏宽 309 px，拖动表头分隔线将读数列从 82 px 拉至 192 px。按用户照片固定八行读数。旧委托将带空格的 `u0` 从 16.41 px 四舍五入为 16 px，又对它执行省略，导致 7 行只画出省略号。`plot_selected_panel.py` 与 `plot_selected_list.py` 改为按浮点字宽向上取整，仅在可用空间不足时省略。完整单位从 [1/8](assets/ui-phase2/y-units-before.png) 恢复到 [8/8](assets/ui-phase2/y-units-fixed.png)。64、104、192、82、192 px 往返测试保留负号与三位小数，长单位能随列宽恢复。
- **泳道**　拖动下边缘只调节该泳道，最后一条也可以拖动。`plot_lane_heights.py` 保留原有按信号或分组保存的相对高度，按等高时的可用高度计算，取消总和强制归一化。`plot_view.py` 和 `plot_minimap.py` 同步滚动范围，收窄后若未占满视口则在底部留空。原有恢复等高、窗口缩放、框选、多视图和工程读写继续使用同一份布局。
- **实测**　从[等高状态](assets/ui-phase2/lane-resize-start.png)拖动第 2 条下边缘 55 px。[原实现](assets/ui-phase2/lane-resize-before.png)把第 3 条从 72.5 px 压到 47 px。[修复后](assets/ui-phase2/lane-resize-fixed.png)第 2 条为 127.5 px，其余 7 条保持 72.5 px。再将第 3 条缩小 18 px，滚动范围从 55 px 变为 37 px。按单位分组重复验证通过。深色 100 条泳道中第 51 条由 67 px 增至 162 px，其余 99 条保持 67 px，滚动到底、窗口改为 1512×910 及恢复等高均通过。
- **会话切换**　一次回归在切换视图后缺少共轴组高度。复测还发现 `has_data()` 在仅收到首批数据时即可为真。拖动结束即同步设置，正式会话接手前保留临时预览期间的泳道高度。跨泳道和工程恢复用例等待正式会话就绪，另以两次临时数据和一次正式会话独立验证流式期间的调高、移除和清空。
- **复核入口**　图形探针在本机 `tmp/ui-phase2/`，分别为 `y_units.py`、`y_sweep.py`、`lanes.py`、`hundred_lanes.py`。定向回归见 `lane-extended.log`，构建及启动自检见 `y-lanes/{build,onedir,app}.log`。项目内新增绘制文字断言与独立拖动回归，覆盖普通、按单位分组、最后一条以及跨滚动临界点。2 倍缩放仅用离屏平台测试 Y 列。

- **验证结果**　含本次修复的应用代码全量 Pytest 350/350、验收 56/56、GUI 自检 9/9、目录版和应用包启动自检通过，见 `tmp/ui-phase1/sol-p2-y-lanes/run-dx40oys7/`。另用仅调整两处会话等待条件的测试副本连续运行 10 轮，5 项共 50 次通过，见 `tmp/ui-phase2/lane-repeat-ready.log`。将等待条件同步回测试后重跑下列定向用例，见 `tmp/ui-phase2/lane-final.log`。

```sh
.venv/bin/python tmp/ui-phase1/verify.py sol-p2-y-lanes --only pytest acceptance selftest selftest-deep selftest-config selftest-fill selftest-parse selftest-progress selftest-progress-monotonic selftest-plot selftest-plot-perf
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_plot_lane_heights.py tests/test_workspace_phase2_workbench.py tests/test_plot_viewport.py tests/test_plot_lane_popup.py tests/test_plot_clipboard.py tests/test_workspace_prototype.py --tb=short
```

## 追加反馈 · 直接操作时间轴与泳道

- **选择时间格式**　右键或双击 X 轴刻度，或单击轴左端的单位或日期，再选「绝对时间（日期 时间）」。也可以打开「视图 → 时间轴格式」。旧入口「视图 → 工作区面板 → 浮动坐标轴设置 → 视图与坐标轴 → 时间口径」仍可用。以上入口共享原有时间格式处理逻辑，预览和导出时间格式继续联动。时间轴显示为绝对时间时，指向刻度可查看含年份和微秒的日期时间。日志缺少有效起始时间时显示原因。
- **手势范围**　普通和按单位分组的泳道使用顶部时间轴，叠加图使用底部时间轴。时间轴拖动仍平移，滚轮仍缩放时间范围。保留游标抓手拖动、双击泳道标题打开大图、波形区右键菜单和框选。信号 X-Y 模式不显示时间轴菜单。自动量程的 Y 轴双击打开该轴的范围编辑，已锁定的 Y 轴双击恢复自动。双击泳道下边缘仅恢复该泳道默认高度。
- **改动边界**　按追加反馈局部修改 `plot_view.py`、`plot_lane_popup.py`、`workspace_controls.py`、`i18n.py`，补测 `test_workspace_prototype.py`。未启动后续阶段整体重构。新增左端时间单位和菜单入口。切换相对秒、毫秒与绝对时间时保留原视窗、游标和 Y 轴范围。进出 Unix 时间戳沿用重新适配时间范围的行为。
- **Cocoa 验证**　1366×768、100% 缩放。原实现中 0.2–1.8 s 的窗口切换绝对时间后回到 0–599.99 s，丢失 A/B 游标。修复后用相同的 `bench_large.blf` 及另一个由 `tests/make_plot_perf_fixture.py` 生成的带 2024-01-01 时间头的 BLF 复测。14 条泳道滚动 180 px，切换时保留窗口和 0.6、1.1 s 两个游标。前两条泳道都从 67 增至 97 px 后，双击第一条下边缘，仅第一条回到 67 px。[时间格式菜单](assets/ui-phase2/time-axis-menu.png)　[绝对时间](assets/ui-phase2/time-axis-absolute.png)　[英文深色菜单](assets/ui-phase2/time-axis-en.png)　[Y 轴双击](assets/ui-phase2/y-axis-editor.png)
- **复核命令**　图形探针及日志在本机 `tmp/ui-phase2/`。打包沿用上文命令，输出目录改为 `tmp/ui-phase2/axis-final/`。

```sh
.venv/bin/python tmp/ui-phase2/axis_final.py after-axis-final
.venv/bin/python tmp/ui-phase1/verify.py sol-p2-axis --only pytest acceptance selftest selftest-deep selftest-config selftest-fill selftest-parse selftest-progress selftest-progress-monotonic selftest-plot selftest-plot-perf
```

定向 67/67、Pytest 353/353、验收 56/56、GUI 自检 9/9、目录版和 macOS 应用包启动自检均通过。详见本机 `tmp/ui-phase2/axis-current.log`、`tmp/ui-phase2/axis-verify.log` 和 `tmp/ui-phase1/sol-p2-axis/run-us9gtcii/`。

## 剩余范围

- 未验证 Windows、高 DPI、多屏热插拔、实机 1920×1080 最大化和全部语言组合。Cocoa 操作使用 Qt 点击、输入和拖放事件，未覆盖从系统文件管理器手动拖入的全过程。MDF 采用合法的压缩 MDF 4.10 测试文件，未使用客户实车数据。
- 阶段 2 已独立提交至本地。实机证据见上文。
