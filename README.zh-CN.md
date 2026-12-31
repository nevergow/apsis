<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-apsis-centered-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/banner-apsis-centered-light.png">
    <img alt="Apsis — 每道波形，皆有来处。高速离线多源时序与波形分析工作台" src="docs/assets/banner-apsis-centered-light.png" width="100%">
  </picture>
</p>

<p align="center">
  <a href="README.md"><strong>English</strong></a> · <strong>简体中文</strong>
</p>

<p align="center">
  <a href="https://github.com/nevergow/apsis/releases/latest"><img src="https://img.shields.io/github/v/release/nevergow/apsis?style=flat-square" alt="最新版本"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--only-blue.svg?style=flat-square" alt="GPL-3.0-only 许可证"></a>
  <a href="https://github.com/nevergow/apsis/actions/workflows/ci.yml"><img src="https://github.com/nevergow/apsis/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
</p>

<p align="center">
  <a href="#支持的数据源与输出">数据源与格式</a> ·
  <a href="#核心能力">核心能力</a> ·
  <a href="#下载与安装"><strong>下载桌面版</strong></a> ·
  <a href="#快速上手">快速上手</a> ·
  <a href="#性能实测">性能实测</a> ·
  <a href="#cli-与-ai-接入mcp">CLI 与 MCP</a> ·
  <a href="#开发者指南">开发者指南</a>
</p>

# Apsis

> **每道波形，皆有来处。** *Every signal tells a story.*

**Apsis** 是一款由 Rust 驱动的高速离线多源时序与波形分析工作台，面向 Windows、macOS 和 Linux。它平等支持通用表格 / 台架数据（CSV、TSV、Excel）与工程二进制日志（ASAM MDF 3.x / 4.x、INCA DAT、Vector BLF + DBC），让你在保留单帧瞬时极值的前提下同轴对比、排障与批量导出。

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/ui-phase5/zh-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/ui-phase5/zh-light.png">
    <img alt="Apsis 多源时序与波形分析主工作台" src="docs/assets/ui-phase5/zh-light.png" width="100%">
  </picture>
</p>

## 支持的数据源与输出

| 类别 | 支持格式 | 核心能力与说明 |
| --- | --- | --- |
| **通用表格与台架数据** | `.csv` · `.tsv` · `.xlsx` · `.xls` | 50 行所见即所得预览清洗、多 Sheet 切换、10 类时间戳与拆分 `Date+Time` 识别、编码/分隔符覆盖、多文件按时间纵向拼接、可复用设备导入配方。 |
| **测量与标定日志** | `.mf4` · `.mdf` · `.dat`（ASAM MDF 3.x & 4.x / INCA DAT） | 原生纯 Rust 解析，支持 MDF 4.x `##DZ`（Deflate / 转置压缩）、`##DL` / `##HL` 分块链表、虚拟时间主通道、失效位与 `##CC` 物理换算，**无需 DBC**。 |
| **车载总线日志** | `.blf`（Vector CAN / CAN FD）+ `.dbc` | 多文件按录制时间自动合并、1–64 通道按需绑定 DBC、单文件报错行内提示不阻断其他通道、完整 `VAL_` 枚举文本显示与导出。 |
| **多源融合与工程** | 任意组合 · `.fbc` | 任意格式混拖入同一工作区、手动与斜率边沿 Δt 时间对齐；轻量 `.fbc` 工程仅记录相对路径、指纹与视图状态（不内嵌原始大数组），支持最近工程快速恢复。 |
| **导出与分享** | `.csv` · `.parquet` · `.xlsx` · `.html` | 按报文/源拆表或 `1–500 Hz` 合并宽表；`.xlsx` 超单表上限自动无损降级 CSV；内嵌 ECharts 的零外链离线交互式 HTML 报告与剪贴板高清截图。 |

## 核心能力

- **亿级样本秒开，缩放永不丢尖峰**：Rust 内核基于像素级 min/max 极值包络金字塔与离屏缓存渲染，缩小查看数小时长时序日志时，单帧电压跌落与电流过冲依然清晰可见。
- **异构多源同轴对齐与清洗**：把 CSV / Excel 台架记录、MDF4 / DAT 标定数据与 BLF 总线日志放进同一时间轴；内置 50 行真实内核预览、表头与编码清洗、手动及斜率边沿 Δt 对齐。
- **为排障打造的现代工作台**：支持多车道、同单位、叠加、单轴与共轴分组视图，配备 A/B 双游标精确测算 Δt / 1/Δt / Δy、X-Y 关联图、独立浮动实时读数面板，以及一键全幅纯净模式（`F11`）。
- **声明式公式编辑器、非模态事件检索与时间轴标注**：内联信号胶囊、分类函数库、公式模板与命名计算变量（未缓存依赖自动后台预取）；支持按阈值/比较、状态变化、边沿斜率非模态检索，结果可一键跳转、导出 CSV 或生成随 `.fbc` 与 HTML 报告保存的时间轴标注。
- **原生无头 CLI 与 stdio MCP 接入**：解码、统计、公式求值、事件扫描与离屏 PNG 渲染全部在本地 Rust 内核执行（零 PySide6 依赖），让 AI Agent 仅消费精炼摘要与受限包络，避免塞入百万行原始数组。
- **100% 离线、免安装 Python、无需管理员权限**：提供绿色便携桌面包，内置简体中文 / 英文与浅色 / 深色主题，适配实验室与涉密内网环境。

## 下载与安装

前往 [GitHub Releases](https://github.com/nevergow/apsis/releases/latest) 下载对应平台桌面包（完整更新记录见 [Releases](https://github.com/nevergow/apsis/releases) 与 [`docs/releases/`](docs/releases/)，当前已发布版本说明见 [v3.0.1](docs/releases/v3.0.1.md)）。

| 平台 | 当前 Release 产物 | 启动方式 | 说明 |
| --- | --- | --- | --- |
| **Windows x64** | `Apsis-portable.zip` | 完整解压至普通目录后运行 `Apsis.exe` | `onedir` 绿色便携版，免安装、不写注册表、无需管理员权限；请勿在压缩包预览窗口内直接双击运行。 |
| **macOS（Apple Silicon `arm64`）** | `Apsis-macos-arm64.dmg` | 打开 DMG，将 `Apsis.app` 拖入「应用程序」 | 开源构建未做 Apple 商业公证（首次打开见下方提示）；构建目标 `MACOSX_DEPLOYMENT_TARGET=12.0`。 |
| **Linux x86_64** | `Apsis-linux-x86_64.tar.gz` | 解压后运行 `./Apsis/Apsis` | Ubuntu 24.04、X11 环境构建和测试。 |

> 从 v2.x 升级时请解压到新目录，保留原有 `configs/` 和 `.fbc` 工程。Windows 请运行 `Apsis.exe`。

## 快速上手

### 1. 打开 CSV / TSV / Excel 表格数据

1. **拖入文件**：将 `.csv`、`.tsv`、`.xlsx` 或 `.xls` 直接拖入主窗口（或通过 **文件 → 添加文件** `Ctrl+O` 导入）。
2. **50 行预览确认**：在单屏导入预览窗中确认工作表（多 Sheet `.xlsx` 自动优先选中有效数据最多页）、表头行、时间列（支持 10 类时间戳及 `Date+Time` 双列拼合）、编码/分隔符与清洗规则；绿色预览即代表与真实内核解析完全一致。
3. **选列看波形并复用配方**：勾选需要分析的数值列点击确认即可加载波形；同类台架设备可保存为可复用配方，多段同结构文件支持右键按时间纵向拼接。

### 2. 打开 MDF / MF4 / DAT 或 BLF + DBC 工程日志

- **ASAM MDF 3.x & 4.x / INCA DAT（免 DBC）**：直接拖入 `.mf4`、`.mdf` 或 `.dat` 文件，信号名、单位与物理量换算公式自动解析并挂载到专属分组，按 `Ctrl+K` 搜索勾选即可出图。
- **Vector BLF + DBC**：拖入单个或多个 `.blf`（或滚动日志文件夹，自动按时间合并），在数据源管理中按通道（`Ch1`–`Ch64`）绑定对应 `.dbc`，筛选信号后刷新预览。
- **手头暂无日志？** 可直接使用仓库内置的合成样例 [`fixtures/`](fixtures/README.md)（`fixtures/multi_channel.blf` 与 `fixtures/demo.dbc`）。

### 3. 多源对齐、排障与批量导出

- **异构对齐与交互排障**：任意表格与二进制日志可混入同一工作区，通过手动微调或斜率边沿建议完成 Δt 对齐；滚轮缩放、左键平移、右键拖框放大、`F11` 切换纯净模式；开启 **A/B 游标** 精测 Δt / Δy，或使用 **分析 → 计算信号**、**事件检索**、**事件标注** 与 X-Y 图定位根因。
- **一键批量导出与分享**：切至 **批量导出**，点击复制当前波形视窗或 A/B 游标区间，按需选择拆分表或重采样宽表导出为 CSV、Parquet 或 `.xlsx`；亦可导出零外链离线 HTML 报告，或按 `Ctrl+Shift+C` 复制高清波形图到剪贴板。

## 性能实测

以下数据均在 **macOS Apple Silicon（`arm64`，10 逻辑核心）、Python 3.12** 下基于合成夹具实测并留档原始 JSON，注明各自实测版本以供客观参考，不代表所有硬件与真实工况下的性能承诺。

| 测试场景 | 实测版本 | 输入规模与测试条件 | 实测结果 | 原始记录 |
| --- | --- | --- | --- | --- |
| **新版工作台波形与尖峰保留** | `v2.0.7` | 240 万帧、24 信号（960 万值），人工植入 24 个单采样点尖峰；Qt 离屏 `1920×828` | 冷加载稳定 `310.66 ms`（首绘 `158.99 ms`）、缩放/平移稳定 `247.57 / 242.95 ms`（首绘 `47.56 / 48.68 ms`）、悬停 `20.61 ms`、拖 A/B `15.74 / 16.08 ms`、峰值 RSS `388.19 MiB`、**24/24 尖峰全部保留** | [performance.json](docs/assets/ui-phase5/retest/performance.json) · [复测说明](docs/assets/ui-phase5/retest/README.md) |
| **百信号实时读数响应** | `v2.0.7` | 122.5 万帧、100 条可见信号；macOS Cocoa `1920×900` | 底部宽表悬停派发中位 `0.63 ms`（含等待读数 `16.11 ms`）；左栏悬停派发 `0.54 ms`（含等待 `15.91 ms`） | [performance.json](docs/assets/ui-phase5/retest/performance.json) |
| **波形优化基准对照** | `v1.0.2` | 240 万帧、24 信号，同口径 Qt 离屏 `1440×900`（20 次预热复测） | 缩放/平移 `~0.30 s`、悬停与 A/B 游标 `18–24 ms`、峰值 RSS `~366 MiB`、**24/24 尖峰全部保留** | [waveform-v1.0.2.json](docs/performance/waveform-v1.0.2.json) · [comparison.json](docs/performance/comparison.json) |
| **超大多文件 BLF 流式处理（历史基准）** | `v1.0.2` | 77 个合成 BLF 文件，14.06 GiB（3.14 亿帧），单选 1 个信号（1,540 万样本） | 扫描 `3.08 s`、首屏预览 `84 ms`、建盘缓存 `4.20 s`、缓存全段查询 `6.20 ms`、Parquet 导出 `4.29 s`、峰值 RSS `~2.92 GiB` | [large-v1.0.2.json](docs/performance/large-v1.0.2.json) |
| **批量导出吞吐（历史基准）** | `v1.0.2` | 187 MiB 合成 BLF（408.2 万帧），160 信号 / 20 报文（按报文拆表，3 次中位数） | CSV `1.15 s`（`~349 万行/秒`，115.2 MB）；Parquet `1.11 s`（`~361 万行/秒`，4.34 MB） | [export-csv-v1.0.2.json](docs/performance/export-csv-v1.0.2.json) · [export-parquet-v1.0.2.json](docs/performance/export-parquet-v1.0.2.json) |
| **多核并行引擎提速（历史基准）** | `v0.10.1` | 压缩 BLF（压缩比 8.3:1），串行引擎对比并行引擎 | 扫描 `295 → 882 MB/s`（3.0×）、建预览缓存 `283 → 770 MB/s`（2.7×）、批量 CSV `64 → 539 MB/s`（8.4×） | [v0.10.1 记录](docs/releases/v0.10.1.md) |

## CLI 与 AI 接入（MCP）

无界面 CLI 与纯标准库 stdio MCP 服务（`cli/mcp_server.py`）直接复用本地 Rust 内核 `fast_blf_core`（零 PySide6 依赖），共暴露 **15 个 MCP 工具**（5 个 v1.0 兼容工具、8 个 v2.0 组合原语与 2 个 Toolbox v1.0 工具），所有重计算与图像渲染均在本地完成。

### 调用入口

- **源码环境**：`python -m cli --help` / `python -m cli mcp`
- **桌面包内置入口**（随双平台桌面包一同交付，免安装 Python）：
  - Windows：`apsis-cli.exe --help` / `apsis-cli.exe mcp`
  - macOS：`/Applications/Apsis.app/Contents/MacOS/apsis-cli --help`

### 最小可执行示例

基于仓库内置样例（`fixtures/multi_channel.blf` 与 `fixtures/demo.dbc`）：

```bash
python -m cli inspect --blf fixtures/multi_channel.blf --dbc 1:fixtures/demo.dbc --only-active --keyword Spd
python -m cli find-events --blf fixtures/multi_channel.blf --dbc 1:fixtures/demo.dbc --condition "Spd >= 3" --min-duration 1
```

在内置样例上，`find-events` 返回紧凑 JSON（`schema_version: "1.0"`，`total_matched: 1`），定位到 `3.00 s` 至 `4.99 s`（持续 `1.99 s`，峰值 `4.99 km/h`）。

**延伸文档**：[CLI 与 MCP 接入指南](docs/AI_MCP_GUIDE.md) · [AI Agent 技能说明（SKILL.md）](skills/fast-blf-analysis/SKILL.md) · [AI v2.0 接口契约](docs/AI_INTERFACE_SPEC.md) · [Toolbox 二开规范](docs/TOOLBOX_DEV.md)

## 导出格式与限制

| 格式 | 适用场景 | 输出形态 | 已核实限制与保护机制 |
| --- | --- | --- | --- |
| **CSV** | 通用排查、脚本处理、无 Parquet 环境 | 按源/报文拆表（`Merged_Ch{ch}_{MsgName}.csv`）或单张宽表 | 无 Excel 百万行上限；磁盘占用高于 Parquet。 |
| **Parquet** | 长时测试、大批量信号、Python / Polars / PyArrow 分析 | 按源/报文拆表或单张宽表 | 列式高压缩格式，推荐用于数百万行及以上数据。 |
| **Excel（`.xlsx`）** | 中等规模汇总与汇报 | 拆表为多 Sheet `Merged_Report.xlsx`；宽表为单 Sheet `Merged_All_Signals.xlsx` | 单 Sheet 硬上限 **1,048,575 数据行**、**16,384 列**；超限自动无损降级为 CSV，不截断不崩溃。 |
| **离线 HTML 报告** | 团队免装软件浏览波形与统计 | 内嵌 ECharts 的单文件 `.html` | 断网可直接打开；曲线采用保留极值的分桶包络（CLI 默认 1,200 桶）。 |

宽表重采样支持 `1–500 Hz` 与阶梯保持 / 线性插值 / 不填充，内置 `20,000,000` 网格点上限与可配置内存预算（默认 `1536 MB`）。

<details>
<summary><strong>已知限制</strong></summary>

- **发行平台**：Windows x64、macOS Apple Silicon 和 Linux x86_64。
- **首次启动**：发行包未做 Apple 公证或 Windows 商业签名。请先核对发布页的 SHA-256。
- **MDF 支持范围**：原生支持 ASAM MDF 3.x（3.00–3.30）与 MDF 4.x（4.00–4.20）的定长数值通道、虚拟时间主通道、失效位、`##DT`/`##DZ`（含转置压缩）/`##DL`/`##HL` 及 `##CC` 换算；非数值字符串/VLSD 通道与 MDF4 原始总线帧封装（Bus Logging）暂跳过。
- **CLI 与事件检索边界**：`apsis-cli` 随桌面包一并交付，不单独发布 CLI-only 压缩包；v1.0 CLI 中除 `inspect` 外其余子命令需提供 DBC（v2.0 原语支持 BLF+DBC 与 MDF）；GUI 事件检索当前支持单信号三类条件（阈值/状态变化/边沿斜率）叠加持续时长与时间窗，暂不支持跨信号复合条件。

</details>

<details>
<summary><strong>常见问题与排查</strong></summary>

**桌面用户**
- **macOS 无法打开**：请核对架构和下载校验值，确认来源后按系统「隐私与安全性」中的提示操作。
- **Windows 启动报错或缺少 DLL**：请先完整解压 `Apsis-portable.zip` 至普通文件夹再运行 `Apsis.exe`，切勿在压缩包预览窗口中直接双击。
- **单个 DBC 解析失败**：将鼠标悬停在标红的通道或 DBC 行即可查看具体行列错误，不影响其他通道或数据源。
- **查看运行日志**：通过菜单打开日志目录，优先检查 `gui.log`（10 MB 轮转）或 `crash.log` 末尾记录。

**开发者**
- **macOS 运行 `cargo test` 报 `@rpath/libpython…dylib` 未找到**：[`.cargo/config.toml`](.cargo/config.toml) 含原开发机路径，请显式指向当前 `.venv` 并设置 `DYLD_FALLBACK_LIBRARY_PATH`：
  ```bash
  python_lib="$(python -c 'import sysconfig; print(sysconfig.get_config_var("LIBDIR"))')"
  export DYLD_FALLBACK_LIBRARY_PATH="$python_lib${DYLD_FALLBACK_LIBRARY_PATH:+:$DYLD_FALLBACK_LIBRARY_PATH}"
  cargo test -p fast_blf_core -- --test-threads=1
  ```
- **修改 Rust 后 Python 仍加载旧内核**：运行 `./scripts/dev_install.sh release`（或 `maturin build --release` 后执行 `pip install --force-reinstall --no-deps`）。
- **MCP 客户端连接失败**：在仓库根目录激活 `.venv` 后手动运行 `python -m cli.mcp_server` 排查 `cwd` 或 `fast_blf_core` 扩展安装情况。

</details>

## 开发者指南

核心解码、表达式求值、波形金字塔与导出引擎采用 **Rust**（`PyO3`、`Polars`、`can-dbc`、`blf_asc`、`rust_xlsxwriter`）编译为 `fast_blf_core` 扩展；桌面界面基于 **PySide6**；CLI 与 MCP 共享同一 Rust 内核且零 PySide6 依赖。

**环境要求**：Git · Python `>= 3.10`（推荐 3.12）· 稳定版 Rust 工具链（`rustup`/`cargo`）· Windows 另需 MSVC C++ Build Tools。

<details>
<summary><strong>从源码构建与运行</strong></summary>

```bash
git clone https://github.com/nevergow/apsis.git
cd apsis
```

**创建并激活虚拟环境**：
- macOS / Linux（`bash`/`zsh`）：
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  export PYO3_PYTHON="$(python -c 'import sys; print(sys.executable)')"
  ```
- Windows（PowerShell）：
  ```powershell
  py -3.12 -m venv .venv
  .\.venv\Scripts\Activate.ps1
  $env:PYO3_PYTHON = (Get-Command python).Source
  ```

**仅运行 CLI / MCP（无需 PySide6）**：
```bash
python -m pip install --no-deps .
python -m cli --help
```

**桌面开发与完整测试环境**：
```bash
python -m pip install "maturin>=1.15,<2" "PySide6>=6.6" pytest python-can openpyxl
python -m maturin develop --release
python -c "import fast_blf_core as c; print(c.version(), c.__file__)"
python gui/main.py
```

macOS 本地开发可使用 [`scripts/dev_install.sh`](scripts/dev_install.sh) 一键构建 release wheel 并强制安装进 `.venv`。

</details>

<details>
<summary><strong>运行测试与构建打包</strong></summary>

先激活 `.venv` 并设置 `QT_QPA_PLATFORM=offscreen`（PowerShell 使用 `$env:QT_QPA_PLATFORM = "offscreen"`）：

```bash
cargo test -p fast_blf_core -- --test-threads=1
python -m pytest -q tests/
python tests/acceptance.py
python gui/main.py --selftest
python gui/main.py --selftest-config
python gui/main.py --selftest-plot
```

- **CI 流水线**：[`.github/workflows/ci.yml`](.github/workflows/ci.yml) 执行 `cargo deny check licenses`、Rust 测试、`tests/acceptance.py`、逐文件 `pytest` 与全部 5 项离屏自检（`--selftest` / `--selftest-deep` / `--selftest-config` / `--selftest-fill` / `--selftest-plot`）。
- **Windows 便携包**：在仓库根目录运行 [`build_windows_portable.bat`](build_windows_portable.bat)（调用 [`packaging/Apsis.spec`](packaging/Apsis.spec) 生成 `dist\Apsis-portable.zip`）。
- **macOS `.app` / `.dmg` 与双平台发布**：见 [`.github/workflows/build-windows.yml`](.github/workflows/build-windows.yml)。

</details>

<details>
<summary><strong>仓库目录结构</strong></summary>

| 路径 | 职责 |
| --- | --- |
| [`crates/fast_blf_core/`](crates/fast_blf_core/) | Rust 内核：CSV/Excel/MDF3/MDF4/BLF 解析、DBC 解码、声明式表达式引擎、波形包络金字塔与多格式导出。 |
| [`gui/`](gui/) | PySide6 桌面工作台（主窗口、波形画布、公式编辑器、外部表格导入与对齐、事件检索/标注、`.fbc` 会话）。 |
| [`cli/`](cli/) | 无界面 CLI（`main.py`、`entrypoint.py`）、v1/v2 原语服务、Toolbox v1.0 与 stdio MCP 服务（`mcp_server.py`）。 |
| [`packaging/`](packaging/) | PyInstaller 配置 `Apsis.spec`（`onedir` GUI + `apsis-cli`）与应用图标。 |
| [`skills/fast-blf-analysis/`](skills/fast-blf-analysis/) | AI Agent 技能文档（`SKILL.md`）。 |
| [`tests/`](tests/) · [`fixtures/`](fixtures/) | Rust / Python 自动化测试、端到端验收脚本与合成样例数据。 |

</details>

## 许可证、商标与版本说明

- **开源协议与商业授权**：Apsis 采用 [GNU General Public License v3.0（`GPL-3.0-only`）](LICENSE)开源发布。**如需闭源集成或商业授权，请联系作者。**
- **第三方开源组件**：桌面发行包与源码构建包含第三方开源组件，包括 PySide6 / shiboken6 / Qt（`LGPL-3.0-only`，动态链接，已排除仅 GPLv3 授权的 `QtVirtualKeyboard`）、Apache ECharts（`Apache-2.0`）、CPython（`PSF-2.0`）及宽松许可的 Rust crates。完整清单、动态库替换说明与许可全文见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 与 [`LICENSES/`](LICENSES/)。
- **第三方商标独立声明**：Vector、BLF 为 Vector Informatik GmbH 的商标或专有格式；INCA 为 ETAS GmbH 的商标；ASAM 为 ASAM e.V. 的商标；Excel 为 Microsoft Corporation 的商标。Apsis 为独立开源项目，与上述任何公司或组织无隶属、赞助或官方授权关系。
- **老用户过渡备注**：Apsis 前身为 **Fast BLF Converter**（`v2.x` 及更早版本），完全兼容既有 `.fbc` 工程文件。

---

[Rust / Python 接口文档](docs/INTERFACE.md) · [AI 与 MCP 接入指南](docs/AI_MCP_GUIDE.md) · [第三方许可声明](THIRD_PARTY_NOTICES.md) · [全部发布记录](docs/releases/)
