# 阶段 4 · 外部数据导入与批量导出

2026-12-29 CST，依据 [Neil 确认的第三版方案 A](UI_PHASE1_THIRD.md#确认记录2026-12-28) 和 [重构规范](UI_REFACTOR_SPEC.md) 第八、九章。起点为本地 main 的 `21d5685` 和阶段 2、3 待提交工作区。阶段 4 已实现并在 macOS 验证，已独立提交至本地。

## 操作与结果

**外部导入**　从波形工作台添加 CSV 或 Excel。双击预览行设置表头，右键指定时间列或选择信号，在可搜索的列清单编辑名称与单位。详细设置包括日期拼合、Excel 格式、清洗与设备配方。文本文件可改编码与分隔符。预览显示相对秒或 UTC，统计仅覆盖展示样本。

同一份 `bench.csv` 含 60 行数据。Time_ms 每行增加 250，另有 Voltage、Current 和文本 Status。原先毫秒需手动调整，预览将勾选的文本报告为 49 个异常值。现在自动选择相对毫秒，点击仅选数值列并设 V、A 后，50 行预览含 1 行表头，49 行有效，异常值归零。250 ms 显示为 0.25 s。导入真实绘图会话后两路各 60 点，名称和单位一致，范围 0–14.75 s，失败数均为 0。

**批量导出**　加载 `fixtures/multi_channel.blf`，通道 1、2 绑定 `fixtures/demo.dbc`，波形选择 4 项，眼睛隐藏 1 项。原先切页即沿用这 4 项。现在首次进入空选，点击「使用当前波形信号」才复制 4 项。摘要提示其中 1 项未扫描到帧。来源管理复用已有窗口，可展开队列查看进度。

复制视窗得到 0–0.1 s。复位波形至 0–4.99 s，反向放置 A=3.5 s、B=1.5 s，复制 A/B 得到 1.5–3.5 s。两种时间操作均保留导出选择。修改波形选择并核对快照，清空和全选后手动选择通道 1 的 Spd、SpdValid，启动转换。中英文两次读取 `Merged_All_Signals.csv`，列为 timestamp、Spd、SpdValid，201 条数据，首尾 1.5 和 3.5 s。独立回归用例在导出侧删除一项、波形侧移除另一项并移动游标后，核对单信号文件和时间区间。

清空后启动被阻止，显式全选得到 10 个原始信号。菜单和直接启动均校验选择。转换接口以空映射表示全选，空选在创建任务前即返回。失效来源、无效公式、仅支持波形导出的外部项显示原因。游标缺失、非有限、越界、重合或毫秒取整后为空的区间禁用对应操作并提示。

## 实机对照

macOS arm64，Qt Cocoa，DPR 1.0。中文浅色主窗 1366×768，导入窗由 1080×680 调整为 1160×680。英文深色主窗 1280×720，导入窗 1010×636。Qt 日志记录了 JetBrains Mono 字体回退与输入法唤醒提示。

| 操作 | 接手时 | 交付时 |
| --- | --- | --- |
| 首次切到批量导出 | [25.99 ms](assets/ui-phase4/before-export.png) | [29.38 ms](assets/ui-phase4/zh-export.png) |
| 构造并显示导入对话框 | [88.18 ms](assets/ui-phase4/before-import.png) | [108.15 ms](assets/ui-phase4/zh-import.png) |

perf_counter 计时至处理完当前事件，切页关闭动画，中文各单次采样。两项分别增加 3.39 ms 和 19.97 ms，采样受并行任务、字体与缓存影响，稳定差异待多次测量。

中文浅色另见[详细设置](assets/ui-phase4/zh-advanced.png)、[复制选择](assets/ui-phase4/zh-copy.png)、[队列](assets/ui-phase4/zh-progress.png)。英文深色见[导入](assets/ui-phase4/en-import.png)、[详细设置](assets/ui-phase4/en-advanced.png)、[批量导出](assets/ui-phase4/en-export.png)。

## 改动与实现取舍

- `gui/external_import_dialog.py` 负责表格和配方编辑。Rust 的 `external_preview.rs`、`external_table.rs`、`lib.rs` 返回已解析秒数，预检与导入共用 CSV 编码和分隔符设置。原调用默认自动识别。其他开发环境需重建扩展。
- `gui/batch_export.py` 保存导出选择、公式快照、来源标识与区间校验，`gui/main.py` 接入已有信号树、时间框、转换入口及配置。打包登记在 `packaging/FastBLFConverter.spec`。
- 实现选择：保留旧配方及手动勾选，按需点击仅选数值列。隐藏项随波形选择复制，显式全选包含搜索过滤的原始信号。无帧项单独警示。按路径、大小、修改时间和 inode 校验来源，同名换绑需重新选择。文件元数据完全相同时存在识别局限。导出快照限当前工作区，时间沿用毫秒输入精度。
- 新增 `tests/test_workspace_phase4_export.py`，扩展 `tests/test_external_preview_parity.py` 对比相对秒、毫秒、绝对时间、日期拼合、Excel、自定义格式与 GB18030 分号样本的实际会话。校正 `test_dbc_filter.py`、`test_gui_regressions.py` 的跨页联动预期。中文断言在用例内指定语言，涉及 `test_external_import_regression.py`。

## 验证记录

| 项目 | 结果 | 本机日志，默认位于 `tmp/p4/` |
| --- | --- | --- |
| 定向 | 47 通过，9 条警告 | `phase4-targeted.log` |
| 全量 Pytest | 382 通过，11 条警告，235.42 s | `full-final.log` |
| Rust | 228 通过，4 项默认忽略 | `rust-final.log` |
| Acceptance、GUI 自检、Git 保护检查 | 56/56、9/9、通过 | `gate-final.log` |
| release 扩展、PyInstaller 目录版及 .app | 构建成功，两个产物自检均为 2.0.7、kernel=yes | `release.log`、`package-final.log`、`packaged-selftests.log` |
| Cocoa 导入、导出 | 中文浅色与英文深色均通过 | `before.log`、`zh.log`、`en.log`，产物在 `tmp/ui-phase4/cocoa-run/out-{zh,en}/` |

本机复测命令使用临时目录里的超时插件、验证脚本与 Cocoa 驱动。

```sh
scripts/dev_install.sh release
QT_QPA_PLATFORM=offscreen FBLF_CONFIG_DIR="$PWD/tmp/p4/full-final" FAST_BLF_LOG_DIR="$PWD/tmp/p4/full-final-logs" PYTHONPATH="$PWD/tmp/ui-phase3" .venv/bin/python -m pytest -p per_test_timeout --per-test-timeout=30 tests/ -v -s
.venv/bin/python tmp/ui-phase1/verify.py sol-p4-final --only rust acceptance selftest selftest-deep selftest-config selftest-fill selftest-parse selftest-progress selftest-progress-monotonic selftest-plot selftest-plot-perf
PYTHONPATH=. .venv/bin/python tmp/p4/verify-cocoa.py zh
PYTHONPATH=. .venv/bin/python tmp/p4/verify-cocoa.py en
PYINSTALLER_CONFIG_DIR="$PWD/tmp/p4/pyi-cache" .venv/bin/pyinstaller --noconfirm --distpath tmp/p4/pyi-dist --workpath tmp/p4/pyi-work packaging/FastBLFConverter.spec
tmp/p4/pyi-dist/FastBLFConverter/FastBLFConverter --selftest
tmp/p4/pyi-dist/FastBLFConverter.app/Contents/MacOS/FastBLFConverter --selftest
```

早期基线自检遇到编辑中的缩进错误，修复后重跑通过。首次全量运行发现旧测试从导出模式直接启动波形导致超时，随后 6 项旧断言涉及共享勾选和语言环境。修正入口和断言后两轮分别通过 378、382 项。历史日志在 `tmp/p4-base.log`、`tmp/p4/full1.log` 至 `full3.log`。最终验证期间 Git 工作树保护检查通过。

## 交接

接手记录在 `tmp/ui-phase1/sol-p4-base/`。测试及构建使用含阶段 2、3 与期间新增的许可证、清单和说明文件改动的工作树。本次提交仅包含阶段 4。工作区中的阶段 2、3 仍待各自提交，提交时请复核共享文件的上下文。阶段 5 另开会话。Windows 构建与交互、高 DPI、多屏和大数据量实机性能未验证。
