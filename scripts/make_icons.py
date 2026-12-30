#!/usr/bin/env python3
"""从 docs/assets/brand 的定稿 SVG 生成日夜图标及 Apsis 中英文 README 横幅。

运行 python scripts/make_icons.py [--fonts-dir DIR] [--preview [PATH]] [--bundle PATH]。
依赖 PySide6 和 Pillow。横幅采用纯 SIL OFL 1.1 开源字体，详情见 docs/assets/brand/README.md。
"""

from __future__ import annotations

import argparse
import os
import re
import struct
from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image
from PySide6.QtCore import QPointF, Qt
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

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "docs" / "assets"
BRAND = ASSETS / "brand"
RUNTIME = ROOT / "gui" / "assets"
PACKAGING = ROOT / "packaging"
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
ICNS_SIZES = {
    b"icp4": 16, b"icp5": 32, b"ic07": 128, b"ic08": 256, b"ic09": 512,
    b"ic11": 32, b"ic12": 64, b"ic13": 256, b"ic14": 512, b"ic10": 1024,
}

BANNER_W, BANNER_H, BANNER_SCALE = 1600, 420, 3
BLUE_D = (
    "M1050 301 C1100 301 1120 273 1160 273 S1226 302 1268 284 "
    "S1312 258 1344 239 S1424 161 1484 161 S1560 187 1612 187"
)
INK_D = (
    "M1050 221 C1096 221 1110 184 1150 184 S1194 210 1220 210 "
    "C1270 210 1286 119 1344 119 C1421 119 1446 281 1515 281 S1580 234 1614 234"
)
PEAK_X, PEAK_Y, LOW_Y = 1344, 119, 239
BANNER_FORMATS = "CSV  ·  EXCEL  ·  MDF4  ·  DAT  ·  BLF  ·  DBC"
BANNER_PALETTES = {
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


def _remap_path(d: str, x0: float, k: float) -> str:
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


def _naked_logo_svg(c: dict[str, str]) -> str:
    return f"""
    <path fill="{c['red']}" d="M53 20H75Q80 20 77 24L66.5 35Q64 37.5 61.5 35L51 24Q48 20 53 20Z"/>
    <path d="M23 99C56 99 71 60 105 60" stroke="{c['blue']}" stroke-linecap="round" stroke-linejoin="round" stroke-width="7.8" fill="none"/>
    <path d="M23 80C37 72 46 53 64 53C82 53 91 72 105 80" stroke="{c['ink']}" stroke-linecap="round" stroke-linejoin="round" stroke-width="10.2" fill="none"/>
    <circle cx="64" cy="53" r="11.2" fill="{c['bg']}"/>
    <circle cx="64" cy="53" r="7.8" fill="{c['red']}"/>
    <circle cx="64" cy="79.2" r="11.2" fill="{c['bg']}"/>
    <circle cx="64" cy="79.2" r="7.8" fill="{c['blue']}"/>
    """


def banner_base_svg(
    c: dict[str, str],
    logo_x: float,
    logo_y: float,
    logo_s: float,
    x0: float = 630.0,
    k: float = 1.72,
) -> str:
    px = x0 + (PEAK_X - 1050) * k
    step = 56 * k
    xs = [x0 + 14 * k + i * step for i in range(int((BANNER_W - x0) / step) + 2)]
    grid = " ".join(
        [f"M{x:.1f} 68V352" for x in xs]
        + [f"M{x0:.1f} {y}H{BANNER_W}" for y in range(68, 353, 56)]
    )
    tick_xs = [x0 + 14 * k + i * 14 * k for i in range(int((BANNER_W - x0) / (14 * k)) + 2)]
    ticks = " ".join(f"M{x:.1f} 352v{-14 if i % 4 == 0 else -6}" for i, x in enumerate(tick_xs))
    tri = (
        f'<path fill="{c["red"]}" d="M{px-13:.1f} 63 H{px+13:.1f} Q{px+18:.1f} 63 {px+15:.1f} 67 '
        f'L{px+3:.1f} 80 Q{px:.1f} 83 {px-3:.1f} 80 L{px-15:.1f} 67 Q{px-18:.1f} 63 {px-13:.1f} 63Z"/>'
    )
    cursor = (
        f'<path stroke="{c["red"]}" stroke-opacity="0.18" stroke-width="1.2" '
        f'stroke-dasharray="4 4" d="M{px:.1f} 90V352"/>'
    )
    logo_g = f'<g transform="translate({logo_x:.2f} {logo_y:.2f}) scale({logo_s:.4f})">{_naked_logo_svg(c)}</g>'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{BANNER_W}" height="{BANNER_H}" viewBox="0 0 {BANNER_W} {BANNER_H}">
  <defs>
    <linearGradient id="fade" x1="0" x2="1" y1="0" y2="0">
      <stop offset="0.16" stop-color="{c['bg']}"/>
      <stop offset="1" stop-color="{c['bg']}" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <rect width="{BANNER_W}" height="{BANNER_H}" fill="{c['bg']}"/>
  <g fill="none" stroke="{c['grid']}">
    <path stroke-width="1.3" d="{grid}"/>
    <path stroke="{c['tick']}" stroke-width="1.4" d="{ticks}"/>
  </g>
  {cursor}
  <g fill="none" stroke-linecap="round" stroke-linejoin="round">
    <path stroke="{c['blue']}" stroke-width="5.6" d="{_remap_path(BLUE_D, x0, k)}"/>
    <path stroke="{c['ink']}" stroke-width="7.6" d="{_remap_path(INK_D, x0, k)}"/>
  </g>
  <rect x="{x0-16:.1f}" y="0" width="190" height="{BANNER_H}" fill="url(#fade)"/>
  {tri}
  <g stroke="{c['bg']}" stroke-width="5">
    <circle cx="{px:.1f}" cy="{PEAK_Y}" r="13.5" fill="{c['red']}"/>
    <circle cx="{px:.1f}" cy="{LOW_Y}" r="13.5" fill="{c['blue']}"/>
  </g>
  {logo_g}
</svg>"""


def _make_banner_font(
    family: str, px: float, weight: QFont.Weight = QFont.Normal, spacing: float = 0.0
) -> QFont:
    f = QFont(family)
    f.setPixelSize(int(round(px)))
    f.setWeight(weight)
    if spacing:
        f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


def _draw_apsis_wordmark(
    p: QPainter, x: float, baseline_y: float, font: QFont, ink: str, red: str
) -> None:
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


def raster(svg: str, width: int, height: int, scale: int) -> Image.Image:
    renderer = QSvgRenderer(svg.encode("utf-8"))
    if not renderer.isValid():
        raise ValueError("SVG 解析失败")
    image = QImage(width * scale, height * scale, QImage.Format_RGBA8888)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        renderer.render(painter)
    pixels = Image.frombytes("RGBA", (image.width(), image.height()), image.constBits().tobytes())
    method = Image.Resampling.BOX if width <= 20 else Image.Resampling.LANCZOS
    return pixels.resize((width, height), method)


def render_icon(target_size: int, *, light: bool = False, project: bool = False) -> Image.Image:
    """16/24 无点，32 单点，48/64 双点加粗，较大尺寸用原稿。"""
    folder = BRAND
    for limit, master in ((16, 16), (24, 24), (40, 32), (64, 48)):
        if target_size <= limit:
            folder = BRAND / "optical" / str(master)
            break
    name = ("project" if project else "app") + ("-light" if light else "-dark")
    svg = (folder / f"{name}.svg").read_text(encoding="utf-8")
    scale = 8 if target_size <= 64 else 4 if target_size <= 256 else 2
    return raster(svg, target_size, target_size, scale)


def encode(image: Image.Image, fmt: str = "PNG", **options) -> bytes:
    buf = BytesIO()
    image.save(buf, format=fmt, **options)
    return buf.getvalue()


def icns(pngs: dict[int, bytes]) -> bytes:
    # 按标准 1x / 2x 槽位写入原始 PNG，保留 16 和 32 px 专稿。
    chunks = []
    for code, size in ICNS_SIZES.items():
        png = pngs[size]
        chunks.append(struct.pack(">4sI", code, 8 + len(png)) + png)
    data = b"".join(chunks)
    return struct.pack(">4sI", b"icns", 8 + len(data)) + data


def write_icons(bundle: ZipFile | None) -> None:
    for light, theme in ((True, "light"), (False, "dark")):
        suffix = "_light" if light else ""
        for project, role in ((False, "app"), (True, "project")):
            name = f"{role}-{theme}"
            sizes = sorted({*ICO_SIZES, 20, 40, 96, 512, 1024})
            images = {n: render_icon(n, light=light, project=project) for n in sizes}
            pngs = {n: encode(image) for n, image in images.items()}
            ico = encode(images[256], "ICO", sizes=[(s, s) for s in ICO_SIZES],
                         append_images=[images[s] for s in ICO_SIZES if s < 256])
            mac = icns(pngs)
            if project:
                for ext, data in (("png", pngs[512]), ("ico", ico), ("icns", mac)):
                    (BRAND / f"{name}.{ext}").write_bytes(data)
            else:
                folder = RUNTIME / f"icons{suffix}"
                folder.mkdir(parents=True, exist_ok=True)
                for n in ICO_SIZES:
                    (folder / f"icon_{n}.png").write_bytes(pngs[n])
                (RUNTIME / f"icon{suffix}.png").write_bytes(pngs[512])
                (RUNTIME / f"icon{suffix}.ico").write_bytes(ico)
                if not light:
                    (PACKAGING / "icon.ico").write_bytes(ico)
                    (PACKAGING / "icon.icns").write_bytes(mac)
            if bundle:
                bundle.write(BRAND / f"{name}.svg", f"{name}/{name}.svg")
                for master in sorted((BRAND / "optical").glob(f"*/{name}.svg")):
                    bundle.write(master, f"{name}/{name}-{master.parent.name}.svg")
                for n, png in pngs.items():
                    bundle.writestr(f"{name}/{name}-{n}.png", png)
                bundle.writestr(f"{name}/{name}.ico", ico)
                bundle.writestr(f"{name}/{name}.icns", mac)
            print(f"[ICON] {name}")


def write_banners(bundle: ZipFile | None, fonts_dir: Path | None = None) -> None:
    if fonts_dir and fonts_dir.is_dir():
        for ext in ("*.ttf", "*.otf"):
            for font_file in sorted(fonts_dir.glob(ext)):
                QFontDatabase.addApplicationFont(str(font_file))

    f_title = _make_banner_font("Plus Jakarta Sans", 120, QFont.DemiBold)
    cap_h = QFontMetricsF(f_title).tightBoundingRect("A").height()

    left_edge = 112.0
    baseline_y = 208.0
    logo_s = (cap_h * 1.04) / 82.9
    logo_y = (baseline_y + 1.5) - 102.9 * logo_s
    logo_x = left_edge - 18.1 * logo_s
    logo_right = logo_x + 109.9 * logo_s
    word_x = logo_right + 28.0

    for theme in ("light", "dark"):
        c = BANNER_PALETTES[theme]
        svg = banner_base_svg(c, logo_x, logo_y, logo_s)
        renderer = QSvgRenderer(svg.encode("utf-8"))
        if not renderer.isValid():
            raise ValueError(f"横幅 SVG 解析失败: theme={theme}")
        for lang in ("zh", "en"):
            img = QImage(BANNER_W * BANNER_SCALE, BANNER_H * BANNER_SCALE, QImage.Format_RGBA8888)
            img.fill(Qt.transparent)
            with QPainter(img) as p:
                p.setRenderHint(QPainter.Antialiasing, True)
                p.setRenderHint(QPainter.TextAntialiasing, True)
                p.setRenderHint(QPainter.SmoothPixmapTransform, True)
                renderer.render(p)
                p.scale(BANNER_SCALE, BANNER_SCALE)

                _draw_apsis_wordmark(p, word_x, baseline_y, f_title, c["ink"], c["red"])

                if lang == "zh":
                    slogan = "每道波形，皆有来处。"
                    f_sub = _make_banner_font("Noto Serif CJK SC", 28, QFont.Light, spacing=2.8)
                else:
                    slogan = "Every signal tells a story."
                    f_sub = _make_banner_font("Marcellus", 28, QFont.Normal, spacing=0.8)
                p.setFont(f_sub)
                p.setPen(QColor(c["sub"]))
                p.drawText(QPointF(left_edge, 282), slogan)

                f_bot = _make_banner_font("IBM Plex Mono", 14, QFont.Normal, spacing=1.5)
                p.setFont(f_bot)
                p.setPen(QColor(c["muted"]))
                p.drawText(QPointF(left_edge, 332), BANNER_FORMATS)

            suffix = "" if lang == "zh" else "-en"
            name = f"banner-apsis-{theme}{suffix}"
            dest = ASSETS / f"{name}.png"
            out = img.scaled(BANNER_W, BANNER_H, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            if not out.save(str(dest), "PNG"):
                raise RuntimeError(f"保存横幅失败: {dest}")
            if bundle:
                bundle.writestr(f"banners/{name}-bg.svg", svg)
                bundle.write(dest, f"banners/{name}.png")
            print(f"[BANNER] {dest.name}")


def write_preview(dest: Path) -> None:
    """逐个尺寸展示应用与工程文件，供日夜主题原像素对照。"""
    sizes = (128, 64, 48, 32, 24, 16)
    width = sum(2 * n + 50 for n in sizes)
    sheet = Image.new("RGB", (width, 340), "#F3F1EC")
    sheet.paste("#181816", (0, 170, width, 340))
    for row in (0, 1):
        x = 18
        for n in sizes:
            for project in (False, True):
                img = render_icon(n, light=row == 0, project=project)
                sheet.paste(img, (x, 170 * row + (170 - n) // 2), img)
                x += n + 14
            x += 22
    dest.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(dest, "PNG")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fonts-dir", type=Path, default=None, help="包含 SIL OFL 字体文件（.ttf/.otf）的目录")
    parser.add_argument("--preview", type=Path, nargs="?", const=ROOT / "build/icon_preview_option_a.png")
    parser.add_argument("--bundle", type=Path, help="额外打包图标、横幅背景 SVG 及 PNG")
    args = parser.parse_args(argv)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    # SVG 文字排版需要在整个渲染过程中保留 Qt 应用实例。
    _app = QGuiApplication.instance() or QGuiApplication([])
    if args.bundle:
        args.bundle.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(args.bundle, "w", ZIP_DEFLATED) if args.bundle else nullcontext() as bundle:
        write_icons(bundle)
        write_banners(bundle, fonts_dir=args.fonts_dir)
        write_preview(BRAND / "preview.png")
        if bundle:
            bundle.write(BRAND / "preview.png", "preview.png")
    if args.preview:
        if args.preview.resolve() != BRAND / "preview.png":
            write_preview(args.preview)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
