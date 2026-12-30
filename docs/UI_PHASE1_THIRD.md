# 波形工作区 · 阶段 1 第三版评审

**2026-12-28 · 四项试用反馈已修订，Neil 已确认原型方向（方案 A）**　基于 `main` 的 `86c0a7d`（v2.0.7），在第三版工作区上完成交付后新增的 4 项试用反馈修订。2026-12-28 Neil 确认按第三版方案 A 进入阶段 2，并确认暂时保留 20 px 独立泳道标题行及对应净绘图区基线。

[四版实机对照](assets/ui-phase1/index.html) · [左上峰值与游标](assets/ui-phase1/third/topleft-peak.png) · [宽列对齐](assets/ui-phase1/third/width-146.png) · [顶部两栏折叠](assets/ui-phase1/third/both-hidden.png) · [纯净退出入口](assets/ui-phase1/third/exit.png) · [宽栏 A/B](assets/ui-phase1/third/04-wide.png) · [绘图设置](assets/ui-phase1/third/curves.png) · [测量数据](assets/ui-phase1/third.json) · [第二版记录](UI_PHASE1_REVISION.md)

**建议先看 20 px 独立泳道标题行与顶部两栏独立收放，再试拖宽 Y 列核对长读数展开与对齐。** 改用不遮挡曲线的 20 px 独立泳道标题行后，1920×900 实机常规净绘图区为 **55.96%**（较第二版 47.78% 提升 8.18 个百分点，每泳道可绘高 210 px；第三版角标方案为 60.49% 但会局部遮挡左上波形）。折叠视图栏达 **60.05%**，两栏均折叠达 **61.47%**，纯净模式达 **68.93%**。316 px 侧栏能完整显示 17 条双游标读数，520 px 侧栏能显示 24 条（净绘图区 48.53%）。建议保留常规模式 70% 目标，暂不判定达标。

## 第三版试用反馈（已修订并复测）

以下四项交付后试用反馈已在阶段 1 原型中全部落地并通过定向 Qt 用例与 Cocoa 实机复核，Neil 已于 2026-12-28 确认该原型方向。

| 序号 | 试用问题 | 落地结果与核对证据 |
| --- | --- | --- |
| 1 | 拖宽 Y 列时读数仍贴着右边，原本显示不全的值没有展开。 | **已完成。** 联动列头、分隔线与同列共享内容锚点（`workspaceValContentWidth`）：所有可见行与 `Y` 列头共享同一右对齐基准线（见 [窄列 52 px](assets/ui-phase1/third/width-52.png) 与 [宽列 146 px](assets/ui-phase1/third/width-146.png)），拖宽后不再孤立死贴最右边框；移除枚举与长单位预截断，按用户设定精度完整恢复长负数（如 `-123456.7891`）、长枚举与长单位，宽栏四列比较区同样支持拖拽调宽与双击复位（[宽栏 520 px](assets/ui-phase1/third/04-wide.png)）。 |
| 2 | 泳道名称胶囊会遮挡曲线，第二版的独立标题更易读。 | **已完成。** 改用 **20 px 独立标题行**（波形裁剪与顶界下移至 `24 px`，零胶囊遮挡），保留可点击色标、名称、同名通道区分（如 `Spd (Ch1)` / `Spd (Ch2)`）、单位与共轴关系（如 `共轴 · 电压对比 [V]`，混合单位自动分列到成员）；紧凑堆叠模式下将游标 `A/B/C` 顶部抓手置于 24 px 粘性时间尺内，[左上角峰值与游标](assets/ui-phase1/third/topleft-peak.png)互不遮挡，净绘图区已全部重测。 |
| 3 | 纯净模式缺少可见的退出入口。希望菜单栏和视图标签栏各自用上下箭头收放。 | **已完成。** 菜单栏右上角与视图标签栏右端各自提供向上折叠箭头：单独折叠菜单栏在视图栏显示「▾ 菜单」（[59.52%](assets/ui-phase1/third/hidden.png)），单独折叠视图栏在菜单栏右上角显示「▾ 视图」（[60.05%](assets/ui-phase1/third/tabs-hidden.png)，已修复 `QMenuBar` 角部件宽度重算），两栏均收起时合并为 24 px 顶条并列「▾ 菜单 / ▾ 视图」（[61.47%](assets/ui-phase1/third/both-hidden.png)），并与「视图」菜单及画布右键「显示」同步。进入纯净模式时顶部提示「[退出纯净模式 · Esc / F11](assets/ui-phase1/third/exit.png)」3 秒，消隐后鼠标移至窗口顶部即时浮现，点击或按 Esc / F11 退出并恢复进入前的原顶部布局。 |
| 4 | 信号行悬浮框每次都列出显隐、改色、独奏、绘图设置和 Delete 移除，干扰读数。 | **已完成。** 移除信号行整串操作说明；悬浮框仅按需展示完整信号名、同名来源区分、单位、计算公式、共轴组、报文通道、后台补采/待加载状态、异常原因及完整未压缩读数（`Y` / `C` / `A` / `B` / `ΔY`）。勾选框与色标各自保留独立中英短提示；在普通、C、A/B、`update_visuals` 状态刷新及浮窗状态下验证说明均不重现。 |

## 试用

在仓库根目录执行。普通入口保留现有工作区，评审进程使用 `workspace-review` 独立配置，关闭自动恢复与更新检查。**旧工程请用副本**。重开后按 F5 可能扩大选择并改变视窗，导出或保存前请核对信号和时间范围。

```sh
.venv/bin/python gui/main.py --workspace-prototype
```

1. 点「数据源与信号管理」，添加 `fixtures/multi_channel.blf`，给 Ch1 和 Ch2 绑定 `fixtures/demo.dbc`，按 F5。核对选择，保留两路 Spd、一路 SpdValid 和一路 Temp1。点「完成」，再点「开始预览」。
2. 在左栏输入 Ch2，查看同名信号，清除筛选。打开双游标，拖动侧栏边界，比较两行和单行读数。用「详细读数」展开完整值。
3. 从「分析 → 绘图设置…」选两条 Spd，给它们设相同的轴归属，先应用。再到「坐标轴」看关联成员，试改上下限。回到「曲线」改两条线的线宽和线型，点取消可放弃本次尚未应用的改动。
4. 底部工具栏通过左端手柄拖出，单击手柄归位。F10 收放菜单，F11 进入纯净模式，Esc 恢复。macOS 中 Ctrl 快捷键对应 ⌘，功能键是否需要 Fn 由系统设置决定。

## 对照 13 条反馈

| 序号 | 可操作的结果与验证 |
| --- | --- |
| 1 | [信号栏](assets/ui-phase1/third/03-signals.png)只保留一层标题。左上按钮和 Ctrl+B 收放。固定时点画布保持展开，取消固定后到下次点画布才收起。「+」与 Ctrl+K 打开管理窗口。 |
| 2 | 名称按可用宽度截短，同名项保留通道或报文。数值按字体宽度压缩，长数优先保留符号与数量级，悬停或[宽表](assets/ui-phase1/third/06a-wide.png)查看详情。拖动表头竖线调宽，双击复位。测了负数、长单位、枚举、隐藏项与共轴项。 |
| 3 | 删除行尾齿轮、× 及命中区。通过复选框显隐，通过右键或 Delete / Backspace 移除。搜索框内退格只改文字，多选后筛选再删除不会删除被筛掉的信号。 |
| 4 | 分析菜单、[画布右键](assets/ui-phase1/third/context.png)和[信号右键](assets/ui-phase1/third/row-context.png)进入同一绘图设置。支持查找、排序、固定首列、双击编辑、批量修改和取消。实际测了仅改两条、混合值、同名信号、跨视图恢复与旧窗口拒绝写回。 |
| 5 | 画布和信号的常用操作放在首层，游标、标注、导出、显示、共轴等操作按对象分组。实测两个右键菜单都只分派一次，能定位到目标行。 |
| 6 | [独立泳道](assets/ui-phase1/third/lane.png)的「适配」和右键提供横向、纵向、全部。横向保留 Y，纵向保留时间窗。主图更改线型和范围后，浮窗同步更新。 |
| 7、8 | [信号](assets/ui-phase1/third/float.png)、[坐标轴](assets/ui-phase1/third/axis-float.png)、[读数](assets/ui-phase1/third/readout-float.png)与[事件](assets/ui-phase1/third/event-float.png)浮窗使用圆角外框，移除置顶并忽略旧置顶偏好。深浅主题逐一检查了拖动、缩放、焦点和关闭或回停。侧栏固定仍可用。未复现旧置顶故障的具体成因。 |
| 9 | [底部工具栏](assets/ui-phase1/third/toolbar.png)移除重复的信号浮出按钮和自定义项。实测拖动、归位和信号栏自己的浮出、关闭互不干扰。 |
| 10 | 关于页使用应用图标与可打开、复制的项目链接。验证了[浅色](assets/ui-phase1/third/about.png)、[深色](assets/ui-phase1/third/about-dark.png)和复制内容，未打开外部站点。打包程序做了启动与内核自检，关于页截图来自源码运行。 |
| 11 | 窄栏 A/B 行高从 52 减为 40 px，第二行始终并列 A、B、ΔY。宽栏 28 px 同行显示信号和四个读数。Y 优先取 [C](assets/ui-phase1/third/04c-c.png)、指针、A、B，表头注明来源。 |
| 12 | [局部筛选](assets/ui-phase1/third/filter.png)按名称、报文或通道匹配。清除后恢复分组折叠和顺序，画布可见性、数据源选择与导出范围保持独立。 |
| 13 | 菜单和工具提示统一使用「添加信号…」。会话里有可用候选时提供快速选择，其他情形回到信号库。绘图设置有改动时明确提示「应用并添加信号…」。 |

### 属性修改边界与设计取舍

- **当前视图。** [曲线](assets/ui-phase1/third/curves.png)支持显隐、颜色、线宽、线型、连接方式、单位、精度、轴归属、Y 范围和异常值过滤。单位只改显示。表格草稿按稳定标识写回，只触及变更字段。取消放弃未应用项。切换视图时关闭旧泳道窗口，恢复各视图自己的默认线型、单位和过滤设置。
- **关联成员。** [坐标轴](assets/ui-phase1/third/axes.png)按共享关系列出成员和范围。实际显示范围跟随可见成员，调整时包含组内隐藏项。支持自动、手动、适配，拒绝下限大于等于上限。为避免写到错误的成员，轴归属和范围分两次应用。X-Y 纵轴从轴页设置。独立轴使用信号名，共轴组可重命名。
- **参考线。** [参考线页](assets/ui-phase1/third/refs.png)可新增、编辑和删除，保留目标、位置、标签、颜色、线宽、线型和可见性。沿用原删除撤销通知。截图为应用前草稿。
- **自行选定的布局与参数。** 沿用左侧停靠、默认宽 316 px。列表视口达到 356 px 时切为单行，缩至 340 px 以下才回双行，避免临界宽度反复切换。泳道最小高度 68 px，采用 20 px 独立标题行（波形顶界 `rect.top() + 24 px`），颜色块仍可点击改色，游标抓手置于 24 px 粘性时间尺内，消除左上角标题与游标对曲线峰值的遮挡。侧栏收起时恢复画布读数浮条。
- **性能取舍。** 24 信号基准的同一视口中，可见或部分可见的泳道由 7 条增至 11 条。最初缩放、平移稳定中位数升至 545、570 ms。尝试最小高度 100 px 仍未解决。最终保留 68 px，将默认 1.5 px 曲线的均值辅助线由 1.08 px 调为 1 个设备像素。主曲线、其他线宽、包络和采样不变。稳定耗时下降，首帧仍略慢。

## 空间与操作成本

macOS 26.5.2 arm64，Python 3.12.7，PySide6 6.12.0，内核 2.0.7。对照页含 105 张 Cocoa 窗口或控件原图，第三版（修订后）50 张。100% 缩放，默认浅色中文，另有深色和英文。波形使用脚本生成的 BLF 和 DBC 实际文件，非实车采集。Ch1、240 万帧、6 个报文、24 条信号，选中 4 条，2 条电压曲线共轴，共 3 条泳道，时间窗 0–42 s。

沿用[首版测量方法](UI_PHASE1_REVIEW.md)。取各泳道实际波形上下界与可见区域的交集，面积合计除以窗口客户区面积。20 px 独立标题行与轴区、侧栏、工具栏和留白均已排除在外。

| 条件 | 原版净值 | 第二版净值 | 第三版（角标） | 第三版修订（20px 独立标题） | 修订后每泳道可绘高 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [实机 1920×900 常规](assets/ui-phase1/third/03-signals.png) | 33.01% | 47.78% | 60.49% | **55.96%** | 210 px |
| [实机 1366×768 常规](assets/ui-phase1/third/08-small.png) | 21.19% | 37.83% | 51.34% | **46.57%** | 166 px |
| 实机最大化 2560×932 | 39.07% | 52.12% | 65.00% | **60.35%** | 220.67 px |
| 离屏 1920×1080 常规 | 37.98% | 52.97% | 63.74% | **59.96%** | 270 px |
| 实机 1920×900 [F10 折叠菜单栏](assets/ui-phase1/third/hidden.png) | — | 51.29% | 64.05% | **59.52%** | 223.33 px |
| 实机 1920×900 [折叠视图栏](assets/ui-phase1/third/tabs-hidden.png) | — | — | — | **60.05%** | 225.33 px |
| 实机 1920×900 [顶部两栏均折叠](assets/ui-phase1/third/both-hidden.png) | — | — | — | **61.47%** | 230.67 px |
| 实机 1920×900 [F11 纯净模式](assets/ui-phase1/third/clean.png) | — | 62.34% | 73.46% | **68.93%** | 258.67 px |
| 实机 1920×900 [纯净并收起左栏](assets/ui-phase1/third/no-sidebar.png) | — | 75.54% | 88.83% | **83.35%** | 258.67 px |

- **验收口径。** 1920×900 常规画布控件占 72.73%，泳道占 63.69%，净值 55.96%。第二版同宽净高度按泳道宽和面积反算约 182 px，本版改回 20 px 独立标题行后每泳道仍比第二版多约 28 px，且彻底消除角标遮挡曲线问题。申请 1920×1080 实机窗口受屏幕限制，实际客户区 1920×932，净值 56.79%。指定 1080p 最大化仍待实机验证。离屏常规离目标差 10.04 个百分点，离屏 1920×1080 纯净模式为 **70.77%**。
- **密度。** 同一 699 px 列表视口按第二版 52 px 行高可放 13 行，此为等高换算。第三版用 100 条曲线实测，252 和 316 px 栏宽均完整显示 17 行，520 px 显示 24 行。组标题会占空间。
- **缩放。** Cocoa 100%、125%、150%、200% 实际客户区依次为 1366×768、1500×746、1280×640、1280×640。核心控件可达检查通过，管理窗前三项 940×600，最后一项 940×466。未对每个对话框逐缩放验收。
- **八个场景。** [空工程](assets/ui-phase1/third/01-empty.png)、[绑定与搜索](assets/ui-phase1/third/02-library.png)、多信号、窄栏 A/B、管理窗口[打开](assets/ui-phase1/third/05a-open.png)与[收起](assets/ui-phase1/third/05b-closed.png)、[底部工具并用](assets/ui-phase1/third/06-details.png)、[深色](assets/ui-phase1/third/07-dark.png)和小屏均保留前后图。管理窗口开关不改变主画布宽度。Voltage > 40 V 持续至少 0.1 s 检出 566 项，纯净模式往返后事件和读数一起恢复，两面板并用净值由第二版 17.16% 升至 24.89%。
- **操作路径。** 启动可见按钮和输入控件总数为原版 40、首版 24、第二版 14、第三版 16、本轮修订 18（新增菜单栏与视图栏各自右上折叠箭头）。按一次点击、快捷键、连续输入或文件选择各 1 步计。空工程从中央打开管理窗口到绑定 Ch1 共 5 步，比原版多 1 步，解析另加 1 步。已解析后查找并添加信号仍为 3 步，已有 A/B 至写出文件仍为 4 步。窄栏短值直接可读，完整宽表 1 步。

## 性能与正确性

每格为中位数 / 最慢值，单位 ms。万信号库含 1,250 个报文，检索含 150 ms 防抖，检索和展开各 5 次，滚动 100 次，筛选前后选择一致。百信号使用 `bench_large.blf` 与 `bench.dbc`，1,224,600 帧，每项 16 次。

| Cocoa 操作 | 原版 | 第二版 | 第三版 |
| --- | ---: | ---: | ---: |
| 万信号检索 | 385.27 / 387.43 | 376.08 / 400.22 | 383.99 / 391.28 |
| 全部展开 | 67.55 / 81.99 | 81.89 / 90.94 | 88.17 / 98.29 |
| 滚动一步 | 1.95 / 3.74 | 1.59 / 2.56 | 1.61 / 2.48 |
| 百信号悬停 | 15.44 / 16.41 | 17.39 / 18.56 | 17.21 / 18.75 |
| 更新 A 读数 | 16.62 / 18.04 | 17.87 / 18.56 | 17.15 / 17.64 |
| 拖动 A | 19.93 / 30.72 | 21.20 / 27.10 | 21.12 / 28.30 |

打开详细读数和浮出读数时，拖动 A 分别为 22.32 / 23.62 和 23.35 / 24.29。百行绘图设置首次打开至绘制为 149.78 ms，单次观测。打开会话 1 次、添加信号 3 次，切换面板或打开设置新增均为 0。只统计 Python 侧调用。万信号全展开、部分首帧和百信号操作仍较原版慢，暂不判定性能全面达标。

同机离屏视口 1589×714，各版 3 个进程，冷加载每次新建缓存，热操作各 18 次。四版夹具 SHA-256 一致。整张可滚动画布由 1589×2782 变为 1589×1698。每轮 24 个尖峰总览、局部极值和异步过期结果丢弃均通过。

| 操作 | 原版 | 第二版 | 第三版 | 较原版变化 |
| --- | ---: | ---: | ---: | ---: |
| 冷加载 · 首帧 | 152.32 / 159.38 | 142.23 / 148.82 | 149.90 / 154.40 | -1.6% / -3.1% |
| 冷加载 · 稳定 | 341.23 / 344.93 | 307.84 / 308.89 | 331.49 / 336.55 | -2.9% / -2.4% |
| 缩放 · 首帧 | 54.03 / 59.20 | 54.97 / 61.03 | 61.63 / 74.11 | +14.1% / +25.2% |
| 缩放 · 稳定 | 376.97 / 408.41 | 375.74 / 406.00 | 242.66 / 253.85 | -35.6% / -37.8% |
| 平移 · 首帧 | 57.00 / 65.43 | 57.37 / 66.42 | 65.95 / 77.30 | +15.7% / +18.1% |
| 平移 · 稳定 | 393.92 / 401.25 | 389.55 / 401.16 | 240.68 / 253.48 | -38.9% / -36.8% |
| 悬停 · 首帧 | 16.82 / 24.97 | 14.12 / 20.44 | 12.19 / 18.53 | -27.6% / -25.8% |
| 悬停 · 稳定 | 33.51 / 50.64 | 27.48 / 38.16 | 27.63 / 37.59 | -17.6% / -25.8% |
| 拖动 A · 首帧 | 16.22 / 27.41 | 16.34 / 26.20 | 17.08 / 21.19 | +5.3% / -22.7% |
| 拖动 A · 稳定 | 33.35 / 42.46 | 31.73 / 43.38 | 31.09 / 37.68 | -6.8% / -11.2% |
| 拖动 B · 首帧 | 23.13 / 27.45 | 17.18 / 25.16 | 13.60 / 19.07 | -41.2% / -30.5% |
| 拖动 B · 稳定 | 39.60 / 43.95 | 29.60 / 39.30 | 25.56 / 33.65 | -35.4% / -23.4% |

- **游标与导出。** 4–10 s 视窗，5.50、8.50 s 的 Voltage 为 33.50 和 −35.51 V，与窄窗单样本一致。离屏模拟选择目录并实际写出 CSV，301 行数据加 1 行表头，共 3,940 字节。与原版及前两版 SHA-256 相同，均为 `8a12433e426628dbaef1568284b2f7166060d7b8641a10b8452faf0f849d8a8d`。
- **恢复检查。** 普通入口生成的完整预设在原型中恢复了双视图、调色板、单位、精度及计算信号，工作区快照能读回。模拟事件窗损坏位置及已消失屏幕的坐标能回退。跨通道同名信号和两个视图内的同一信号均有测试。
- **原版已有的失败。** 旧 `Review.fbc` 副本原有 4 条、0–42 s。重开后选择为空，按 F5 解析后变为 24 条，开始预览为 0–2 s，共轴仍在。宽视窗读数可能取到像素分桶均值，详见[首版等宽对照](UI_PHASE1_REVIEW.md)。本次未改工程格式或取值算法。
- **范围与缺口。** 13 条反馈均有可操作路径，无新增纯展示按钮。尚未完成逐项英文校对、所有属性与绘图模式组合、任意损坏布局、Windows、实机双屏拔插和指定 1080p 最大化验收。本轮保留阶段 1 入口，等待 Neil 明确确认。

## 改动与复测

接手时两个原型用例失败，实际绘图设置窗口也会在冻结列初始化时出错。修正样本键和控件调用，拆分对话框，隔离单元格原始值与展示文字，修复排序筛选后的行定位、手输单位提交、共享轴、参考线和多视图同步。保留原有信号树、PlotSession、主题及动作，未改 Rust、解码器、依赖或工程格式。

| 文件 | 职责 |
| --- | --- |
| `gui/main.py`、`workspace_prototype.py`、`workspace_controls.py`、`workspace_menus.py` | 原型入口、布局与模式、工具栏、右键动作 |
| `gui/workspace_plot_settings.py`、`workspace_property_{widgets,rows,edits,changes}.py` | 属性表界面、编辑器、行渲染、修改和校验写回 |
| `gui/plot_selected_{list,panel}.py`、`plot_view.py`、`plot_pickers.py` | 筛选、紧凑读数、命中、泳道与菜单接入 |
| `gui/plot_lane_popup.py`、`plot_view_panel_window.py`、`event_search_dock.py`、`main_dialogs.py`、`i18n.py` | 适配、浮窗、关于与文案 |
| `packaging/FastBLFConverter.spec`、`tests/test_workspace_prototype.py` | 8 个原型模块登记与 12 个原型 Qt 用例（含 4 项试用反馈专项回归） |

定向 66 项通过。全量 Rust 228 项及独立 release ignored 4 项、Pytest 334 项（零失败、零跳过）、Acceptance 56 项、GUI 自检及工作树保护通过。源码返回 `SELFTEST_OK version=2.0.7 kernel=yes`。离线对照页通过 JavaScript 语法检查及 105 张图片完整性核对。

以下为仓库根目录的主要命令。辅助探针、构建与日志仅在本机忽略目录 `tmp/ui-phase1/`。全量命令使用已有 release 内核和隔离构建的 debug wheel，子命令见[首版复核记录](UI_PHASE1_REVIEW.md)。真实截图和压力测试以 Cocoa 运行。受软件版本和机器负载影响，时延结果仅用于此次评审。

```sh
p=tmp/ui-phase1
QT_QPA_PLATFORM=offscreen FBLF_CONFIG_DIR="$PWD/$p/v3-test" FAST_BLF_LOG_DIR="$PWD/$p/v3-log" .venv/bin/python -m pytest -q tests/test_workspace_prototype.py tests/test_signal_state_sync.py tests/test_legend_axis_groups.py tests/test_signal_search.py tests/test_time_range_matrix.py tests/test_external_preview_parity.py tests/test_event_search_panel.py --tb=short
.venv/bin/python "$p/verify.py" sol-v3-delivery
bash "$p/last_cocoa.sh"
.venv/bin/python -u "$p/dpi_v3.py" verify-dpi
.venv/bin/python -u "$p/stress_v3.py" after-r3-catalog
.venv/bin/python -u "$p/stress_v3.py" after-r3-done-hundred
.venv/bin/python -u "$p/project_v2.py" after-r3-reopen
node --check "$p/viewer-v3.js"
.venv/bin/python "$p/view_v3.py"
export QT_QPA_PLATFORM=offscreen FBLF_CONFIG_DIR="$PWD/$p/v3-test" FAST_BLF_LOG_DIR="$PWD/$p/v3-log"
.venv/bin/python "$p/legacy_v3.py"
.venv/bin/python "$p/measure_v3.py" after-r3-measure
.venv/bin/python "$p/ab_path_v2.py" after-r3-done-output
for i in 1 2 3; do .venv/bin/python "$p/wave_v2.py" "wave-r3-final-after$i"; done
export FBLF_CONFIG_DIR="$PWD/$p/v3-last-smoke" FAST_BLF_LOG_DIR="$PWD/$p/v3-last-smoke-log" PYINSTALLER_CONFIG_DIR="$PWD/$p/v3-last-pyi-cache"
.venv/bin/python gui/main.py --workspace-prototype --selftest
.venv/bin/pyinstaller --noconfirm --distpath "$PWD/$p/v3-last-pyi-dist" --workpath "$PWD/$p/v3-last-pyi-work" packaging/FastBLFConverter.spec
"$p/v3-last-pyi-dist/FastBLFConverter/FastBLFConverter" --workspace-prototype --selftest
"$p/v3-last-pyi-dist/FastBLFConverter.app/Contents/MacOS/FastBLFConverter" --workspace-prototype --selftest
```

复核日志包括 `v3-intake.log`、`v3-delivery-target.log`、`v3-delivery.log`、`v3-done.log`、`v3-done-extra.log`、`v3-legacy.log`、`v3-reopen.log`、`v3-done-export.log`、`v3-last-build.log`、`v3-last-*-smoke.log` 和 `v3-viewer-done.log`。历史交接见[原始 13 条反馈](UI_PHASE1_CARBON_HANDOFF.md)。

## 确认记录（2026-12-28）

- **Neil 已确认原型方向（方案 A）**：主窗口左侧保留单层「信号」工作台（当前信号 + 自适应实时读数 + 局部筛选 + `详细读数` 联动），数据源摘要/异常提示/向上折叠与统一信号库承载于非模态「数据源与信号管理」窗口（`+` / `Ctrl+K` / `Ctrl+Shift+D`），阶段 2 按此承载架构落实规范第四章。
- **画布占比基线确认**：确认暂时保留 20 px 独立泳道标题行与当前实测净绘图区基线（实机 `1920×900` 常规 **55.96%**、顶部两栏折叠 **61.47%**、纯净模式 **68.93%**；离屏 `1920×1080` 常规 **59.96%**、纯净 **70.77%**）。
- **阶段归档**：按 Neil 指示先将阶段 1 工作区原型独立提交本地 commit，随后推进阶段 2。
