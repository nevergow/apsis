# 波形工作区 · 阶段 1 第二版评审

**2026-12-27　待 Neil 确认。** 基于 `main` 的 v2.0.7（`86c0a7d`）和 [Carbon 与首版原型](UI_PHASE1_REVIEW.md) 继续调整。未提交、未推送、未发版。后续阶段未启动。

[打开三版实机对照](assets/ui-phase1/index.html) · [独立管理窗口](assets/ui-phase1/revised/02b-checked.png) · [窄栏 A/B](assets/ui-phase1/revised/04-ab.png) · [C 与 A/B](assets/ui-phase1/revised/04c-c.png) · [纯净模式](assets/ui-phase1/revised/clean.png) · [测量样本](assets/ui-phase1/revision.json)

**建议优先评审两个取舍。** 数据管理移到独立窗口，主窗口左侧只留已选信号。开启 A/B 后每条信号由 31 px 增至 52 px，第一行始终给 Y，第二行放比较值。原先信号库占用的空间足以容纳更多双行读数，信号很多时仍需滚动。可选方向是仅对高亮行展开比较值，其余行保持单行。本次未加入该选项。

## 试用

在仓库根目录运行，普通启动保留原版。评审进程隔离配置，禁用自动恢复和更新检查。**请用工程副本。** 打开旧工程后按 F5 可能扩大选择并改变视窗，保存或导出前请核对两者。

```sh
.venv/bin/python gui/main.py --workspace-prototype
```

1. 从中央或「文件 → 数据源与信号管理」打开窗口，添加 `fixtures/multi_channel.blf`，给 Ch1 绑定 `fixtures/demo.dbc`，按 F5。核对自动选择的内容，搜索 Spd，保留要查看的信号，点「完成」和「开始预览」。
2. 打开双游标，移动鼠标，再打开 C 游标。比较第一行 Y 和第二行 A、B、ΔY。拖动列头分隔线，双击复位。
3. 用多条信号试选中两行，右键设置曲线样式。再试拖出底部工具栏，按 F11 进入纯净模式，按 Esc 返回。macOS 快捷键中的 Ctrl 对应 ⌘，功能键是否需要 Fn 取决于系统设置。

## 11 条反馈与操作结果

| 项 | 原型处理与验证入口 |
| --- | --- |
| 1 | [文件菜单](assets/ui-phase1/revised/file.png) 可管理日志和 DBC。Ctrl+Shift+D 打开非模态管理窗口，左侧加号或 Ctrl+K 直接聚焦同一窗口的搜索框。选择即时同步，「完成」仅收起窗口。主窗口[只保留已选信号](assets/ui-phase1/revised/03-signals.png)。 |
| 2 | 信号树、左栏、菜单的选中态用对号。父级部分选中仍显示横线。管理窗口的勾选决定是否加入，左栏的勾选只控制显隐，取消显示不移除信号。 |
| 3 | [拖动时](assets/ui-phase1/revised/resize.png)两列标题和单元格随分隔线移动，显示一根纵向参考线。释放后参考线消失。 |
| 4 | 调整常用顶栏、子菜单、[画布](assets/ui-phase1/revised/context.png)、[信号行](assets/ui-phase1/revised/row-context.png)和数据对象的固定命令。采用「仅显示此曲线」「曲线属性」「单位与显示精度」「适配时间轴」等名称。未逐项覆盖所有动态菜单和翻译。 |
| 5 | 「分析 → [批量设置曲线样式](assets/ui-phase1/revised/batch.png)」、画布和信号右键共用一个操作。范围可选高亮行、可见曲线、本视图全部曲线。先开放线宽和线型，均可保持原值。实测只将[两条电压曲线](assets/ui-phase1/revised/batch-result.png)改为 2.5 px 虚线，另两条仍为 1.5 px 实线，原数据会话保持不变。 |
| 6 | F10 [单独收放菜单栏](assets/ui-phase1/revised/hidden.png)，也能在标签栏空白处右键或从画布右键的「工作区显示」恢复。 |
| 7 | 右上角展开按钮或 F11 进入纯净模式，收起菜单、视图标签、底部工具、时间概览和停靠的事件及详细读数。保留左栏和画布游标。Esc 或 F11 恢复原来状态，包含原先隐藏的菜单。Ctrl+B 可单独收放左栏。 |
| 8 | 按住[原工具栏左端手柄](assets/ui-phase1/revised/toolbar.png)直接拖出，单击浮动手柄或「视图 → 工具栏归位」恢复停靠。实测原控件浮出与归位成功。 |
| 9 | 取消计算信号、事件检索的常驻快捷按钮。保留[分析菜单](assets/ui-phase1/revised/analysis.png)和画布右键，事件检索沿用 Ctrl+Shift+F。 |
| 10 | 移除右上角全局设置齿轮。可从「工具 → 全局设置」或 Ctrl+, 进入。信号行内的曲线属性入口保留。 |
| 11 | 第一行优先显示 Y (C)，关闭 C 后随[指针位置](assets/ui-phase1/revised/04b-hover.png)刷新 Y，指针离开时标注 Y (A)，仅有 B 时取 B。第二行同时列 A、B、ΔY。过长数值可悬停或点[详细读数](assets/ui-phase1/revised/06a-wide.png)。 |

**本轮自行选定的细节**包括双行高度、Y 取值优先级、部分选中横线、加号快捷入口、上述新增快捷键、纯净模式保留左栏及批量样式的初始范围。保留各信号原色、轴、单位与插值方式，避免批量设置改变数据含义。浮出的独立读数窗与事件窗不强制关闭。

## 空间与路径

macOS 26.5.2 arm64，Python 3.12.7，PySide6 6.12.0，内核 2.0.7。对照页的 55 张图片为 Cocoa 实机 Qt 控件原图，含原版、首版与修订版。100% 缩放，默认浅色中文，另有深色和英文。空工程、待绑定和管理窗口外，波形场景用同一份脚本生成的实际 BLF 文件和 1 份 DBC，非实车采集。Ch1、240 万帧、6 个报文、24 个信号，选中 4 条，3 泳道，时间范围 0–42 s。

净绘图区沿用[首版口径](UI_PHASE1_REVIEW.md)，按可见泳道内实际绘制范围与窗口客户区面积的比值计算。对照页覆盖空工程、BLF 与 DBC、多信号、窄栏 A/B、数据源收放、底部工具、深色和小屏。数据源收放在本轮对应独立窗口的打开与关闭。

| 场景 | 原版 | 首版 | 修订版 |
| --- | ---: | ---: | ---: |
| 实机 1920×900，三泳道常规布局 | 33.01% | 47.78% | 47.78% |
| 实机 1920×900，已选信号区高度 | 右栏 | 348 px | 814 px |
| 实机 1920×900，启动常驻控件 | 40 | 24 | 14 |
| 实机 1366×768，三泳道 | 21.19% | 37.83% | 37.83% |
| 离屏 1920×1080，三泳道 | 37.98% | 52.97% | 52.97% |

- **实机模式对比。** 1920×900、316 px 左栏，隐藏菜单 51.29%，纯净模式 62.34%。另行收起左栏可达 [75.54%](assets/ui-phase1/revised/no-sidebar.png)。后者只适合展示。常规模式的 70% 目标未达，建议维持目标。实机实际最大化客户区 2560×932，常规 52.12%。指定 1920×1080 最大化条件未实测，离屏纯净模式 65.10%。
- **小屏与缩放。** Cocoa 100%、125%、150%、200% 的实测客户区依次为 1366×768、1500×746、1280×640、1280×640。管理窗口前三项 940×600，最后一项 940×466。控件可见区域和窗口内位置检查通过，含搜索、信号树、解析、完成和主窗口核心操作。系统屏幕可用高度受限，不代表所有缩放下都能完整放入屏幕。
- **路径步数。** 沿用首版计数。空工程到绑定完成由 4 步增至 5 步，中央打开管理窗口多 1 步。解析另计 1 步。关闭管理窗口后再找信号，Ctrl+K、输入、勾选共 3 步，与首版相同，若要收起窗口再加 1 步。已有 A/B 区间导出仍为 4 步。窄栏直接读简短的 A、B 从 1 步减到 0 步。长值仍可 1 步打开宽表。
- **事件与读数。** Voltage > 40 V 持续至少 0.1 s，检出 566 项。纯净模式往返后两面板及 566 项均恢复。[两面板并用](assets/ui-phase1/revised/06-details.png)时净绘图区仅剩 17.16%，适合临时核对或浮出读数。

## 性能复测

单位为 ms，各格为中位数 / 最慢值。实机信号库检索包含 150 ms 防抖。1,250 个报文、10,000 条信号，搜索和展开各 5 次，滚动 100 次，过滤前后的选择一致。百信号测试用 `bench_large.blf` 与 `bench.dbc`，1,224,600 帧，100 条可见信号，每项 16 次，记录 Qt 事件处理耗时。

| 实机操作 | 原版 | 首版 | 修订版 |
| --- | ---: | ---: | ---: |
| 搜索 | 385.27 / 387.43 | 376.28 / 382.21 | 376.08 / 400.22 |
| 全展开 | 67.55 / 81.99 | 81.56 / 86.17 | 81.89 / 90.94 |
| 滚动一步 | 1.95 / 3.74 | 1.26 / 2.89 | 1.59 / 2.56 |
| 100 条悬停 | 15.44 / 16.41 | 13.30 / 14.98 | 17.39 / 18.56 |
| 100 条更新 A 读数 | 16.62 / 18.04 | 14.02 / 15.43 | 17.87 / 18.56 |
| 100 条拖动 A | 19.93 / 30.72 | 18.37 / 46.66 | 21.20 / 27.10 |

修订版展开宽表和浮出读数时，拖动 A 分别为 22.50 / 30.68 和 24.23 / 34.92，刷新读数为 19.18 / 19.96 和 20.02 / 21.20。全程打开会话 1 次、添加信号 3 次，面板动作新增均为 0。仅计 Python 调用，未直接统计 Rust 内部解码。万信号全展开和百信号刷新仍有耗时增加，未判定性能达标。

同机离屏波形基准沿用首版的 1589×714 视口。各版 3 个独立进程，冷加载新建应用缓存，热操作每项合计 18 次。正值代表耗时增加。三轮修订版均通过每轮 24 个尖峰的总览及局部极值检查、过期异步结果丢弃检查。

| 操作 | 原版 | 首版 | 修订版 | 较原版变化 |
| --- | ---: | ---: | ---: | ---: |
| 冷加载 · 首帧 | 152.32 / 159.38 | 142.29 / 159.13 | 142.23 / 148.82 | -6.6% / -6.6% |
| 冷加载 · 稳定 | 341.23 / 344.93 | 307.35 / 311.08 | 307.84 / 308.89 | -9.8% / -10.4% |
| 缩放 · 首帧 | 54.03 / 59.20 | 54.31 / 61.88 | 54.97 / 61.03 | +1.8% / +3.1% |
| 缩放 · 稳定 | 376.97 / 408.41 | 381.61 / 402.38 | 375.74 / 406.00 | -0.3% / -0.6% |
| 平移 · 首帧 | 57.00 / 65.43 | 49.11 / 63.68 | 57.37 / 66.42 | +0.6% / +1.5% |
| 平移 · 稳定 | 393.92 / 401.25 | 394.59 / 402.16 | 389.55 / 401.16 | -1.1% / -0.0% |
| 悬停 · 首帧 | 16.82 / 24.97 | 16.75 / 19.15 | 14.12 / 20.44 | -16.1% / -18.1% |
| 悬停 · 稳定 | 33.51 / 50.64 | 27.72 / 41.68 | 27.48 / 38.16 | -18.0% / -24.7% |
| 拖动 A · 首帧 | 16.22 / 27.41 | 21.78 / 26.60 | 16.34 / 26.20 | +0.8% / -4.4% |
| 拖动 A · 稳定 | 33.35 / 42.46 | 31.85 / 36.45 | 31.73 / 43.38 | -4.8% / +2.2% |
| 拖动 B · 首帧 | 23.13 / 27.45 | 18.03 / 25.53 | 17.18 / 25.16 | -25.7% / -8.3% |
| 拖动 B · 稳定 | 39.60 / 43.95 | 30.02 / 37.50 | 29.60 / 39.30 | -25.2% / -10.6% |

## 验证与缺口

- **通过。** 定向测试 56 项。全量 Rust 228 项、独立 release ignored 4 项、Pytest 325 项（9 条既有 Qt 拖放弃用警告）、Acceptance 56 项、GUI 自检 9 项和工作树保护通过。常规回归使用原版入口，另有 3 个显式原型用例。macOS PyInstaller 构建通过，源码与打包程序均返回 `SELFTEST_OK version=2.0.7 kernel=yes`。离线对照页通过 JavaScript 语法检查和 Chrome 无头浏览器切换、加载 55 张原图的检查。
- **通过。** 4–10 s 视窗，5.50 s 与 8.50 s 的 Voltage 为 33.50 V 和 −35.51 V，和窄窗单样本一致。离屏执行相同 A/B 导出，模拟文件选择并写入临时目录。CSV 有 301 行数据及 1 行表头，3,940 字节，和原版及首版的 SHA-256 一致，均为 `8a12433e426628dbaef1568284b2f7166060d7b8641a10b8452faf0f849d8a8d`。
- **失败，原版可复现。** 旧工程副本重开后选项为空，按 F5 后由原有 4 条变为 24 条，视窗由 0–42 s 变为 0–2 s，共轴关系仍在。宽时间范围的游标读数受像素分桶均值影响，与原始采样可能不同。原型沿用既有数值算法，见[首版的等宽对照](UI_PHASE1_REVIEW.md)。请勿仅凭宽视窗的数值判定原始点。
- **未验证或未实现。** 未实测 Windows、真实双屏拔插和指定分辨率的最大化，未穷举所有菜单对象。部分英文界面仍含旧中文文案。未重新跑首版强制替换旧窗口的兼容探针，旧标签相关 3 项断言仍待处理。保留既有数据绑定、工程与配置逻辑，未实施新排序、跨泳道规则、布局跨会话记忆、统一导入及导出改版。

### 改动与复核入口

`gui/main.py` 提供原型开关及主题、语言、搜索和选择状态接入。`gui/workspace_prototype.py` 组织管理窗口、左栏和模式切换，`gui/workspace_controls.py` 复用已有菜单动作，增加批量样式和可拖手柄。`gui/plot_selected_panel.py` 与 `gui/plot_selected_list.py` 处理列宽、双行读数和命中区域。`gui/plot_view.py` 处理底部留白、停靠与样式同步。两个原型模块均在 `packaging/FastBLFConverter.spec` 登记，定向交互见 `tests/test_workspace_prototype.py`。复用现有信号模型、读数和波形会话。无新解码器、依赖或工程格式变更。

以下命令在仓库根目录执行。辅助脚本和日志仅保留在本机忽略目录 `tmp/ui-phase1/`，截图与测量数据位于 `docs/assets/ui-phase1/`。全量脚本使用已安装的 release 内核及隔离构建的 debug wheel，具体子命令与[首版记录](UI_PHASE1_REVIEW.md)相同。

```sh
QT_QPA_PLATFORM=offscreen FBLF_CONFIG_DIR="$PWD/tmp/ui-phase1/t-config" FAST_BLF_LOG_DIR="$PWD/tmp/ui-phase1/t-log" .venv/bin/python -m pytest -q tests/test_workspace_prototype.py tests/test_signal_state_sync.py tests/test_legend_axis_groups.py tests/test_signal_search.py tests/test_time_range_matrix.py tests/test_external_preview_parity.py tests/test_event_search_panel.py
.venv/bin/python tmp/ui-phase1/verify.py sol-revision
.venv/bin/python -u tmp/ui-phase1/capture_v2.py after-v2
.venv/bin/python -u tmp/ui-phase1/supp_v2.py after-r2-extra
.venv/bin/python -u tmp/ui-phase1/dpi_v2.py verify-dpi
.venv/bin/python -u tmp/ui-phase1/stress_v2.py after-r2-catalog
.venv/bin/python -u tmp/ui-phase1/stress_v2.py after-r2-hundred
QT_QPA_PLATFORM=offscreen .venv/bin/python tmp/ui-phase1/ab_path_v2.py after-output
.venv/bin/python tmp/ui-phase1/wave_v2.py wave-r2-after1
.venv/bin/python tmp/ui-phase1/wave_v2.py wave-r2-after2
.venv/bin/python tmp/ui-phase1/wave_v2.py wave-r2-after3
export QT_QPA_PLATFORM=offscreen FBLF_CONFIG_DIR="$PWD/tmp/ui-phase1/v2-smoke" FAST_BLF_LOG_DIR="$PWD/tmp/ui-phase1/v2-smoke-log" PYINSTALLER_CONFIG_DIR="$PWD/tmp/ui-phase1/v2-pyi-cache"
.venv/bin/python gui/main.py --workspace-prototype --selftest
.venv/bin/pyinstaller --noconfirm --distpath "$PWD/tmp/ui-phase1/v2-pyi-dist" --workpath "$PWD/tmp/ui-phase1/v2-pyi-work" packaging/FastBLFConverter.spec
tmp/ui-phase1/v2-pyi-dist/FastBLFConverter/FastBLFConverter --workspace-prototype --selftest
```

| 本机记录 | 相对 `tmp/ui-phase1/` 路径 |
| --- | --- |
| 回归与打包 | `rev-target.log`、`revision-gate.log`、`sol-revision/run-rmwurh8b/`、`rev-build.log`、`rev-source-selftest.log`、`rev-frozen-selftest.log` |
| Cocoa、键盘、缩放与对照页 | `after-v2-capture_v2.log`、`after-r2-extra-supp_v2.log`、`dpi-v2.json`、`r2-final-view_v2.log` |
| 导出、重开、压力与性能 | `v2-export.log`、`v2-reopen.log`、`after-r2-{catalog,hundred}/stress.json`、`wave-r2-after{1,2,3}.json` |

**确认记录**　已按 11 条反馈修订，尚未收到 Neil 对修订方向的确认。交付后暂停，任何进一步调整仍限阶段 1。后续阶段需明确确认并另行指定。
