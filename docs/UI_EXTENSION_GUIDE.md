# UI 扩展指南

从用户当前操作的对象选入口，再决定谁保存状态。正式入口 `gui/main.py` 的 `build_main_window()` 已调用 `_init_workspace_workbench()`。类名 `WorkspacePrototype` 沿用评审期名称。开发和验收从正式入口启动，`--workspace-prototype` 使用独立评审配置。

## 阶段 5 续测入口

- 在“绘图设置 → 工具栏”配置整条浮动栏和各工具。工具栏隐藏后从视图菜单或同一设置页恢复。选项沿用 `hud_tools`，[工具栏模块](../gui/plot_toolbar.py)负责计算实际可见按钮，收窄时的临时隐藏不覆盖用户选项。字号和选项应在当前视图重算。
- 曲线设置用委托绘制可编辑外观，单击时再创建下拉框或输入框。共轴分组通过草稿、成员校验、应用统一写回。相对秒仍是标注存储依据，绝对日期编辑依赖数据源的起始时间。
- 画布位置首绘与数值就绪须同时测量。工具栏和枚举测量共用既有绘图会话，指标见[续测数据](assets/ui-phase5/followup/README.md)。

## 功能放在哪里

| 用户正在做什么 | 入口与参考实现 | 状态归属 |
| --- | --- | --- |
| 添加日志、绑定 DBC、排查来源、查找信号 | 点来源摘要或 Ctrl+Shift+D 进入管理窗，＋ 或 Ctrl+K 进入信号库。复用 [来源诊断](../gui/workspace_sources.py) 和 [库筛选](../gui/workspace_library.py) | 主窗现有来源集合、信号模型与代理。筛选只决定哪些行可见 |
| 看当前信号、隐藏、移除、排序或跨泳道拖放 | 左栏 [当前信号](../gui/plot_selected_panel.py) 与 [排序](../gui/workspace_signal_sort.py)。多列数值放「详细读数」 | 每个视图保存选择顺序、显隐和轴组。列表、画布和读数使用同一信号键 |
| 缩放、游标、调轴、改线型 | 高频动作放画布工具栏，低频动作放「更多」或 [绘图设置](../gui/workspace_plot_settings.py)。对象操作放对应菜单 | 当前视图的波形会话和绘图设置。用现有视图接口读写范围与游标 |
| 查找事件、标注并对照波形 | 从分析菜单打开非模态面板，视图菜单控制显示。参考 [事件检索](../gui/event_search_dock.py) 和 [事件标注](../gui/workspace_aux_dock.py) | 控制器管理停靠、浮出和关闭。检索结果属于查询，标注属于工程 |
| 导入表格、批量写文件 | [导入对话框](../gui/external_import_dialog.py) 管映射，[批量导出栏](../gui/batch_export.py) 管选择副本 | 预览和实际导入用同一配方。导出独立保存来源、信号、公式与区间 |

## 给已有动作增加入口

以「事件检索」为例，跟踪 `MainWindow._build_command_menus()` 创建的 `_menu_event_search`，再看 [WorkspaceCommands](../gui/workspace_controls.py) 如何把同一个动作放进面板菜单。按以下顺序接线。

1. 用 `rg` 查动作、业务槽和快捷键。已有 QAction 直接 `menu.addAction(action)`，工具按钮用 `button.setDefaultAction(action)`。需要新动作时，在同一装配位置用局部 `command` 或 `WorkspaceCommands._command` 建一次，回调连接独立模块。带参数的槽显式适配 `triggered(bool)`。
2. 由真实状态刷新 enabled、checked 和禁用原因。全局状态沿用 `_sync_command_menu_state()`，对象状态在菜单打开时计算。面板关闭、重新停靠或浮窗置前也要回写动作勾选。测试菜单、快捷键、按钮各执行一次只触发一次。
3. 画布右键走 [WorkspaceMenus.exec_canvas_menu](../gui/workspace_menus.py)，按曲线、轴或参考线命中构造动作。信号行、详细表、泳道共用 `exec_signal_menu_for_key`，传稳定键和多选快照。复用文件内的菜单绑定与分发表，选中后统一执行。根菜单最多 7 项，低频项进子菜单。核心功能保留可见入口。
4. 快捷键先查冲突。复用 `should_route_key_to_input` 与已有焦点保护。分别在画布、搜索框、可编辑单元格和浮窗验证 Delete、Esc、F5、F11、X，确认编辑、关闭和画布动作只作用于当前对象。

例如，把已有检索动作加到新面板的菜单和按钮时，让装配层把同一个 QAction 传给面板。快捷键和状态更新由创建者管理。

```python
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QToolButton


def attach_search(menu: QMenu, button: QToolButton, action: QAction) -> None:
    menu.addAction(action)
    button.setDefaultAction(action)
```

验收时从三个入口依次打开和关闭检索，再将检索浮出，在另一视图切换会话。检查浮窗是否复用、过期结果是否清除，以及勾选状态是否与面板一致。

## 面板、工程和布局

- 新辅助面板依照事件检索的 `DockHost` 声明所需能力。控制器持有同一个 panel，停靠、浮出、回停时只换容器，连接一次信号，主窗关闭时解绑。用 `clamp_bottom_dock_heights` 给画布留空间。检索和读数应能同时看见。
- 当前信号、画布与浮窗共享会话。读数沿用 [LiveReadoutModel](../gui/plot_live_readouts.py) 和已有游标数据。排序用点击时快照，动态读数继续更新。筛选、眼睛隐藏、移除分别验证。用通道、报文和来源限定的稳定键识别同名信号。拿到代理模型的行索引时先映射回原模型，再取稳定键。
- 跨视图状态看 [view_tabs.py](../gui/view_tabs.py)。工程快照沿用 `_collect_full_preview_settings`、`_apply_preview_settings_snapshot` 和 [project_session.py](../gui/project_session.py)。新增字段给旧工程提供默认值，在副本上重开、F5、预览、切换并返回原视图，逐项比对顺序、共轴、视窗、公式和标注。
- 窗口位置、折叠、宽高写入 UI 偏好。沿用 [WorkspaceLayoutController](../gui/workspace_layout.py) 的 `load_prefs`、`save_prefs`、`sanitize_layout_prefs` 和 `clamp_rect_to_screens`。检查损坏字段、屏幕消失、F11 往返和恢复默认布局。布局重置只处理布局字段，验证工程和配方仍可用。
- 信号复制用 `wave_selection` 和 `BatchExportBar.capture`。复制时保留眼睛隐藏项和失效原因，后续修改仅作用于各自页面。复制 A/B 或视窗单独调用 `time_window`。启动前重新验证来源和非空选择。转换接口把空映射解释为全选，所以清空必须在创建任务前返回。
- 新模块以数据类、纯函数或 Qt 信号和槽通信。大型入口只装配和路由。异步查询沿用已有缓存和过期结果丢弃机制。核对浮出、回停前后的会话打开与增量加信号次数，保留原始极值、公式和导出精度。

## 示例：在详细读数中加一列

1. 先检查 `_cursor_data_payload()` 的行字段。已有字段就按信号键取值。若缺字段，扩充共享数据结构，分别定义有效零、隐藏、无样本、失效来源和错误的表现。
2. 在详细表模型中接列名、单位、数值对齐、工具提示和排序用的原始数值。列宽设置按列标识恢复，给既有偏好设置默认值。左栏仅在这一列确实属于高频读数时才增加展示。
3. 用同名双通道数据和双视图测一次筛选、隐藏、重排和重新停靠。切到 252 px 侧栏核对长负值，移动 A/B 后检查行序与冻结快照。把显示值与原始点、CSV 逐项对照。宽窗的已知误差及复现参数见验收记录。

## 外观与打包

用 [theme_tokens.current()](../gui/theme_tokens.py) 取当前调色板。普通面板用 `surface`、`border`、`text_primary`，强调色留给主要操作和选中态。异常配文字或原因提示，零值与缺样分开。窄列先收起次要信息，数值右对齐，单位和符号优先保留。显示格式只在绘制或委托层处理。

优先复用 [ui_kit.py](../gui/ui_kit.py) 的开关、进度按钮、抽屉和提示条。沿用 [theme_loader.py](../gui/theme_loader.py) 加载主题，顶层窗口按需调用 `apply_window_theme`。组件提供 `apply_theme()` 和 `retranslate()`，浮出时同样刷新。正文用 `i18n.tr` 与中英词条，工作区双语动作沿用 `_command` 注册和重译。切语言后重新量列宽和最小尺寸，检查标题、焦点、单位、图标提示与长负值。

同级模块同时支持脚本和包导入。新增模块同步登记 [PyInstaller spec](../packaging/FastBLFConverter.spec) 的 `hiddenimports`。运行时 Qt 限 Core、Gui、Widgets，QtTest 用于测试。

```python
try:
    import theme_tokens, ui_kit
except ImportError:
    from gui import theme_tokens, ui_kit
```

## 合并前怎么验

从仓库根目录运行与改动相邻的测试，再按[执行协议](EXECUTION_PROTOCOL.md)跑全量回归、打包和启动自检。以下示例覆盖导航、状态恢复与复制边界。

```sh
.venv/bin/python -c 'from gui import workspace_controls, workspace_layout, batch_export'
(cd gui && ../.venv/bin/python -c 'import workspace_controls, workspace_layout, batch_export')
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_workspace_phase*.py tests/test_workspace_lifecycle_persistence.py
.venv/bin/python gui/main.py
```

实机检查中英文、深浅色、窄栏、不同缩放、屏幕拔插与重新启动。记录平台、客户区、DPR、夹具规模、操作起止点、截图和实测值。新增读数或画布路径还要比较同视口冷加载与预热操作，核对宽窄时间窗读数、尖峰和过期请求。参见[阶段 5 验收记录](UI_PHASE5_ACCEPTANCE.md)。
