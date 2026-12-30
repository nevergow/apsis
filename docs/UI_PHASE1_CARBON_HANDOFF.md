# Carbon 接手单 · 阶段 1 第三轮工作区原型

> **历史接手单**　第三轮已在 Carbon 未完成的代码上续做，结果见[第三版评审](UI_PHASE1_THIRD.md)。以下保留接手时的反馈和建议。

**接手时状态：第二版已交付，Neil 提出 13 条新反馈，方向尚未确认。第三轮仅完成需求整理和源码定位，下面所有新行为均待实施和实测。** 只修改阶段 1 可交互原型。交付后暂停等 Neil，不进入阶段 2，不提交、推送或发版。

## 开始前

1. 从同一个工作目录接手。先看 [任务卡](UI_TASK_PROMPT.md)、[规范](UI_REFACTOR_SPEC.md) 第 12.2、13.1 节和任务卡列出的项目约定，再看[第二版实测](UI_PHASE1_REVISION.md)、[对照页](assets/ui-phase1/index.html)和本单。若只拿到 Git HEAD，将缺少整个原型。
2. 现场为 main，基线 86c0a7d，v2.0.7。先复核 git status -sb、git diff 和未跟踪文件。gui/workspace_prototype.py、gui/workspace_controls.py、tests/test_workspace_prototype.py、评审材料等尚未跟踪。保留 Carbon 和 Codex 的全部现场，包括 .dsh/、任务文档、已有基线及脚本。不要清理、重置或覆盖。第三轮截图另存，不覆盖前两轮。
3. 仓库根运行 `.venv/bin/python gui/main.py --workspace-prototype`。普通入口保持原样。原型配置隔离在 workspace-review。复用现有信号树、PlotSession、样式、轴、参考线和动作。勿另建解码器、长期影子状态或改 Rust。新增模块遵循双模式导入和打包登记。
4. 本轮最高优先级是减少重复、让各控件只操作其归属对象、提高净绘图区和泳道信息密度。先用现有原型重现，再按下列验收。建议方案可调整，区别于 Neil 的明确诉求。

## A · 信号栏一次改完整（反馈 1、2、3、11、12）

- **1 整体侧栏。** 建议叫「信号」，工作区还包含视图和画布。删掉内部「已选信号」折叠层和箭头，整个栏只有一个标题。保留左侧展开入口、Ctrl+B 及侧栏固定。固定后点画布不收起，取消固定可自动收起。保留左上加号进入独立管理窗口。相关代码在 gui/workspace_prototype.py 的 _make_current、_make_manager、dock_current、reflow、retranslate。当前 btn_pin_sidebar 被隐藏，复用 gui/main.py 的 btn_source_pill、btn_pin_sidebar、_on_pin_sidebar_toggled，避免再建固定状态。注意旧逻辑取消固定可能立即收起。
- **12 局部搜索。** 标题下加紧凑可清空搜索框，只筛当前列表，不改数据源勾选、曲线显隐、顺序、共轴归属和导出范围。支持信号名、报文、通道，保留同名项上下文。清空后恢复原分组折叠状态，空结果可清除。全库查找仍从加号或 Ctrl+K 进入。编辑框有焦点时 Delete 只删字。
- **3 去行尾齿轮与 ×。** gui/plot_selected_list.py 的委托绘制、宽度预留、_hit_part、悬停提示和双击热区一起处理，把空间归还名称与读数。keyPressEvent 已支持 Delete / Backspace 和多选移除。保留右键属性及移除、复选框显隐、色块。验证过滤后删除不会波及被过滤隐藏的行。
- **2 宽度自适应。** 用户提到右侧信号栏，当前原型停靠在左侧，两者按同一信号列表处理，同时验证浮窗和回停。建议用 QFontMetrics 和实际列宽逐步压缩。宽时显示完整名称、单位、Y 和比较值。中等宽度先缩留白、弱化重复来源、截短名称，保留区分同名信号所需信息。再窄时将单位集中显示，长数字自适应紧凑格式，保留符号、数量级和关键有效位，完整值可悬停或打开详细读数。仅改变显示，不回写精度设置。按列稳定分配空间，避免随数值跳动，临界宽度加回差。连续拖动核对表头同步、无抖动或文字叠压。
- **11 紧凑读数。** 保留 Y，A、B、ΔY 三项必须同一行。第二版已把三项排在第二行，但每条高 52 px，仍太松。建议宽时「信号 │ Y │ A │ B │ ΔY」共一行，列头共用。窄时允许名称与 Y 在上、三项紧排在同一行，控制行高。使用低对比竖线贯穿表头和对应数据列，数值右对齐，保留表头拖宽与双击复位。gui/plot_selected_panel.py 的 _lbl_val_col、compareRows、_SEL_COMPARE_ROLE 与 gui/plot_selected_list.py 的 sizeHint、paint 和命中同步改。实测无游标、C、A/B、C+A/B、枚举、负数、长单位、共轴和隐藏项。

## B · 建立一个「绘图设置」窗口（反馈 4，核心需求）

原有 gui/workspace_controls.py 的 AppearanceDialog 仅有线宽和线型，无法承担需求。用户希望类似 CANalyzer 的属性表。建议菜单叫「绘图设置…」，标题标明当前视图，避免「全局修改」误导为改所有工程。复用 WorkspaceCommands.batch 和 show_batch，让分析菜单、画布、信号右键都进入同一窗口，右键从目标行定位。可与选择信号的界面联动，但不要为改样式强制重走 BLF/DBC 加载。

建议左侧三个分类，右侧可搜索、排序、多选编辑的属性表。固定首列身份，双击单元格就地改，选中多行后一次修改同一属性。混合值显示「不同」，未改字段不写回。显示受影响行数，明确仅本视图。支持取消、应用、无效范围就地校验。表格使用稳定 key，不能按可变行号或显示名称写入。

| 分类 | 需要呈现的内容 | 已有实现 |
| --- | --- | --- |
| 曲线 | 信号、显示、颜色、线宽、线型、插值或连接方式、单位、精度、轴归属、Y 范围。盘点现有曲线属性含异常值过滤，复杂项可在行详情打开 | gui/plot_style_drawer.py、gui/plot_view.py 的 _on_style_*、_on_display_settings_requested、apply_curve_strokes。注意线型与插值是不同字段 |
| 坐标轴 | 轴名、成员、单位、自动或手动、上下限、适配。共轴按实际轴归并，修改前展示关联曲线，拒绝下限大于等于上限 | gui/plot_axis_panel.py、_focus_y_range_in_axis_panel、_on_axis_y_range_applied、effective_y_range |
| 参考线 | 对象或泳道、位置、标签、外观、可见性、添加、编辑、移除。以现有模型支持项为准 | _sync_ref_lines_panel、_on_add_ref_line_requested、_on_edit_ref_line_requested、_on_ref_line_toggled、_on_delete_ref_line_requested。保留删除撤销 |

用真实 4 条曲线、2 条共轴，验证改单项、跨行同改、取消、隐藏项、同名项、切换视图不串写，主图、泳道浮窗和旧属性入口保持一致。打开窗口不增加解码。阶段 1 只接通评审所需真实路径，剩余项在报告明确标记，避免可点击却无反馈的假控件。

## C · 其余对象入口（反馈 5、6、7、8、9、10、13）

- **5、13 右键分组与短名称。** 画布保留最常用的「添加信号…」「绘图设置…」「适配」等，其余归入「游标」「标注与参考线」「导出」「显示」。信号行保留显示、仅显示、属性、移除，多选与共轴放二级。根菜单尽量控制在 6–8 项。通查主菜单、二级菜单、右键及提示，将「添加已加载信号」「从已加载信号快速添加」统一为「添加信号…」。保留不同操作的语义和快捷键。检查 gui/workspace_controls.py 的 _LABELS、canvas_menu，gui/plot_view.py 的 _on_canvas_context_menu、gui/plot_selected_panel.py 的 _on_context_menu、gui/main.py 和 i18n。别改用户自定义名称。注意菜单动作既有 triggered 连接也有 exec 返回值分派，防止重复执行。
- **6 泳道独立视图。** gui/plot_lane_popup.py 的 LanePopupWindow 目前 btn_fit 只连 self.canvas.fit_all，右键也只有全量复位。复用主图「适配」分裂按钮，提供横向、纵向、全部，分别调用该浮窗画布 fit_x、fit_y、fit_all。更新右键和主题、翻译。保留 R/F、Esc、该窗口 F11 的原有语义。验收横向不改 Y，纵向不改时间窗，全部恢复两轴。
- **7、8 浮窗。** 检查 gui/plot_view_panel_window.py 的 ViewRefFloatingWindow 及其事件、信号、读数、轴设置宿主。用户反馈直角边框和置顶异常。建议去掉浮窗置顶按钮，保留侧栏固定。set_stay_on_top 会切换 WindowStaysOnTopHint 再 show，尚未实机复现具体故障，不要断言根因。检查已有保存状态。优先原生圆角或透明外层加圆角内框，防止四角仍露底色。深浅主题核对拖动、缩放、焦点、关闭回停和重复打开。
- **9 工具栏按钮错位已定位。** gui/plot_view.py 的 btn_hud_legend_popout 明确连接 _on_hud_legend_popout_clicked，所以点它会弹出信号栏。建议底栏移除此重复入口，连同相邻空分隔和自定义按钮配置一起检查，防止 setVisible("legend_popover" in opts) 再次显示。仅保留 ToolbarGrip 拖出工具栏，单击浮动手柄归位。信号浮出留在信号栏自身。
- **10 关于。** gui/main_dialogs.py 的 AboutDialog 目前硬编码 QLabel("FBC") 和 brandMark 背景。改用 QApplication.windowIcon() 的高分屏 pixmap，沿用 main.py 的 apply_app_icon 及主题资源，去旧底色。加可点击和可复制的项目地址 [github.com/nevergow/fast-blf-converter](https://github.com/nevergow/fast-blf-converter)，已从 git remote get-url origin 核对。验证打包程序及两种主题。

## 交付标准

- 对照第二版 1920×900 常规净绘图区 47.78%，纯净 62.34%，另收左栏 75.54%。最后一项不能作为常规模式 70% 达标证据。比较同宽至少可见多少条信号、各泳道高度和信息是否重复，另外核对 252 px 侧栏和 1366×768 小屏。
- 更新 tests/test_workspace_prototype.py，保留旧行为覆盖。执行任务卡要求的定向、全量、打包及真实 GUI 回归。复用第二版报告内的命令和本机 tmp/ui-phase1/ 探针，先复制修改旧控件引用。旧探针仍会操作 btn_collapse、AppearanceDialog 等，不能直接照跑或沿用旧通过数。检查百信号、万信号、游标、极值和会话次数，截图覆盖八场景及新属性表、浮窗、关于页。
- **既有风险。** 用旧工程副本，重开按 F5 可能把 4 条扩成 24 条。宽视窗的桶均值可能与原始采样有差异。本轮勿借机改解码或工程格式。Windows、双屏需如实注明实测范围。
- 更新评审记录与 docs/HANDOFF.md，逐条列明已实现、占位、未验证和风险。第三轮交付即暂停，等待 Neil 明确确认。
