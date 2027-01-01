<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-apsis-centered-dark-en.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/banner-apsis-centered-light-en.png">
    <img alt="Apsis — Every signal tells a story. Rust-powered offline time-series and waveform workbench" src="docs/assets/banner-apsis-centered-light-en.png" width="100%">
  </picture>
</p>

<p align="center">
  <strong>English</strong> · <a href="README.zh-CN.md"><strong>简体中文</strong></a>
</p>

<p align="center">
  <a href="https://github.com/nevergow/apsis/releases/latest"><img src="https://img.shields.io/github/v/release/nevergow/apsis?style=flat-square" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--only-blue.svg?style=flat-square" alt="GPL-3.0-only Licensed"></a>
  <a href="https://github.com/nevergow/apsis/actions/workflows/ci.yml"><img src="https://github.com/nevergow/apsis/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
</p>

<p align="center">
  <a href="#data-sources-and-outputs">Data sources</a> ·
  <a href="#core-capabilities">Capabilities</a> ·
  <a href="#download-and-install"><strong>Download</strong></a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#benchmarks">Benchmarks</a> ·
  <a href="#cli-and-ai-integration-mcp">CLI &amp; MCP</a> ·
  <a href="#development">Development</a>
</p>

# Apsis

> **Every signal tells a story.**

**Apsis** is a Rust-powered, high-speed offline workbench for multi-source time-series and waveform analysis on Windows, macOS and Linux. It treats general tabular and test-bench files (CSV, TSV, Excel) as first-class citizens alongside engineering binary logs (ASAM MDF 3.x / 4.x, INCA DAT, Vector BLF + DBC) — keeping every single-sample spike intact from inspection to batch export.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/ui-phase5/en-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/ui-phase5/en-light.png">
    <img alt="Apsis multi-source time-series and waveform analysis workbench" src="docs/assets/ui-phase5/en-light.png" width="100%">
  </picture>
</p>

## Data Sources and Outputs

| Category | Formats | Capabilities |
| --- | --- | --- |
| **Tabular & Bench Data** | `.csv` · `.tsv` · `.xlsx` · `.xls` | 50-row WYSIWYG preview & cleaning, multi-sheet selection, 10 timestamp formats plus split `Date+Time` detection, encoding/delimiter overrides, multi-file vertical concatenation, reusable device recipes. |
| **Measurement & Calibration Logs** | `.mf4` · `.mdf` · `.dat` (ASAM MDF 3.x & 4.x / INCA DAT) | Native Rust parser supporting MDF 4.x `##DZ` (Deflate & transposed blocks), `##DL` / `##HL` chunk lists, virtual master time channels, invalidation bits, and `##CC` physical conversions — **no DBC required**. |
| **Automotive Bus Logs** | `.blf` (Vector CAN / CAN FD) + `.dbc` | Automatic chronological multi-file merging, on-demand 1–64 channel DBC binding with non-blocking inline parse errors, and full `VAL_` enum text display & export. |
| **Multi-Source Fusion & Projects** | Any mix · `.fbc` | Drop heterogeneous files into a single workspace, align timelines manually or via edge-slope Δt suggestions, and save lightweight `.fbc` project sessions (relative paths & fingerprints, zero embedded raw arrays) with Recent Projects. |
| **Export & Sharing** | `.csv` · `.parquet` · `.xlsx` · `.html` | Native split-by-source/message tables or `1–500 Hz` resampled wide tables; lossless CSV fallback beyond Excel sheet caps; self-contained offline interactive HTML reports (embedded ECharts) and clipboard plot snapshots. |

## Core Capabilities

- **Sub-second browsing over hundreds of millions of samples without losing spikes:** A Rust min/max envelope pyramid and offscreen backing cache preserve true extrema in every displayed pixel bucket — single-frame voltage dips or current overshoots are never averaged away.
- **Unified multi-source cleaning and time alignment:** Bring spreadsheets, lab bench CSVs, MDF4/DAT recordings, and BLF bus logs onto one timeline with 50-row core-verified preview, header/encoding cleanup, and manual or slope-edge Δt alignment.
- **Modern troubleshooting workbench:** Multi-lane, by-unit, overlay, single-Y, and co-axis group layouts; A/B cursors for exact Δt / 1/Δt / Δy readouts; X-Y correlation plots; pop-out floating live readouts; and full-canvas focus mode (`F11`).
- **Declarative formula editor, modeless event search, and timeline annotations:** Inline signal pills, categorized functions, reusable templates, and named computed variables (with automatic background prefetch of uncached inputs); filter signals by threshold, state change, or edge slope, then jump, export CSV, or save annotations into `.fbc` projects and HTML reports.
- **Native headless CLI and stdio MCP server:** Decoding, statistics, formula evaluation, event detection, and offscreen PNG rendering run locally in Rust (zero PySide6 dependency) so AI agents receive compact structured summaries instead of multi-million-row raw arrays.
- **100% offline, no Python install, no admin rights:** Portable desktop packages with built-in English / Simplified Chinese and Light / Dark themes for air-gapped labs and enterprise machines.

## Download and Install

Download the desktop bundle for your platform from [GitHub Releases](https://github.com/nevergow/apsis/releases/latest) (see [Releases](https://github.com/nevergow/apsis/releases) and [`docs/releases/`](docs/releases/) for full history; latest published notes: [v3.0.2](docs/releases/v3.0.2.md)).

| Platform | Current Release Asset | How to Launch | Notes |
| --- | --- | --- | --- |
| **Windows x64** | `Apsis-portable.zip` | Extract the full archive to a folder, then run `Apsis.exe` | Portable `onedir` build; no installer, admin rights, or registry writes. Do not launch from inside the ZIP preview. |
| **macOS (Apple Silicon `arm64`)** | `Apsis-macos-arm64.dmg` | Open the DMG and drag `Apsis.app` to `Applications` | Open-source build without Apple notarization (see first-launch command below). Built with `MACOSX_DEPLOYMENT_TARGET=12.0`. |
| **Linux x86_64** | `Apsis-linux-x86_64.tar.gz` | Extract and run `./Apsis/Apsis` | Built and tested on Ubuntu 24.04 with X11. |

> Upgrading from v2.x? Extract into a new folder and keep your existing `configs/` and `.fbc` projects. On Windows, launch `Apsis.exe`.

## Quick Start

### 1. Open CSV / TSV / Excel Tabular Data

1. **Drop your files:** Drag `.csv`, `.tsv`, `.xlsx`, or `.xls` files directly into the window (or use **File → Add Files**, `Ctrl+O`).
2. **Verify in the 50-row preview:** Confirm the worksheet (multi-sheet `.xlsx` automatically picks the sheet with the most valid rows), header row, time column (10 formats plus split `Date+Time`), encoding/delimiter, and cleaning rules. A green preview uses the exact same Rust parser as the real import.
3. **Plot and reuse:** Pick numeric columns to plot. Save recurring bench layouts as reusable device recipes, or select multiple same-schema files and merge them vertically by time.

### 2. Open MDF / MF4 / DAT or BLF + DBC Engineering Logs

- **ASAM MDF 3.x & 4.x / INCA DAT (no DBC):** Drag `.mf4`, `.mdf`, or `.dat` files straight into the window. Channel names, units, and physical conversions load automatically under their own source group; press `Ctrl+K` to search and plot.
- **Vector BLF + DBC:** Drag `.blf` files (or a folder of rolling logs, auto-merged chronologically), bind `.dbc` files per CAN channel (`Ch1`–`Ch64`), select signals, and refresh the plot.
- **Want sample data?** Try the synthetic fixture bundled in [`fixtures/`](fixtures/README.md) (`fixtures/multi_channel.blf` and `fixtures/demo.dbc`).

### 3. Align, Troubleshoot, and Batch Export

- **Cross-source alignment & inspection:** Mix tabular and binary sources in one workspace and align them via manual Δt or slope-edge suggestions. Scroll to zoom, left-drag to pan, right-drag to box-zoom, press `F11` for focus mode, use **A/B Cursors** for Δt / Δy, and open **Analysis** for Computed Signals, Event Search, Event Annotations, or X-Y plots.
- **One-click batch export & sharing:** Switch to **Batch Export**, copy the current plot view or A/B cursor window, and export split tables or resampled wide tables to CSV, Parquet, or `.xlsx` — or share an offline HTML report / high-DPI clipboard snapshot (`Ctrl+Shift+C`).

## Benchmarks

All numbers below come from synthetic fixtures measured on **macOS Apple Silicon (`arm64`, 10 logical CPUs), Python 3.12**, with raw JSON logs checked into the repository. Each row notes the exact tested version; results document verified runs rather than guaranteed numbers on every machine or real-world dataset.

| Workload | Version Tested | Input & Test Setup | Measured Result | Raw Record |
| --- | --- | --- | --- | --- |
| **Workbench UI & spike retention** | `v2.0.7` | 2.4M frames, 24 signals (9.6M values), 24 injected single-sample spikes; Qt offscreen `1920×828` | Cold load settled `310.66 ms` (first paint `158.99 ms`), zoom/pan settled `247.57 / 242.95 ms` (first paint `47.56 / 48.68 ms`), hover `20.61 ms`, drag A/B `15.74 / 16.08 ms`, peak RSS `388.19 MiB`, **24/24 spikes retained** | [performance.json](docs/assets/ui-phase5/retest/performance.json) · [retest notes](docs/assets/ui-phase5/retest/README.md) |
| **100-signal live readout latency** | `v2.0.7` | 1.225M frames, 100 visible signals; macOS Cocoa `1920×900` | Bottom wide readout table hover dispatch median `0.63 ms` (`16.11 ms` incl. readout settle); left sidebar hover `0.54 ms` (`15.91 ms` settled) | [performance.json](docs/assets/ui-phase5/retest/performance.json) |
| **Waveform optimization comparison** | `v1.0.2` | 2.4M frames, 24 signals; Qt offscreen `1440×900` (20 warm repeats) | Zoom/pan `~0.30 s`, hover & A/B cursor `18–24 ms`, peak RSS `~366 MiB`, **24/24 spikes retained** | [waveform-v1.0.2.json](docs/performance/waveform-v1.0.2.json) · [comparison.json](docs/performance/comparison.json) |
| **Multi-file large BLF streaming (historical)** | `v1.0.2` | 77 synthetic BLF files, 14.06 GiB (314M frames), 1 selected signal (15.4M samples) | Scan `3.08 s`, first preview `84 ms`, disk cache `4.20 s`, cached query `6.20 ms`, Parquet export `4.29 s`, peak RSS `~2.92 GiB` | [large-v1.0.2.json](docs/performance/large-v1.0.2.json) |
| **Batch export throughput (historical)** | `v1.0.2` | 187 MiB synthetic BLF (4.082M frames), 160 signals / 20 messages (split by message, median of 3 runs) | CSV `1.15 s` (`~3.49M rows/s`, 115.2 MB); Parquet `1.11 s` (`~3.61M rows/s`, 4.34 MB) | [export-csv-v1.0.2.json](docs/performance/export-csv-v1.0.2.json) · [export-parquet-v1.0.2.json](docs/performance/export-parquet-v1.0.2.json) |
| **Parallel BLF engine speedup (historical)** | `v0.10.1` | Compressed BLF (8.3:1 ratio), serial vs. parallel engine | Scan `295 → 882 MB/s` (3.0×), preview cache `283 → 770 MB/s` (2.7×), batch CSV `64 → 539 MB/s` (8.4×) | [v0.10.1 notes](docs/releases/v0.10.1.md) |

## CLI and AI Integration (MCP)

The headless CLI and pure-stdlib stdio MCP server (`cli/mcp_server.py`) share the native `fast_blf_core` Rust engine with zero PySide6 dependency. The MCP server exposes **15 tools** (5 v1.0 compatibility tools, 8 v2.0 composable primitives, and 2 Toolbox v1.0 tools) so decoding, statistics, formula math, event detection, and PNG rendering all stay local.

### Entry Points

- **From source:** `python -m cli --help` / `python -m cli mcp`
- **Bundled in desktop packages** (no Python install required):
  - Windows: `apsis-cli.exe --help` / `apsis-cli.exe mcp`
  - macOS: `/Applications/Apsis.app/Contents/MacOS/apsis-cli --help`

### Minimal Verified Example

Using the repository's sample fixture (`fixtures/multi_channel.blf` and `fixtures/demo.dbc`):

```bash
python -m cli inspect --blf fixtures/multi_channel.blf --dbc 1:fixtures/demo.dbc --only-active --keyword Spd
python -m cli find-events --blf fixtures/multi_channel.blf --dbc 1:fixtures/demo.dbc --condition "Spd >= 3" --min-duration 1
```

On the bundled fixture, `find-events` returns compact JSON (`schema_version: "1.0"`, `total_matched: 1`) identifying `3.00 s` to `4.99 s` (duration `1.99 s`, peak `4.99 km/h`).

**Further reading:** [CLI & MCP Guide](docs/AI_MCP_GUIDE.md) · [Agent Skill (`SKILL.md`)](skills/fast-blf-analysis/SKILL.md) · [AI v2.0 Interface Spec](docs/AI_INTERFACE_SPEC.md) · [Toolbox Developer Guide](docs/TOOLBOX_DEV.md)

## Export Formats and Limits

| Format | Best For | Output Layout | Verified Limits & Safeguards |
| --- | --- | --- | --- |
| **CSV** | Universal inspection, scripts, tools without Parquet | Split by source/message (`Merged_Ch{ch}_{MsgName}.csv`) or single wide table | No 1M-row spreadsheet ceiling; larger on disk than Parquet. |
| **Parquet** | Long recordings, Python / Polars / PyArrow pipelines | Split by source/message or single wide table | Compact columnar format; recommended for multi-million-row exports. |
| **Excel (`.xlsx`)** | Medium summaries & spreadsheet sharing | Multi-sheet `Merged_Report.xlsx` when split; single-sheet `Merged_All_Signals.xlsx` in wide mode | Hard Excel limits: **1,048,575 data rows** and **16,384 columns** per sheet; automatically falls back to CSV without truncation or crash. |
| **Offline HTML** | Browser sharing without installing the desktop app | Single self-contained `.html` with embedded ECharts | Works completely offline; uses min/max bucketed envelopes (default 1,200 buckets via CLI). |

Wide-table resampling supports `1–500 Hz` with zero-order hold, linear interpolation, or no fill, guarded by a `20,000,000` grid-point cap and configurable memory budget (default `1536 MB`).

<details>
<summary><strong>Known Limitations</strong></summary>

- **Platforms** include Windows x64, macOS Apple Silicon and Linux x86_64.
- **First launch** — Builds are unsigned and lack Apple notarization. Verify the SHA-256 on the release page.
- **MDF coverage:** Supports ASAM MDF 3.x (3.00–3.30) and MDF 4.x (4.00–4.20) fixed-length numeric channels, virtual master time channels, invalidation bits, `##DT`/`##DZ` (including transposed Deflate)/`##DL`/`##HL`, and `##CC` conversions. Non-numeric string/VLSD channels and raw CAN bus-logged MDF4 frames are skipped.
- **CLI & event search scope:** `apsis-cli` ships inside the desktop bundles rather than as a separate CLI-only archive. In v1.0 CLI, subcommands other than `inspect` require DBC bindings (v2.0 primitives also support MDF). GUI event search evaluates single-signal threshold, state-change, or edge/slope rules with duration and window bounds; multi-signal compound rules are not yet supported.

</details>

<details>
<summary><strong>Troubleshooting</strong></summary>

**Desktop users**
- **macOS launch issues** — Check the architecture and download checksum, then follow the prompts in Privacy & Security for trusted apps.
- **Windows fails to launch or reports missing DLLs:** Extract the entire `Apsis-portable.zip` archive to a regular directory before running `Apsis.exe`; do not run from inside the ZIP preview.
- **A DBC file fails to parse:** Hover over the red channel or DBC row to view exact file/line diagnostics; other channels and sources remain unaffected.
- **Diagnostic logs:** Open the log directory from the app menu and inspect the tail of `gui.log` (10 MB rotating) or `crash.log`.

**Developers**
- **macOS `cargo test` fails with `@rpath/libpython…dylib` not found:** [`.cargo/config.toml`](.cargo/config.toml) carries an Anaconda path from the original dev machine. Point `PYO3_PYTHON` to your `.venv` and set `DYLD_FALLBACK_LIBRARY_PATH`:
  ```bash
  python_lib="$(python -c 'import sysconfig; print(sysconfig.get_config_var("LIBDIR"))')"
  export DYLD_FALLBACK_LIBRARY_PATH="$python_lib${DYLD_FALLBACK_LIBRARY_PATH:+:$DYLD_FALLBACK_LIBRARY_PATH}"
  cargo test -p fast_blf_core -- --test-threads=1
  ```
- **Rust edits do not appear in Python on macOS:** Run `./scripts/dev_install.sh release` (or `python -m maturin build --release` followed by `pip install --force-reinstall --no-deps`).
- **MCP client fails to connect:** Run `python -m cli.mcp_server` manually from the repo root with `.venv` active to verify `cwd` and the compiled `fast_blf_core` extension.

</details>

## Development

The core decoding, expression evaluation, waveform pyramid, and export engine is written in **Rust** (`PyO3`, `Polars`, `can-dbc`, `blf_asc`, `rust_xlsxwriter`) and compiled as the `fast_blf_core` Python extension. The desktop UI uses **PySide6**; the CLI and MCP server share the same Rust core without PySide6.

**Requirements:** Git · Python `>= 3.10` (3.12 recommended) · Stable Rust toolchain (`rustup` / `cargo`) · Microsoft C++ Build Tools (MSVC, Windows only).

<details>
<summary><strong>Build and Run from Source</strong></summary>

```bash
git clone https://github.com/nevergow/apsis.git
cd apsis
```

**Create and activate a virtual environment:**
- macOS / Linux (`bash` / `zsh`):
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  export PYO3_PYTHON="$(python -c 'import sys; print(sys.executable)')"
  ```
- Windows (PowerShell):
  ```powershell
  py -3.12 -m venv .venv
  .\.venv\Scripts\Activate.ps1
  $env:PYO3_PYTHON = (Get-Command python).Source
  ```

**CLI / MCP only (no PySide6):**
```bash
python -m pip install --no-deps .
python -m cli --help
```

**Desktop development & full test environment:**
```bash
python -m pip install "maturin>=1.15,<2" "PySide6>=6.6" pytest python-can openpyxl
python -m maturin develop --release
python -c "import fast_blf_core as c; print(c.version(), c.__file__)"
python gui/main.py
```

On macOS, [`scripts/dev_install.sh`](scripts/dev_install.sh) builds a release wheel, force-installs it into `.venv`, and checks that `fast_blf_core` does not link `libpython`.

</details>

<details>
<summary><strong>Testing and Packaging</strong></summary>

Activate `.venv` and set `QT_QPA_PLATFORM=offscreen` (`$env:QT_QPA_PLATFORM = "offscreen"` in PowerShell):

```bash
cargo test -p fast_blf_core -- --test-threads=1
python -m pytest -q tests/
python tests/acceptance.py
python gui/main.py --selftest
python gui/main.py --selftest-config
python gui/main.py --selftest-plot
```

- **CI workflow:** [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs `cargo deny check licenses`, Rust tests, `tests/acceptance.py`, per-file `pytest`, and all 5 offscreen selftests (`--selftest`, `--selftest-deep`, `--selftest-config`, `--selftest-fill`, `--selftest-plot`).
- **Windows portable ZIP:** Run [`build_windows_portable.bat`](build_windows_portable.bat) from the repo root (uses [`packaging/Apsis.spec`](packaging/Apsis.spec) to build `dist\Apsis-portable.zip`).
- **Windows, macOS and Linux releases** · [Build candidates](.github/workflows/build-windows.yml) and [publish verified packages](.github/workflows/release.yml).

</details>

<details>
<summary><strong>Repository Layout</strong></summary>

| Path | Role |
| --- | --- |
| [`crates/fast_blf_core/`](crates/fast_blf_core/) | Rust core: CSV/Excel/MDF3/MDF4/BLF parsing, DBC decoding, declarative expressions, waveform pyramid, and exports. |
| [`gui/`](gui/) | PySide6 desktop workbench (main window, waveform canvas, formula editor, tabular import & alignment, event search/annotations, `.fbc` sessions). |
| [`cli/`](cli/) | Headless CLI (`main.py`, `entrypoint.py`), v1/v2 services, Toolbox v1.0, and stdio MCP server (`mcp_server.py`). |
| [`packaging/`](packaging/) | PyInstaller `Apsis.spec` (`onedir` GUI + `apsis-cli`) and app icons. |
| [`skills/fast-blf-analysis/`](skills/fast-blf-analysis/) | AI agent workflow skill (`SKILL.md`). |
| [`tests/`](tests/) · [`fixtures/`](fixtures/) | Rust/Python test suites, acceptance suite, and synthetic sample fixtures. |

</details>

## License and Notices

- **License & Commercial Licensing:** Apsis is licensed under the [GNU General Public License v3.0 (`GPL-3.0-only`)](LICENSE). **For closed-source integration or commercial licensing, please contact the author.**
- **Third-Party Open-Source Components:** Desktop bundles and source builds include third-party open-source software, including PySide6 / shiboken6 / Qt (`LGPL-3.0-only`, dynamically linked; GPLv3-only `QtVirtualKeyboard` excluded), Apache ECharts (`Apache-2.0`), CPython (`PSF-2.0`), and permissive Rust crates. Full attributions, LGPL dynamic library replacement instructions, and license texts are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [`LICENSES/`](LICENSES/).
- **Third-Party Trademarks:** Vector and BLF are trademarks or proprietary formats of Vector Informatik GmbH; INCA is a trademark of ETAS GmbH; ASAM is a trademark of ASAM e.V.; Excel is a trademark of Microsoft Corporation. Apsis is an independent open-source project and is not affiliated with, sponsored by, or officially endorsed by any of these companies or organizations.
- **Note for Existing Users:** Apsis was formerly known as **Fast BLF Converter** (`v2.x` and earlier) and maintains full compatibility with existing `.fbc` project files.

---

[Rust / Python API Reference](docs/INTERFACE.md) · [CLI & MCP Guide](docs/AI_MCP_GUIDE.md) · [Third-Party Notices](THIRD_PARTY_NOTICES.md) · [All Release Notes](docs/releases/)
