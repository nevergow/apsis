#!/usr/bin/env python3
"""从 docs/assets/brand 的定稿 SVG 生成日夜图标及 Apsis 中英文 README 横幅。

运行 python scripts/make_icons.py [--fonts-dir DIR] [--banners-only] [--preview [PATH]] [--bundle PATH]。
依赖 PySide6 和 Pillow。横幅采用纯 SIL OFL 1.1 开源字体，详情见 docs/assets/brand/README.md。
"""

from __future__ import annotations

import argparse
import os
import struct
from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import (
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
BANNER_PALETTES = {
    "light": dict(
        bg="#FAF9F6",
        ink="#1C1B19",
        sub="#565550",
        red="#D04D24",
        blue="#215F83",
        grid="#E7E5DF",
        tick="#A5A29A",
    ),
    "dark": dict(
        bg="#181817",
        ink="#F2EFE8",
        sub="#BDBAB3",
        red="#F47B4E",
        blue="#7BB3D1",
        grid="#2C2B29",
        tick="#727069",
    ),
}


def _signal_traces() -> str:
    """蓝色主曲线和十二条细线在游标采样点交汇，交点两侧切线连续。"""
    paths = []
    for i in range(13):
        t = i / 12
        start, crest, tail = 291 - 218 * t, 120 + 130 * t, 272 - 81 * t
        trough, end = 320 - 124 * t, 144 + 189 * t
        slope = 27 - 54 * t
        d = (
            f"M-10 {start:.2f} C86 {start:.2f} 99 {crest:.2f} 211 {crest:.2f} "
            f"S342 {tail:.2f} 463 {tail:.2f} H560 "
            f"M1040 217 C1140 217 1150 {trough:.2f} 1250 {trough:.2f} "
            f"C1302 {trough:.2f} 1340 {247 + slope:.2f} 1376 247 "
            f"C1436 {247 - slope * 5 / 3:.2f} 1518 {end:.2f} 1612 {end:.2f}"
        )
        width, opacity = (7.5, 1.0) if i == 0 else (1.8, 0.49 - 0.31 * t)
        paths.append(f'<path stroke-width="{width}" stroke-opacity="{opacity:.3f}" d="{d}"/>')
    return "\n".join(paths)


def banner_base_svg(c: dict[str, str]) -> str:
    """两侧保留波形和刻度，中央渐隐为字标留白。"""
    grid = " ".join(
        [f"M{x} 50V370" for x in range(32, BANNER_W, 64)]
        + [f"M0 {y}H{BANNER_W}" for y in range(50, 371, 64)]
    )
    ticks = " ".join(
        f"M{x} 370v{-12 if x % 64 == 32 else -5}" for x in range(0, BANNER_W + 1, 16)
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{BANNER_W}" height="{BANNER_H}"
                 viewBox="0 0 {BANNER_W} {BANNER_H}">
  <defs>
    <linearGradient id="veil" x1="0" x2="1" y1="0" y2="0">
      <stop offset="0.16" stop-color="{c['bg']}" stop-opacity="0"/>
      <stop offset="0.318" stop-color="{c['bg']}"/>
      <stop offset="0.682" stop-color="{c['bg']}"/>
      <stop offset="0.84" stop-color="{c['bg']}" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <rect width="{BANNER_W}" height="{BANNER_H}" fill="{c['bg']}"/>
  <g fill="none">
    <path stroke="{c['grid']}" stroke-width="1.3" d="{grid}"/>
    <path stroke="{c['tick']}" stroke-width="1.4" d="{ticks}"/>
    <g stroke="{c['blue']}">{_signal_traces()}</g>
    <path stroke="{c['ink']}" stroke-width="9.5"
          d="M-12 117 C80 117 84 306 207 306 S334 170 438 170 C494 170 508 199 560 199
             M1040 186 C1110 186 1148 256 1212 256 C1297 256 1292 114 1376 114
             C1465 114 1469 305 1587 305 H1620"/>
  </g>
  <rect width="{BANNER_W}" height="{BANNER_H}" fill="url(#veil)"/>
  <g transform="translate(1376 0)">
    <path d="M0 75V370" stroke="{c['red']}" stroke-opacity=".55" stroke-width="1.8" stroke-dasharray="5 6"/>
    <path fill="{c['red']}" d="M-14 42H14Q19 42 16 46L3 60Q0 63 -3 60L-16 46Q-19 42 -14 42Z"/>
    <g stroke="{c['bg']}" stroke-width="5">
      <circle cx="0" cy="114" r="16" fill="{c['red']}"/>
      <circle cx="0" cy="247" r="16" fill="{c['blue']}"/>
    </g>
  </g>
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


def _draw_apsis_wordmark(p: QPainter, font: QFont, ink: str, red: str) -> None:
    # 用无点的 ı 排整行，再在字干正上方加朱红采样点。
    word = "Apsıs"
    fm = QFontMetricsF(font)
    x = BANNER_W / 2 - fm.tightBoundingRect(word).center().x()
    baseline = 222
    p.setFont(font)
    p.setPen(QColor(ink))
    p.drawText(QPointF(x, baseline), word)

    stem = fm.tightBoundingRect("ı")
    radius = stem.width() * 0.56
    dot_x = x + fm.horizontalAdvance("Aps") + stem.center().x()
    dot_y = baseline + fm.tightBoundingRect("A").top() + radius
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(red))
    p.drawEllipse(QPointF(dot_x, dot_y), radius, radius)
    p.restore()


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
            for font_file in sorted(fonts_dir.resolve().glob(ext)):
                QFontDatabase.addApplicationFont(str(font_file))

    f_title = _make_banner_font("Plus Jakarta Sans", 192, QFont.Bold, spacing=-4.4)
    slogans = (
        ("", "每道波形，皆有来处。", _make_banner_font("Noto Serif CJK SC", 41, spacing=5.6)),
        ("-en", "Every signal tells a story.", _make_banner_font("Marcellus", 41, spacing=1.2)),
    )

    for theme in ("light", "dark"):
        c = BANNER_PALETTES[theme]
        svg = banner_base_svg(c)
        renderer = QSvgRenderer(svg.encode("utf-8"))
        if not renderer.isValid():
            raise ValueError(f"横幅 SVG 解析失败: theme={theme}")
        for suffix, slogan, f_sub in slogans:
            img = QImage(BANNER_W * BANNER_SCALE, BANNER_H * BANNER_SCALE, QImage.Format_RGBA8888)
            img.fill(Qt.transparent)
            with QPainter(img) as p:
                p.setRenderHint(QPainter.Antialiasing, True)
                p.setRenderHint(QPainter.TextAntialiasing, True)
                p.setRenderHint(QPainter.SmoothPixmapTransform, True)
                renderer.render(p)
                p.scale(BANNER_SCALE, BANNER_SCALE)

                _draw_apsis_wordmark(p, f_title, c["ink"], c["red"])
                p.setFont(f_sub)
                p.setPen(QColor(c["sub"]))
                center = QFontMetricsF(f_sub).tightBoundingRect(slogan).center().x()
                p.drawText(QPointF(BANNER_W / 2 - center, 334), slogan)

            name = f"banner-apsis-centered-{theme}{suffix}"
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
    parser.add_argument("--banners-only", action="store_true", help="仅更新四张 README 横幅")
    parser.add_argument("--preview", type=Path, nargs="?", const=ROOT / "build/icon_preview_option_a.png")
    parser.add_argument("--bundle", type=Path, help="额外打包图标、横幅背景 SVG 及 PNG")
    args = parser.parse_args(argv)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    # SVG 文字排版需要在整个渲染过程中保留 Qt 应用实例。
    _app = QGuiApplication.instance() or QGuiApplication([])
    if args.bundle:
        args.bundle.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(args.bundle, "w", ZIP_DEFLATED) if args.bundle else nullcontext() as bundle:
        if not args.banners_only:
            write_icons(bundle)
        write_banners(bundle, fonts_dir=args.fonts_dir)
        if args.banners_only:
            return 0
        write_preview(BRAND / "preview.png")
        if bundle:
            bundle.write(BRAND / "preview.png", "preview.png")
    if args.preview:
        if args.preview.resolve() != BRAND / "preview.png":
            write_preview(args.preview)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
