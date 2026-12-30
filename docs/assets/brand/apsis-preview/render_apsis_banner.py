#!/usr/bin/env python3
"""Apsis 横幅定稿渲染脚本（纯 SIL OFL 1.1 开源商用字体，日/夜 × 中/英四版 1600×420）。

定稿规格：
- 主字标 `Apsis`：Plus Jakarta Sans SemiBold 120px + 朱红 `i` 圆点 + 去框裸标等高锁排
- 中文 Slogan：Noto Serif CJK SC (思源宋体) Light 28px，字距 +2.8px —「每道波形，皆有来处。」
- 英文 Slogan：Marcellus Regular 28px，字距 +0.8px — "Every signal tells a story."
- 格式铭刻：IBM Plex Mono Regular 14px，字距 +1.5px — "CSV  ·  EXCEL  ·  MDF4  ·  DAT  ·  BLF  ·  DBC"
- 右侧：原双曲线波形（x0=630, k=1.72）、刻度网格、朱红极值点、蓝色交点、倒三角游标与淡朱红虚线游标轴

官方 SIL OFL 1.1 字体来源（请放在 --fonts-dir 目录或安装到系统字体目录）：
- Plus Jakarta Sans: https://github.com/google/fonts/tree/main/ofl/plusjakartasans
- Marcellus:         https://github.com/google/fonts/tree/main/ofl/marcellus
- IBM Plex Mono:     https://github.com/google/fonts/tree/main/ofl/ibmplexmono
- Noto Serif CJK SC: https://github.com/notofonts/noto-cjk/tree/main/Serif

用法示例：
    .venv/bin/python docs/assets/brand/apsis-preview/render_apsis_banner.py --fonts-dir /path/to/ofl-fonts
"""

from __future__ import annotations

import argparse
import os
import re
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QGuiApplication,
    QImage,
    QPainter,
)
from PySide6.QtSvg import QSvgRenderer

W, H, SCALE = 1600, 420, 3

BLUE_D = (
    "M1050 301 C1100 301 1120 273 1160 273 S1226 302 1268 284 "
    "S1312 258 1344 239 S1424 161 1484 161 S1560 187 1612 187"
)
INK_D = (
    "M1050 221 C1096 221 1110 184 1150 184 S1194 210 1220 210 "
    "C1270 210 1286 119 1344 119 C1421 119 1446 281 1515 281 S1580 234 1614 234"
)
PEAK_X, PEAK_Y, LOW_Y = 1344, 119, 239
FORMATS = "CSV  ·  EXCEL  ·  MDF4  ·  DAT  ·  BLF  ·  DBC"

PALETTES = {
    "light": dict(
        bg="#FAF9F6",
        ink="#1C1B19",
        sub="#565550",
        muted="#8C8981",
        red="#D04D24",
        blue="#215F83",
        grid="#E7E5DF",
        tick="#A5A29A",
    ),
    "dark": dict(
        bg="#181817",
        ink="#F2EFE8",
        sub="#BDBAB3",
        muted="#7A7871",
        red="#F47B4E",
        blue="#7BB3D1",
        grid="#2C2B29",
        tick="#727069",
    ),
}


def remap_path(d: str, x0: float, k: float) -> str:
    out, idx = [], 0
    for tok in re.findall(r"[MCS]|-?\d+(?:\.\d+)?", d):
        if tok in "MCS":
            out.append(tok)
            idx = 0
            continue
        v = float(tok)
        out.append(f"{x0 + (v - 1050) * k:.1f}" if idx % 2 == 0 else tok)
        idx += 1
    return " ".join(out).replace("M ", "M").replace("C ", "C").replace("S ", "S")


def naked_logo_svg(c: dict[str, str]) -> str:
    return f"""
    <path fill="{c['red']}" d="M53 20H75Q80 20 77 24L66.5 35Q64 37.5 61.5 35L51 24Q48 20 53 20Z"/>
    <path d="M23 99C56 99 71 60 105 60" stroke="{c['blue']}" stroke-linecap="round" stroke-linejoin="round" stroke-width="7.8" fill="none"/>
    <path d="M23 80C37 72 46 53 64 53C82 53 91 72 105 80" stroke="{c['ink']}" stroke-linecap="round" stroke-linejoin="round" stroke-width="10.2" fill="none"/>
    <circle cx="64" cy="53" r="11.2" fill="{c['bg']}"/>
    <circle cx="64" cy="53" r="7.8" fill="{c['red']}"/>
    <circle cx="64" cy="79.2" r="11.2" fill="{c['bg']}"/>
    <circle cx="64" cy="79.2" r="7.8" fill="{c['blue']}"/>
    """


def base_svg(
    c: dict[str, str],
    logo_x: float,
    logo_y: float,
    logo_s: float,
    x0: float = 630.0,
    k: float = 1.72,
) -> str:
    px = x0 + (PEAK_X - 1050) * k
    step = 56 * k
    xs = [x0 + 14 * k + i * step for i in range(int((W - x0) / step) + 2)]
    grid = " ".join(
        [f"M{x:.1f} 68V352" for x in xs]
        + [f"M{x0:.1f} {y}H{W}" for y in range(68, 353, 56)]
    )
    tick_xs = [x0 + 14 * k + i * 14 * k for i in range(int((W - x0) / (14 * k)) + 2)]
    ticks = " ".join(f"M{x:.1f} 352v{-14 if i % 4 == 0 else -6}" for i, x in enumerate(tick_xs))
    tri = (
        f'<path fill="{c["red"]}" d="M{px-13:.1f} 63 H{px+13:.1f} Q{px+18:.1f} 63 {px+15:.1f} 67 '
        f'L{px+3:.1f} 80 Q{px:.1f} 83 {px-3:.1f} 80 L{px-15:.1f} 67 Q{px-18:.1f} 63 {px-13:.1f} 63Z"/>'
    )
    cursor = (
        f'<path stroke="{c["red"]}" stroke-opacity="0.18" stroke-width="1.2" '
        f'stroke-dasharray="4 4" d="M{px:.1f} 90V352"/>'
    )
    logo_g = f'<g transform="translate({logo_x:.2f} {logo_y:.2f}) scale({logo_s:.4f})">{naked_logo_svg(c)}</g>'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
  <defs>
    <linearGradient id="fade" x1="0" x2="1" y1="0" y2="0">
      <stop offset="0.16" stop-color="{c['bg']}"/>
      <stop offset="1" stop-color="{c['bg']}" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <rect width="{W}" height="{H}" fill="{c['bg']}"/>
  <g fill="none" stroke="{c['grid']}">
    <path stroke-width="1.3" d="{grid}"/>
    <path stroke="{c['tick']}" stroke-width="1.4" d="{ticks}"/>
  </g>
  {cursor}
  <g fill="none" stroke-linecap="round" stroke-linejoin="round">
    <path stroke="{c['blue']}" stroke-width="5.6" d="{remap_path(BLUE_D, x0, k)}"/>
    <path stroke="{c['ink']}" stroke-width="7.6" d="{remap_path(INK_D, x0, k)}"/>
  </g>
  <rect x="{x0-16:.1f}" y="0" width="190" height="{H}" fill="url(#fade)"/>
  {tri}
  <g stroke="{c['bg']}" stroke-width="5">
    <circle cx="{px:.1f}" cy="{PEAK_Y}" r="13.5" fill="{c['red']}"/>
    <circle cx="{px:.1f}" cy="{LOW_Y}" r="13.5" fill="{c['blue']}"/>
  </g>
  {logo_g}
</svg>"""


def make_font(family: str, px: float, weight: QFont.Weight = QFont.Normal, spacing: float = 0.0) -> QFont:
    f = QFont(family)
    f.setPixelSize(int(round(px)))
    f.setWeight(weight)
    if spacing:
        f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


def draw_apsis_wordmark(p: QPainter, x: float, baseline_y: float, font: QFont, ink: str, red: str) -> None:
    p.setFont(font)
    fm = QFontMetricsF(font)
    p.setPen(QColor(ink))

    p.drawText(QPointF(x, baseline_y), "Aps")
    cur_x = x + fm.horizontalAdvance("Aps")

    dotless = "ı"
    p.drawText(QPointF(cur_x, baseline_y), dotless)
    br_dotless = fm.tightBoundingRect(dotless)
    br_real_i = fm.tightBoundingRect("i")

    dot_cx = cur_x + br_dotless.center().x()
    dot_r = br_dotless.width() * 0.60
    dot_cy = baseline_y + br_real_i.top() + dot_r

    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(QColor(red)))
    p.drawEllipse(QPointF(dot_cx, dot_cy), dot_r, dot_r)
    p.restore()

    cur_x += fm.horizontalAdvance(dotless)
    p.setPen(QColor(ink))
    p.drawText(QPointF(cur_x, baseline_y), "s")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fonts-dir", type=Path, default=None, help="包含 SIL OFL 字体文件（.ttf/.otf）的目录")
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent, help="输出 PNG 目录")
    args = parser.parse_args()

    _app = QGuiApplication.instance() or QGuiApplication([])

    if args.fonts_dir and args.fonts_dir.is_dir():
        for ext in ("*.ttf", "*.otf"):
            for font_file in sorted(args.fonts_dir.glob(ext)):
                QFontDatabase.addApplicationFont(str(font_file))

    args.out_dir.mkdir(parents=True, exist_ok=True)

    f_title = make_font("Plus Jakarta Sans", 120, QFont.DemiBold)
    cap_h = QFontMetricsF(f_title).tightBoundingRect("A").height()

    left_edge = 112.0
    baseline_y = 208.0
    logo_s = (cap_h * 1.04) / 82.9
    logo_y = (baseline_y + 1.5) - 102.9 * logo_s
    logo_x = left_edge - 18.1 * logo_s
    logo_right = logo_x + 109.9 * logo_s
    word_x = logo_right + 28.0

    for theme in ("light", "dark"):
        c = PALETTES[theme]
        svg = base_svg(c, logo_x, logo_y, logo_s)
        renderer = QSvgRenderer(svg.encode("utf-8"))
        if not renderer.isValid():
            raise RuntimeError(f"Invalid SVG for theme={theme}")
        for lang in ("zh", "en"):
            img = QImage(W * SCALE, H * SCALE, QImage.Format_RGBA8888)
            img.fill(Qt.transparent)
            with QPainter(img) as p:
                p.setRenderHint(QPainter.Antialiasing, True)
                p.setRenderHint(QPainter.TextAntialiasing, True)
                p.setRenderHint(QPainter.SmoothPixmapTransform, True)
                renderer.render(p)
                p.scale(SCALE, SCALE)

                draw_apsis_wordmark(p, word_x, baseline_y, f_title, c["ink"], c["red"])

                if lang == "zh":
                    slogan = "每道波形，皆有来处。"
                    f_sub = make_font("Noto Serif CJK SC", 28, QFont.Light, spacing=2.8)
                else:
                    slogan = "Every signal tells a story."
                    f_sub = make_font("Marcellus", 28, QFont.Normal, spacing=0.8)
                p.setFont(f_sub)
                p.setPen(QColor(c["sub"]))
                p.drawText(QPointF(left_edge, 282), slogan)

                f_bot = make_font("IBM Plex Mono", 14, QFont.Normal, spacing=1.5)
                p.setFont(f_bot)
                p.setPen(QColor(c["muted"]))
                p.drawText(QPointF(left_edge, 332), FORMATS)

            suffix = "" if lang == "zh" else "-en"
            dest = args.out_dir / f"banner-apsis-{theme}{suffix}.png"
            out = img.scaled(W, H, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            if not out.save(str(dest), "PNG"):
                raise RuntimeError(f"Failed to save {dest}")
            print(f"[BANNER] {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
