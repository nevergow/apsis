# Apsis 图标与横幅

应用图标沿用双通道拱弧曲线与隐形游标设计：朱红倒三角与两个等半径采样点垂直对齐，工程文件（`.fbc`）图标保留同一组曲线并加上折角与滑块。

![应用与工程文件图标，日间在上，夜间在下](preview.png)

| 用途 | 日间 | 夜间 |
| --- | --- | --- |
| 应用主稿 | [SVG](app-light.svg) · [PNG](../../../gui/assets/icon_light.png) | [SVG](app-dark.svg) · [PNG](../../../gui/assets/icon.png) |
| 工程文件 | [SVG](project-light.svg) · [PNG](project-light.png) · [ICO](project-light.ico) · [ICNS](project-light.icns) | [SVG](project-dark.svg) · [PNG](project-dark.png) · [ICO](project-dark.ico) · [ICNS](project-dark.icns) |
| 中文横幅（`1600×420`） | [PNG](../banner-apsis-light.png) | [PNG](../banner-apsis-dark.png) |
| 英文横幅（`1600×420`） | [PNG](../banner-apsis-light-en.png) | [PNG](../banner-apsis-dark-en.png) |

## Apsis 横幅规范（SIL OFL 1.1 开源字体）

4 张 1600 × 420 定稿横幅（含独立复现脚本 [render_apsis_banner.py](apsis-preview/render_apsis_banner.py)）全部采用 **SIL OFL 1.1** 免费商用开源字体：

- **主字标 `Apsis`**：`Plus Jakarta Sans` SemiBold 120px（字母 `i` 顶圆点为朱红色，左侧搭配去框裸标按大写字母 `A` 实际高度等高锁排）
- **中文 Slogan**：思源宋体 `Noto Serif CJK SC` Light 28px（字距 `+2.8px`）——「每道波形，皆有来处。」
- **英文 Slogan**：`Marcellus` Regular 28px（字距 `+0.8px`）—— “Every signal tells a story.”
- **格式铭刻**：`IBM Plex Mono` Regular 14px（字距 `+1.5px`）—— `CSV  ·  EXCEL  ·  MDF4  ·  DAT  ·  BLF  ·  DBC`

## 维护与导出

主稿以 128 × 128 为坐标系，两个采样点半径均为 7.5。[小尺寸稿](optical/) 分别针对 16、24、32、48 像素绘制。48 和 64 像素共用半径为 8 的双点稿，32 和 40 像素只保留主交点，更小尺寸只保留三角与曲线。

从仓库根目录运行以下命令，需要 PySide6 和 Pillow；重新渲染横幅时，可通过 `--fonts-dir` 指向包含上述 4 款 SIL OFL 字体文件（`.ttf`/`.otf`）的目录（或先安装到系统字体目录）：

```sh
python scripts/make_icons.py --fonts-dir /path/to/ofl-fonts --bundle dist/Apsis-brand.zip
```

脚本根据 SVG 主稿更新运行时图标、打包图标与四张 1600 × 420 的 `banner-apsis-*.png` README 横幅。压缩包另含横幅背景 SVG、两套主题的 ICO、ICNS 与 16 至 1024 像素 PNG。

应用内图标随主题切换。Windows 和 macOS 打包图标沿用深色版。工程文件图标供 `.fbc` 文件关联使用。
