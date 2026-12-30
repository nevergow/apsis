# Phase 5 Windows 验收记录 · 2026-12-30

**部分通过。** 测试分支 `test/phase5-windows`，提交 `7562278`。在 Windows 10 22H2（19045.5737）上验证，Python 3.12.16，PySide6 6.12.1，Rust 1.101.0 x86_64-pc-windows-gnu，PyInstaller 6.22.3。原生窗口使用 Qt windows 插件，离屏另计。测试期间系统先后报告两种单屏配置。

## 工程恢复

使用仓库 multi_channel.blf 和 demo.dbc，两个通道绑定同一 DBC。生成双视图中文文件名工程，逐次新建最大化主窗口和缓存，连续打开同一副本两次。另建一份将视图 1 温度信号隐藏的副本，重复两次。

- 打开时已载入共轴分组，信号选择和画布为空。执行 F5 对应的解析动作后选中三条信号，启动预览后画布恢复。这一顺序应保留在操作说明中。
- [视图 1](2-view1.png) 的 Temp1、Ch1 Spd、Ch2 Spd 顺序及两路车速共轴正确。隐藏版本仍保留 Temp1，只有两路车速可见。[视图 2](2-view2.png) 只有 Temp2，无共轴。四次重开均与各自保存前匹配。
- 原生用例覆盖布局持久化、浮窗零重复解码、视口及参考线恢复。双屏转单屏和拔屏的模拟用例通过。实机异缩放双屏迁移、物理拔屏、早期用户工程与配置仍缺样本或设备。

## 最大化与读数

用 tests/make_plot_perf_fixture.py 默认生成 240 万帧。BLF 哈希与 followup/performance.json 相同，DBC 统一 LF 后相同。选 Message_180 的 Voltage、Current、AuxVoltage、AuxCurrent，两路电压共轴，侧栏可见，时间窗 0–42 s。净面积为各泳道实际绘图矩形与画布可见区相交后的面积之和除以主窗客户区面积。

| 环境及截图 | 逻辑屏幕 | 客户区 | 净绘图区 | 10.5 s / 31.5 s |
| --- | --- | --- | ---: | --- |
| [原生 200%](native-200.png) | 1280×720 | 1280×658 | 41.12% | −1.51 / −4.54 V |
| [原生 225%](native-225.png) | 1707×960 | 1707×897 | 54.05% | −1.51 / −4.54 V |
| [进程缩放模拟](logical-1080.png) | 1920×1080 | 1920×986 | 57.97% | −1.51 / −4.54 V |

三组都低于原 70% 目标。模拟使用 QT_SCALE_FACTOR=0.666666667，实机 1920×1080 最大化待验。另一次缩放实验得到 2560×1440 逻辑屏幕，固定等待 1.4 秒时 A/B 还为空，该次未通过。相同逻辑分辨率复测时缩放从 150% 变为 100%，客户区为 2560×1315，净面积占 67.45%，约 79 ms 后两项均正确。因缩放与负载不同，首次延迟原因仍待确认。[几何、读数与恢复记录](results.txt)

## 回归与打包

- Rust 常规测试 228 通过，4 个依赖 bench_huge 的专项未运行。Acceptance 56/56。源码 GUI 自检 9/9，补生成 bench_large 后确认实际输出 PLOT_PERF。
- 原生 12 个测试文件共 90 项，首次完整执行 88 通过、2 失败。关于窗口复制仓库链接后剪贴板读回空串（test_workspace_prototype.py:425），两次复测仍失败。枚举悬停等待 Zero 超时（test_dbc_enum_gui.py:138），两次定向复测及三次单独执行均通过，保留间歇失败记录。
- 使用本机 GNU dev 扩展及 packaging/FastBLFConverter.spec 生成 onedir。真实 EXE 离屏输出 SELFTEST_OK、CONFIG_OK 和 PLOT_OK。绘图项首次缺夹具跳过，复制 multi_channel.blf 和 demo.dbc 到程序目录的 fixtures 后，实际核验 5 个系列、3 种模式和 4 种时间格式。
- 本机未安装 MSVC。构建采用 cargo build --locked --features extension-module 和 Rust 自带链接库，Python 测试环境补齐 fast_blf_core 子模块包结构。未验证 MSVC release、正式 wheel / 绿色压缩包和发布版性能。完整日志及临时探针在本机 tmp/win/。

## 离屏全量回归

`QT_QPA_PLATFORM=offscreen` 下运行 `python -m pytest tests/ -v --tb=short`，389 项中 383 通过、6 失败，耗时 936.55 秒。下列复测单列，未改写首次统计。

| 失败位置 | 证据及复测 |
| --- | --- |
| test_external_merge_task5.py:94 | 用斜杠拆分 Windows 路径导致 KeyError 'seg1.csv'。临时副本只改为 Path(r.path).name 后合并、拆分和持久化用例通过。 |
| test_n1_security_baseline.py:94 | 全量进程未设置项目内 Cargo 路径。补齐 PATH 和跨平台依赖后，原许可证审计单测通过。 |
| test_panel_tree_expand_toggle.py:49 | 外部数据与 DBC 展开按钮的右边距分别为 1001 和 1000 逻辑像素。原生单测也复现。 |
| test_v101_fixes.py:162 | 英文设置栏最小建议宽度 541，目标 392。离屏单测同样失败，原生单测通过。 |
| test_workspace_lifecycle_persistence.py:438 | 中文 252 px 侧栏的读数按钮宽 60，建议宽 83。原生套件通过。 |
| test_workspace_prototype.py:678 | Y 列长值内容宽度 241，测试预期 324。原生套件通过。 |

优先在干净的本地桌面复核剪贴板及 1 px 对齐差异，再复测枚举悬停和大窗口点查。三项仅在离屏失败的文字度量断言需要对照字体与 DPI 排查。本轮只记录验证结果，未修改应用或测试源码。
