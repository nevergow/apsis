# Apsis 图标与横幅

应用图标沿用双通道拱弧曲线与隐形游标设计：朱红倒三角与两个等半径采样点垂直对齐，工程文件（`.fbc`）图标保留同一组曲线并加上折角与滑块。

![应用与工程文件图标，日间在上，夜间在下](preview.png)

| 用途 | 日间 | 夜间 |
| --- | --- | --- |
| 应用主稿 | [SVG](app-light.svg) · [PNG](../../../gui/assets/icon_light.png) | [SVG](app-dark.svg) · [PNG](../../../gui/assets/icon.png) |
| 工程文件 | [SVG](project-light.svg) · [PNG](project-light.png) · [ICO](project-light.ico) · [ICNS](project-light.icns) | [SVG](project-dark.svg) · [PNG](project-dark.png) · [ICO](project-dark.ico) · [ICNS](project-dark.icns) |
| 中文横幅（`1600×420`） | [PNG](../banner-apsis-centered-light.png) | [PNG](../banner-apsis-centered-dark.png) |
| 英文横幅（`1600×420`） | [PNG](../banner-apsis-centered-light-en.png) | [PNG](../banner-apsis-centered-dark-en.png) |

## Apsis 横幅规范

字标与标语按字形轮廓居中。两侧波形向中央渐隐，右侧的倒三角、朱红极值点与蓝色采样点沿用应用图标的游标设计。中英文与日夜主题共用同一套构图，旧版左对齐方案保留在 [apsis-preview](apsis-preview/) 中供对照。

横幅使用三款 SIL OFL 1.1 字体。

| 文字 | 字体 | 字号 | 字距 |
| --- | --- | --- | --- |
| Apsis（朱红色 i 点） | [Plus Jakarta Sans](https://github.com/google/fonts/tree/main/ofl/plusjakartasans) Bold | 192 px | −4.4 px |
| 每道波形，皆有来处。 | [Noto Serif CJK SC](https://github.com/notofonts/noto-cjk/tree/main/Serif) Regular | 41 px | +5.6 px |
| Every signal tells a story. | [Marcellus](https://github.com/google/fonts/tree/main/ofl/marcellus) Regular | 41 px | +1.2 px |

## 维护与导出

主稿以 128 × 128 为坐标系，两个采样点半径均为 7.5。[小尺寸稿](optical/) 分别针对 16、24、32、48 像素绘制。48 和 64 像素共用半径为 8 的双点稿，32 和 40 像素只保留主交点，更小尺寸只保留三角与曲线。

从仓库根目录运行以下命令，需要 PySide6 和 Pillow；重新渲染横幅时，可通过 `--fonts-dir` 指向包含上述 3 款 SIL OFL 字体文件（`.ttf`/`.otf`）的目录（或先安装到系统字体目录）：

```sh
# 仅更新中英文 README 的四张横幅
python scripts/make_icons.py --banners-only --fonts-dir /path/to/ofl-fonts

# 重新生成全部品牌资产并打包
python scripts/make_icons.py --fonts-dir /path/to/ofl-fonts --bundle dist/Apsis-brand.zip
```

脚本根据 SVG 主稿更新运行时图标、打包图标与四张 1600 × 420 的 `banner-apsis-centered-*.png` README 横幅。压缩包另含横幅背景 SVG、两套主题的 ICO、ICNS 与 16 至 1024 像素 PNG。

应用内图标随主题切换。Windows 和 macOS 打包图标沿用深色版。工程文件图标供 `.fbc` 文件关联使用。
