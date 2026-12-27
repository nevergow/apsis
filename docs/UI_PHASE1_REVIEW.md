# 波形工作区原型评审 · 阶段 1 首版存档

> **当前试用请看[第二版评审](UI_PHASE1_REVISION.md)。** 下文保留首版的操作、基线与测试记录。第二版已改为独立数据管理窗口，左侧只留已选信号。

**2026-12-27　待 Neil 确认，未进入阶段 2。** 基线为 `main` 上的 v2.0.7（`86c0a7d`）。本轮在 Carbon 已接入的原型上继续，未提交、未推送、未发版。

[打开八场景前后对照](assets/ui-phase1/index.html) · [测量数据](assets/ui-phase1/measurements.json) · [原型入口](../gui/workspace_prototype.py) · [验收口径](UI_REFACTOR_SPEC.md#131-可测量的验收基线)

**建议 Neil 先看多信号、窄栏 A/B、底部工具三组。** 实机 1920×900 下，三泳道净绘图区从 33.01% 提升至 47.78%。代价是左侧信号库默认高度从 736 px 缩至 426 px，窄栏查看完整 A/B 需要展开读数。请确认是否接受左侧上下分区、默认约 55∶45、底部按需展开的方向。**70% 目标仍未达到**，建议保留目标并固定比较条件。

## 试用与边界

在仓库根目录运行。常规启动保留原版界面。

```sh
.venv/bin/python gui/main.py --workspace-prototype
```

1. 在中央点「添加日志」，选 `fixtures/multi_channel.blf`。给 Ch1 添加 `fixtures/demo.dbc`，按 F5。解析可能自动勾选信号，先核对「已选」。
2. 搜索 `Spd`，保留 Ch1 的 VehSpd / Spd，点「开始预览」。点眼睛检查隐藏与恢复。点「数据源」试展开、固定、收起，再拖动信号库与当前信号之间的分隔线。
3. 点「双游标」，在「当前信号」标题处打开「详细读数」（窄栏为「读数」）。试用浮窗与回停。再从画布左下打开「事件检索」。屏幕较矮时建议先收起条件或浮出读数。
4. **只用副本评审旧工程。** 本次旧工程重开并按 F5 后，4 条选中项变成 24 条。核对选项和时间范围后再导出，避免覆盖原工程。隔离配置不会阻止用户主动保存或覆盖文件。

### 关键决定与取舍

- **复用单一状态。** `gui/workspace_prototype.py` 重排原有分区和 `SelectedSignalsPanel`。选择来自现有模型，波形和宽表仍用原来的会话与读数。没有新增解码器、格式、业务状态或依赖。
- **按需占用空间。** 以一行摘要收纳日志与外部数据，有 BLF 且尚未绑定任何 DBC 时显示警告。点开后显示既有面板。未固定时，成功载入预览会收起管理区。选择与读数同列，右栏、顶部信号标签和收起状态的读数条在原型中隐藏。眼睛控制显隐，移除另有入口。原坐标轴范围编辑改从已有浮窗打开。
- **未经单独指定的试用选择。** 增加命令行开关和 `FBLF_WORKSPACE_PROTOTYPE=1`，标题标记原型，使用配置目录下的 `workspace-review` 子目录，评审进程关闭自动恢复和更新检查。侧栏沿用 316 px，分区默认 55∶45，比例只在本次会话保持。小于 280 px 时缩短读数按钮。事件检索沿用既有面板与快捷键。去掉重复品牌标记，保留顶部全局菜单。
- **仅作占位或未接通。** 统一通道绑定和列头快照排序在提示中标明。多通道部分漏绑、全来源统一检索与异常诊断、专门拖柄和跨泳道规则、跨次启动的比例与固定记忆、全局导航重构、导入与批量导出改版均未实施。多个底部面板同时打开仍需手动调高度。英语界面还可见部分旧中文文案。
- **代码边界。** `gui/main.py` 接入启动、布局、语言、主题和刷新，`gui/plot_view.py` 处理底栏、浮窗回停和 Y 轴编辑，`gui/plot_selected_list.py` 仅在原型中绘制眼睛并给单位多留 2 px。`packaging/FastBLFConverter.spec` 登记新模块，`tests/test_workspace_prototype.py` 验证交互。Rust、工程格式和计算路径未改。

## 实机截图

macOS 26.5.2 arm64，Python 3.12.7，PySide6 6.12.0，内核 2.0.7。以下均为 Cocoa 实机主窗口的 Qt 原图，100% 缩放，中文。除 7 为深色、8 为 1366×768 外，均为浅色、1920×900 客户区。第 2–8 组使用按项目脚本生成的真实 BLF 与 DBC 文件（非实车采集），Ch1、240 万帧、6 个报文、24 个信号。第 3–8 组选 4 条、3 条泳道，视窗 0–42 s。对照版打开旧右栏以展示同等信息。

| 场景 | 原版 | 原型 | 核对结果 |
| --- | --- | --- | --- |
| 1 空工程与待绑定 | [空](assets/ui-phase1/before/01-empty.png) · [日志](assets/ui-phase1/before/01b-need-dbc.png) | [空](assets/ui-phase1/after/01-empty.png) · [日志](assets/ui-phase1/after/01b-need-dbc.png) | 0 文件与 1 BLF、0 DBC 两种状态。四个引导入口，收起仍见警告 |
| 2 信号库 | [原图](assets/ui-phase1/before/02-library.png) | [原图](assets/ui-phase1/after/02-library.png) | 搜索 Voltage，0 已选，列表默认可见行数下降 |
| 3 多信号 | [原图](assets/ui-phase1/before/03-signals.png) | [原图](assets/ui-phase1/after/03-signals.png) | Voltage 与 AuxVoltage 共轴，Current、AuxCurrent 独立。左下显示 C 读数 |
| 4 窄栏 A/B | [紧凑](assets/ui-phase1/before/04-ab.png) · [宽表](assets/ui-phase1/before/06a-wide.png) | [紧凑](assets/ui-phase1/after/04-ab.png) · [宽表](assets/ui-phase1/after/06a-wide.png) | 252 px 信号栏优先显示 ΔY，长名称截短。底部宽表显示完整 A、B、ΔY |
| 5 数据源 | [展开](assets/ui-phase1/before/05a-open.png) · [收起](assets/ui-phase1/before/05b-closed.png) | [展开](assets/ui-phase1/after/05a-open.png) · [收起](assets/ui-phase1/after/05b-closed.png) | 信号库与当前信号高度 426/348 → 310/254 → 426/348 px，画布宽度不变 |
| 6 底部工具 | [原图](assets/ui-phase1/before/06-details.png) | [原图](assets/ui-phase1/after/06-details.png) | Voltage > 40 V 持续至少 0.1 s，均检出 566 项。收起条件、将事件区调至 205 px 后可同时检查波形、事件和读数 |
| 7 深色 | [原图](assets/ui-phase1/before/07-dark.png) | [原图](assets/ui-phase1/after/07-dark.png) | 共轴、电流、事件高亮、A/B 与选中行可辨。未做量化对比度审核 |
| 8 小屏 | [展开](assets/ui-phase1/before/08-small.png) · [折叠](assets/ui-phase1/before/08-fold.png) | [展开](assets/ui-phase1/after/08-small.png) · [折叠](assets/ui-phase1/after/08-fold.png) | 全折叠后两个 34 px 标题向上靠拢，留白在末尾。补充 [英文窄栏](assets/ui-phase1/after/09-english-ab.png) |

### 绘图区和缩放

分母为客户区。三组百分比依次表示可见画布控件、可见泳道矩形、**净绘图区**。最后一组对 `_lane_group_rects()` 取 `_lane_plot_bounds()`，与可见区域求交后求和，排除侧栏、整行工具栏、轴区、泳道标题和上下留白。浮动标记覆盖的少量像素未逐个扣除，净值仍是几何上限。控件面积不能用作 70% 达标依据。

| 条件 | 控件 原→新 | 泳道 原→新 | 净绘图区 原→新 |
| --- | ---: | ---: | ---: |
| 实机 1920×900 | 53.30 → 72.73% | 42.64 → 59.88% | 33.01 → 47.78% |
| 实机 1920×932，申请高 1080 后受屏幕约束 | 53.78 → 73.09% | 43.34 → 60.53% | 34.03 → 48.85% |
| 实机最大化 2560×932 | 60.34 → 76.76% | 49.75 → 64.58% | 39.07 → 52.12% |
| 实机小屏窗口 1366×768 | 40.83 → 65.15% | 29.77 → 50.47% | 21.19 → 37.83% |
| **离屏** 1920×1080，100% | 55.62 → 74.49% | 46.00 → 63.05% | **37.98 → 52.97%** |

- **未达标。** 离屏结果离目标差 17.03 个百分点。原版 1920×900 手动关右栏后净值为 41.47%，原型在相同宽度下还增加 6.31 个百分点。建议保留 70%，锁定三泳道与同等信息量，把减少重复高度、简化泳道标题与底部留白作为后续评审方向。不要用全幅、隐藏左栏或改变分母过关。
- **实机覆盖有限。** 物理屏幕 2560×1080，可用 2560×960，无法实测指定的 1920×1080 最大化。Cocoa 通过 Qt 调整缩放，100%、125%、150%、200% 实际客户区分别为 1366×768、1500×746、1280×640、1280×640。核心控件在客户区内且有可见区域。此项只检查常规状态，不保证所有文本、屏幕外部分或两块底栏同时打开均可见。离屏补测 1536×864、1280×720、1280×720。缺 Windows、不同物理 DPI 屏、双屏拔插与完整损坏布局恢复验证。

## 路径与正确性

按点击、快捷键、一次连续输入、一次完成选文件或目录各计 1 步。等待、后台处理、鼠标移动不计。文件与目录对话框在离屏探针中返回指定路径，焦点定位和菜单计数按可见界面拆分。保留原有导出策略，默认 CSV。

| 起点 → 终点 | 原版 | 原型 | 路径 |
| --- | ---: | ---: | --- |
| 空工程 → Ch1 绑定完成 | 4 | 4 | 添加日志、选 BLF、添加 DBC、选 DBC。入口从两处侧栏移到中央，F5 解析另计 1 步 |
| 已解析、未勾选 → 新增一个信号 | 3 | 3 | 聚焦搜索、输入 Voltage、勾选目标行。若尚未绘图，开始预览再加 1 步 |
| 已有有效 A/B → 写出文件 | 4 | 4 | 导出菜单、按 A/B 游标区间批量导出、开始转换、选目录。若从没有游标起算，开启双游标和分别拖动 A/B 共加 3 步 |
| 窄栏双游标 → 读完整 A/B | 1 | 1 | 原版展开底部实时读数，原型点当前信号旁的「读数」 |
| 两个管理分区已展开 → 全收起 | 2 | 1 | 原版分别收起，原型点一次摘要。空工程访问日志管理明细则从 0 步变 1 步 |

启动时主窗口可见按钮 39 → 23，输入与组合框各版合计 1 个，可见交互控件合计 **40 → 24**。按可见矩形非空的 `QAbstractButton`、`QLineEdit`、`QComboBox` 计，含禁用按钮，未计菜单项、树节点、画布自绘对象。主要收益是减少常驻控件，三条主路径步数持平。

- **通过 · 实际导出。** 视窗 4–10 s，Ch1 / Message_180 / Voltage，A/B 设为 5.5 和 8.5 s。两版 CSV 含表头共 302 行、3940 字节，首尾为 33.50 和 −35.51 V，SHA-256 同为 `8a12433e426628dbaef1568284b2f7166060d7b8641a10b8452faf0f849d8a8d`。首次探针在默认 0–2 s 视窗尝试放置窗外游标，实际仍为 0.5–1.5 s。指定正确视窗后复核了游标、批量区间和文件。
- **失败 · 宽视窗游标与原始样本不总一致。** 0–42 s 视窗，10.5、31.5 s 两个时刻各取 ±0.5 ms 窄窗单样本，Voltage 为 −1.51、−4.54 V。两版强制相同 1290 px 画布时与样本相同，两版 1599 px 时都显示 −1.68、−4.37 V。现有 `PlotCanvas._bucket_sample` 优先取像素桶均值，宽度变化会改变读数。缩至上述 4–10 s 后，两版读数和窄窗样本相符。未更改数值算法，评审时不要将宽视窗读数当作原始点。
- **失败 · 既有工程恢复。** 原版保存的 `Review.fbc` 含 4 个选中键、共轴及 0–42 s 视窗。原版离屏和原型 Cocoa 在独立配置中重开都找到 1 BLF、1 DBC，无缺失，但没有选中项。F5 后变为全 24 条，开始预览后视窗为 0–2 s。第二视图为空，切回首视图保留共轴，未恢复原来的 4 条选择。未修改工程恢复流程。此例与配方、外部数据和配置回归通过并不矛盾。
- **部分通过 · 兼容探针。** 将原型适配器加到旧测试创建的窗口后，12 项中 9 项通过，覆盖同名外部信号、预设与配置、配方、共轴、多表导入与工程往返。另 3 项均在旧顶部标签列表断言失败，原型已隐藏并清空该列表。未放宽仓库测试。独立静态数据探针对加载、隐藏、恢复、移除、重加、清空、清空后重加共 7 个状态核对当前信号、画布、可见项、读数和原数据，均通过。全量回归也覆盖了消失屏幕坐标回退，未实测双屏拔插。

## 性能基线

各栏为**中位数 / 最慢值**，单位 ms。变化率按原始样本计算，正数代表更慢。本机短序列用于评审，不能据此断言整体性能已通过。

### Cocoa 信号库与读数

1920×900，浅色中文，100%。生成 1250 个报文、每个 8 信号的 DBC。检索 `Sig1234` 包括 150 ms 防抖，等到筛选计时结束且有绘制事件。检索与展开各 5 次，连续滚动 100 次。每轮清除过滤后原勾选保留。

| 项目 | 原版 | 原型 | 变化 |
| --- | ---: | ---: | ---: |
| 10,000 信号搜索 | 385.27 / 387.43 | 376.28 / 382.21 | −2.3% / −1.3% |
| 全部展开 | 67.55 / 81.99 | 81.56 / 86.17 | +20.7% / +5.1% |
| 滚动一步 | 1.95 / 3.74 | 1.26 / 2.89 | −35.3% / −22.5% |

100 条已选且可见，`fixtures/bench_large.blf` 与 `bench.dbc`，1,224,600 帧。每组每项 16 次，记录派发与处理 Qt 事件的耗时，未等待所有异步绘制完成。每格表示原版 → 原型。

| 面板 | 悬停 | 设 A 刷新读数 | 拖动 A |
| --- | --- | --- | --- |
| 原右栏 / 新左栏 | 15.44 / 16.41 → 13.30 / 14.98 | 16.62 / 18.04 → 14.02 / 15.43 | 19.93 / 30.72 → 18.37 / 46.66 |
| 底部宽表 | 15.36 / 22.27 → 14.98 / 16.46 | 15.52 / 17.94 → 16.42 / 22.51 | 19.78 / 41.46 → 18.81 / 41.41 |
| 读数浮窗 | 17.41 / 20.03 → 16.39 / 17.72 | 17.53 / 19.56 → 16.65 / 17.71 | 22.27 / 39.38 → 20.41 / 44.60 |

两版从停靠、打开宽表、浮出到关闭，累计 `open_plot_session` 1 次、`add_signals` 3 次，面板动作新增均为 0。只统计 Python 到内核的调用，未直接计数 Rust 内部解码。库全展开较慢，左栏拖动最大值上升 51.9%，宽表读数最大值上升 25.5%，保留为待复测项。

### 相同波形视口

复用 `tests/bench_plot_perf.py`，离屏 1×，两版各 3 个独立进程、每次新建应用缓存，未清除系统文件缓存。原版关右栏，窗口 1920×900。原型窗口 1920×828，抵消节省的 72 px，确保两边滚动视口均为 **1589×714**，完整画布均为 1589×2782。使用同一 240 万帧、24 信号文件。冷缓存从添加文件到首绘或稳定，每版 3 份样本。热缓存各动作每轮 6 次，每版共 18 次。稳定计至最后绘制或查询结束，排除 250 ms 静默等待。

| 操作 | 原版 | 原型 | 变化 |
| --- | ---: | ---: | ---: |
| 冷缓存加载 · 首帧 | 152.32 / 159.38 | 142.29 / 159.13 | -6.6% / -0.2% |
| 冷缓存加载 · 稳定 | 341.23 / 344.93 | 307.35 / 311.08 | -9.9% / -9.8% |
| 缩放 · 首帧 | 54.03 / 59.20 | 54.31 / 61.88 | +0.5% / +4.5% |
| 缩放 · 稳定 | 376.97 / 408.41 | 381.61 / 402.38 | +1.2% / -1.5% |
| 平移 · 首帧 | 57.00 / 65.43 | 49.11 / 63.68 | -13.9% / -2.7% |
| 平移 · 稳定 | 393.92 / 401.25 | 394.59 / 402.16 | +0.2% / +0.2% |
| 悬停 · 首帧 | 16.82 / 24.97 | 16.75 / 19.15 | -0.4% / -23.3% |
| 悬停 · 稳定 | 33.51 / 50.64 | 27.72 / 41.68 | -17.3% / -17.7% |
| 拖动 A · 首帧 | 16.22 / 27.41 | 21.78 / 26.60 | +34.3% / -3.0% |
| 拖动 A · 稳定 | 33.35 / 42.46 | 31.85 / 36.45 | -4.5% / -14.2% |
| 拖动 B · 首帧 | 23.13 / 27.45 | 18.03 / 25.53 | -22.0% / -7.0% |
| 拖动 B · 稳定 | 39.60 / 43.95 | 30.02 / 37.50 | -24.2% / -14.7% |

六轮各通过 24 个独立尖峰的总览与局部极值核对，并通过旧异步结果丢弃检查。拖动 A 的首帧中位增加 5.56 ms，稳定时间中位减少 1.50 ms。建议在相同设备增加轮数，复测 A/B 方向差异和百信号长尾，不降低性能与正确性要求。

## 验证与交接

| 检查 | 原版 | 原型工作树 |
| --- | --- | --- |
| Rust 常规 / 单独 release ignored | 228 / 4 通过 | 228 / 4 通过 |
| Pytest 全量 | 322 通过 | 324 通过，原有 9 条拖放事件弃用警告 |
| Acceptance / GUI 自检 / 工作树保护 | 56 / 9 / 通过 | 56 / 9 / 通过 |
| 定向回归 | — | 55 通过，含 2 个原型用例 |
| 构建与启动 | — | PyInstaller 生成本机 onedir 和 .app。源码与 onedir 原型自检均为 `SELFTEST_OK version=2.0.7 kernel=yes` |
| 对照页 | — | 隔离的无头 Chrome 核对 8 场景、24 张配对图片尺寸、前后切换和键盘导航，通过 |

常规回归运行原有默认入口，另有显式原型用例。未修改 Rust，沿用已安装的 release 内核，单独构建隔离的 debug wheel 跑进度自检。以下为本机实际执行的主要命令，辅助脚本和运行日志位于已忽略的 `tmp/ui-phase1/`，不随提交携带。截图和 [测量样本](assets/ui-phase1/measurements.json) 保留在仓库目录中。

```sh
.venv/bin/python tmp/ui-phase1/verify.py sol-before
QT_QPA_PLATFORM=offscreen FBLF_CONFIG_DIR="$PWD/tmp/ui-phase1/t-config" FAST_BLF_LOG_DIR="$PWD/tmp/ui-phase1/t-log" .venv/bin/python -m pytest -q tests/test_workspace_prototype.py tests/test_signal_state_sync.py tests/test_legend_axis_groups.py tests/test_signal_search.py tests/test_time_range_matrix.py tests/test_external_preview_parity.py tests/test_event_search_panel.py
.venv/bin/python tmp/ui-phase1/verify.py sol-after
export QT_QPA_PLATFORM=offscreen FBLF_CONFIG_DIR="$PWD/tmp/ui-phase1/smoke" FAST_BLF_LOG_DIR="$PWD/tmp/ui-phase1/smoke-log"
.venv/bin/python gui/main.py --workspace-prototype --selftest
PYINSTALLER_CONFIG_DIR="$PWD/tmp/ui-phase1/pyi-cache" .venv/bin/pyinstaller --noconfirm --distpath "$PWD/tmp/ui-phase1/pyi-dist" --workpath "$PWD/tmp/ui-phase1/pyi-work" packaging/FastBLFConverter.spec
tmp/ui-phase1/pyi-dist/FastBLFConverter/FastBLFConverter --workspace-prototype --selftest
```

回归脚本依次执行 `cargo test --workspace -- --test-threads=1 --show-output`、`cargo test --release --workspace -- --ignored --nocapture --test-threads=1`、`.venv/bin/python -m pytest tests/ -q`、`.venv/bin/python tests/acceptance.py` 和 `gui/main.py` 的 selftest、deep、config、fill、parse、progress、progress-monotonic、plot、plot-perf。构建日志有本机环境与字体回退提示，不影响本次退出码。

本地证据索引如下。探针从项目根目录以 `.venv/bin/python tmp/ui-phase1/<脚本>.py <参数>` 启动。Cocoa 与离屏探针在不同进程运行。样本来自本机已有的 plot_perf 夹具，可用 `tests/make_plot_perf_fixture.py --out-dir <新目录>` 按默认规模生成，哈希见测量数据。

| 项目 | 脚本和参数 | 相对 `tmp/ui-phase1/` 的记录 |
| --- | --- | --- |
| 全量、构建 | 上述命令 | `before.log`、`after.log`、`sol-before/run-78tg3t5w/`、`sol-after/run-1fy3ny5a/`、`target-final.log`、`build.log`、`source-selftest.log`、`frozen-selftest.log` |
| 实机 / DPI | `compare.py before-final`、`compare.py after-final`、`dpi_final.py dpi` | 两个同名目录的 `results.json`、`dpi-final.json`、`tabs-check.log` |
| 游标 / 导出 | `check.py` 参数 before-refetch、after-refetch，`ab_path.py` 参数 before-export、after-export | 两组 `raw.json`、`*-refetch-check.log`、`before-path.log`、`before-export.log`、`after-export.log` |
| 工程 / 兼容 | `project.py` 参数 before-project、before-reopen、after-reopen，另跑 `compat.py` 与 `state.py after-state` | `Review.fbc`、`before-reopen.log`、`after-reopen-project.log`、`compat.log`、`state.log` |
| 压力 / 波形 | `stress.py` 参数 {before,after}-paired-{catalog,hundred}，`wave_paired.py` 参数 wave-{before1,after1,after2,before2,before3,after3} | 各目录的 `stress.json`、`wave-*.json`、`metrics.log` |

**确认记录**　Neil 尚未确认。意见与结论待记录，若需调整仍留在阶段 1。本轮变更由提交负责人复核后独立提交。仅在 Neil 明确确认且另行指定下一阶段后继续。
