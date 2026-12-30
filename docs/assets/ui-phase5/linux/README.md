# 阶段 5 · Linux (Ubuntu 24.04 x86_64) 适配与实测记录

- **测试基线**：基于 `test/phase5-windows` (`7562278`)，新增 Linux 适配提交（`feat/linux-support`）。
- **测试环境**：Ubuntu 24.04.5 LTS (`x86_64`)，4 vCPU Intel Xeon Platinum 8581C @ 2.10 GHz，15 GiB RAM，Python 3.12.16，PySide6 6.12.1，Rust 1.100.0，`Xvfb 1920×1080x24` + `openbox` (`QT_QPA_PLATFORM=xcb`) 与 `offscreen`。
- **随附文件**：
  - [`linux-x11-1080p-maximized.png`](linux-x11-1080p-maximized.png)：1920×1080 X11 最大化浅色中文（240 万帧夹具、4 信号、两电压共轴 3 泳道、0–42 s、侧栏 315 px、20 px 泳道标题，净绘图区 `59.60%`）。
  - [`linux-x11-1080p-en-dark.png`](linux-x11-1080p-en-dark.png)：1920×1080 X11 深色英文（含重开恢复的共轴组、`ƒ DoubleV` 公式与 `4–10 s` 视窗，零中文 UI 泄漏）。
  - [`linux_phase5_results.json`](linux_phase5_results.json)：X11 1080p 面积、游标精度、566 条事件检索与重开恢复原始 JSON。
  - [`linux_perf.json`](linux_perf.json)：240 万帧 / 24 信号 / 24 黄金尖峰离屏基准（`repeat=5`，峰值 RSS `260.4 MiB`）。

## 回归汇总

- **Rust**：`cargo test --workspace -- --test-threads=1` → **228 passed, 0 failed, 4 ignored**；release `--ignored` 4 项中 2 项通过，另 2 项因仓库不含未跟踪 187 MB `fixtures/bench_huge.blf` 报缺夹具。
- **全量离屏 Pytest**：`QT_QPA_PLATFORM=offscreen pytest tests/ -q` → **390 passed, 0 failed**。
- **X11 (`xcb` + `openbox`) 定向 8 组**：**53 passed, 0 failed**（`69.00 s`）。
- **Acceptance + GUI 自检**：`tests/acceptance.py` **56/56**；`--selftest` / `--selftest-deep` / `--selftest-config` / `--selftest-fill` / `--selftest-plot` 全过。
- **Linux 便携包**：`scripts/build_linux_portable.sh` 产出 `onedir` (`273 MB`) + `FastBLFConverter-linux-x86_64.tar.gz` (`99 MB`)，顶层完整携带 `LICENSE` / `THIRD_PARTY_NOTICES.md` / `LICENSES/`，**0** 漏网 GPL/排除 Qt 模块，**0** 缺失 `ldd` 引用，`fast-blf-cli --help` 与 `FastBLFConverter --selftest`（`offscreen` + X11 `xcb`）均返回 `SELFTEST_OK version=2.0.7 kernel=yes`。
- **DPI 缩放**：`QT_SCALE_FACTOR` 1.0 / 1.25 / 1.5 / 2.0 均按分数透传生效（`1920×1061` / `1536×849` / `1280×707` / `1000×640`），英文界面零中文 UI 泄漏。
- **未覆盖项**：物理双屏异缩放拔插与 Windows 原生/`.exe` 实机验收仍需对应物理设备。
