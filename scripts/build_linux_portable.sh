#!/usr/bin/env bash
# ============================================================================
# Fast BLF Converter — Linux 便携版一键打包脚本（onedir + tar.gz）
# ----------------------------------------------------------------------------
# 产出：dist/FastBLFConverter/ 目录 + dist/FastBLFConverter-linux-<arch>.tar.gz
#
# 合规与运行约束（见 docs/CODING_AGENT.md）：
#   * 坚持 onedir + COLLECT 动态加载 Qt，严禁改为 onefile。
#   * 随包附带 LICENSE、THIRD_PARTY_NOTICES.md、LICENSES/、skills/、docs/。
#   * 打包后自动校验：
#       1) 不包含已排除/GPL Qt 模块（QtVirtualKeyboard/QtWayland/QtQml/QtQuick/QtPdf/QtWebEngine/QtSvg/QtOpenGL/QtNetwork）
#       2) _internal/ 下所有 .so 均无缺失动态库依赖（ldd not found == 0）
#       3) 隔离配置下 FastBLFConverter --selftest 与 fast-blf-cli --help 退出码为 0
#
# 用法（在仓库根目录执行）：
#   bash scripts/build_linux_portable.sh
# 可选环境变量：
#   SKIP_RUST_BUILD=1   复用 .venv 内已安装的 release 版 fast_blf_core
#   DIST_ROOT=dist      覆盖输出目录（默认 dist）
# ============================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

ARCH="$(uname -m)"
VENV="${VENV:-$ROOT/.venv}"
PY="$VENV/bin/python"
DIST_ROOT="${DIST_ROOT:-$ROOT/dist}"
WORK_ROOT="${WORK_ROOT:-$ROOT/build}"
WHEEL_DIR="${WHEEL_DIR:-$DIST_ROOT/wheels}"
APP_NAME="FastBLFConverter"
DIST_DIR="$DIST_ROOT/$APP_NAME"
ARCHIVE_PATH="$DIST_ROOT/${APP_NAME}-linux-${ARCH}.tar.gz"

echo "============================================================================"
echo " Fast BLF Converter — Linux 便携版打包（onedir + tar.gz）"
echo " 仓库根目录：$ROOT"
echo " 目标架构：  $ARCH"
echo "============================================================================"

if [ ! -x "$PY" ]; then
  echo "[1/6] 创建虚拟环境：$VENV"
  python3 -m venv "$VENV"
else
  echo "[1/6] 复用虚拟环境：$VENV"
fi
"$PY" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"

echo "[2/6] 校验构建期依赖（maturin / PyInstaller / PySide6）"
"$PY" -c "import maturin, PyInstaller, PySide6" 2>/dev/null || \
  "$PY" -m pip install --upgrade maturin pyinstaller PySide6

if [ "${SKIP_RUST_BUILD:-0}" != "1" ]; then
  echo "[3/6] 编译并安装 Release 版 Rust 扩展 fast_blf_core"
  mkdir -p "$WHEEL_DIR"
  export PYO3_PYTHON="$PY"
  "$VENV/bin/maturin" build --release --features extension-module --out "$WHEEL_DIR"
  WHL=$(ls -t "$WHEEL_DIR"/fast_blf_converter-*.whl | head -1)
  "$PY" -m pip install --force-reinstall --no-deps -q "$WHL"
else
  echo "[3/6] SKIP_RUST_BUILD=1，跳过 Rust 编译，校验已安装扩展"
fi

SO=$("$PY" -c "import fast_blf_core as c; print(c.fast_blf_core.__file__)")
if ldd "$SO" | grep -qi libpython; then
  echo "错误：$SO 链接了 libpython —— extension-module 未生效"
  ldd "$SO" | grep -i libpython
  exit 1
fi
echo "       fast_blf_core=$SO (version=$("$PY" -c 'import fast_blf_core as c; print(c.version())'))"

echo "[4/6] PyInstaller onedir 打包"
PYINSTALLER_CONFIG_DIR="${PYINSTALLER_CONFIG_DIR:-$WORK_ROOT/pyi-cache}" \
  "$PY" -m PyInstaller --noconfirm --clean \
    --distpath "$DIST_ROOT" \
    --workpath "$WORK_ROOT" \
    packaging/FastBLFConverter.spec

echo "[5/6] 合规、动态库与隔离自检"
for req in LICENSE THIRD_PARTY_NOTICES.md LICENSES FastBLFConverter fast-blf-cli; do
  if [ ! -e "$DIST_DIR/$req" ]; then
    echo "错误：发行目录缺少必备文件：$DIST_DIR/$req"
    exit 1
  fi
done

FORBIDDEN=$(find "$DIST_DIR" \
  -iname "*virtualkeyboard*" -o -iname "*wayland*" -o -iname "*qt6qml*" -o -iname "*qt6quick*" \
  -o -iname "*qt6pdf*" -o -iname "*qt6webengine*" -o -iname "*qt6svg*" \
  -o -iname "*qt6opengl*" -o -iname "*qt6network*" || true)
if [ -n "$FORBIDDEN" ]; then
  echo "错误：发行目录包含应排除的 Qt 模块/插件："
  echo "$FORBIDDEN"
  exit 1
fi

MISSING_SO=$(LD_LIBRARY_PATH="$DIST_DIR/_internal:$DIST_DIR/_internal/PySide6/Qt/lib:$DIST_DIR/_internal/PySide6" \
  python3 - "$DIST_DIR/_internal" <<'PY'
import subprocess, sys
from pathlib import Path
root = Path(sys.argv[1])
bad = []
for p in sorted(root.rglob("*.so*")):
    if not p.is_file() or p.is_symlink():
        continue
    out = subprocess.run(["ldd", str(p)], capture_output=True, text=True).stdout
    miss = [line.strip() for line in out.splitlines() if "not found" in line]
    if miss:
        bad.append(f"{p.relative_to(root)} -> {miss}")
print("\n".join(bad))
PY
)
if [ -n "$MISSING_SO" ]; then
  echo "错误：发现缺失动态库依赖："
  echo "$MISSING_SO"
  exit 1
fi
echo "       合规排除与 ldd 动态库检查通过（0 缺失）"

TMP_CFG="$(mktemp -d)"
trap 'rm -rf "$TMP_CFG"' EXIT
"$DIST_DIR/fast-blf-cli" --help >/dev/null
FBLF_CONFIG_DIR="$TMP_CFG" FAST_BLF_LOG_DIR="$TMP_CFG/logs" QT_QPA_PLATFORM=offscreen \
  "$DIST_DIR/FastBLFConverter" --selftest

echo "[6/6] 生成便携归档：$ARCHIVE_PATH"
tar -C "$DIST_ROOT" -czf "$ARCHIVE_PATH" "$APP_NAME"
du -sh "$DIST_DIR" "$ARCHIVE_PATH"
echo "DONE: $ARCHIVE_PATH"
