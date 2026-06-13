# OBS 虚拟摄像头双机支持 TODO

## 边界

- [ ] 改造目标只在项目根目录主程序，入口是 `main.py`。
- [ ] `二次开发资料` 只做参考，不作为最终运行模块。
- [ ] 不把 `二次开发资料/kaibo`、`screen_monitor4`、共享内存、场景管理器接入主程序。
- [ ] 行为树节点原则上不改，继续通过 `ExecutionContext` 获取截图和执行输入。
- [ ] 尽量不直接改目标程序作者高频更新的业务文件，二开逻辑优先放到独立适配层。
- [ ] OBS/CH9329 改造不改变现有项目文件语义；节点坐标、输入方式、采集源作为全局运行配置处理。

## 实施顺序

- [ ] 第一阶段只打通 OBS 截图链路：配置默认值、OBS 采集适配层、`ScreenService` 分流、`ScreenshotManager` 委托。
- [ ] 第二阶段收敛截图旁路：确认行为树执行、属性预览、放大镜、组件截图都优先走 `ScreenService`。
- [ ] 第三阶段打通 CH9329 输入链路：输入适配层、输入管理器注册、启动初始化、坐标规则。
- [ ] 第四阶段再接设置界面：把 OBS/CH9329 设置区做成独立组件，由 `settings_tab.py` 挂载。
- [ ] 每个阶段都保持默认行为不变，只有显式选择 `obs_camera` 或 `ch9329` 时才进入二开路径。

## 上游更新与冲突控制

- [ ] 本地保留两条分支：`upstream-main` 跟踪目标程序作者原版，`dev-obs-ch9329` 承载二开改动。
- [ ] 上游更新时，先更新 `upstream-main`，再把 `upstream-main` 合并或变基到 `dev-obs-ch9329`。
- [ ] 二开新增代码集中放入独立文件，例如 `bt_utils/obs_camera_capture.py`、`bt_utils/ch9329_input.py`。
- [ ] 原项目文件只做最小接线改动，避免在大文件里穿插大量二开逻辑。
- [ ] 对 `main.py` 只增加初始化钩子，不把 OBS/CH9329 具体协议写进 `main.py`。
- [ ] 对 `bt_core/context.py` 只增加采集源/输入方式分支，不修改行为树执行语义。
- [ ] 对 `bt_utils/input_manager.py` 只注册 `ch9329` 引擎，不改变已有 `pyautogui`、`dd`、`ib`、`bg` 行为。
- [ ] 对 `bt_utils/screen_service.py` 只增加 `obs_camera` 分流，不改变 `screen` 和 `window` 默认路径。
- [ ] 对 `bt_gui/settings_tab.py` 的改动集中在新增配置区，尽量不重排现有设置 UI。
- [ ] 新增配置项必须带默认值，默认保持原版行为：`capture.source = "screen"`，输入仍为 `pyautogui`。
- [ ] 新增配置读取优先通过 `extension_config.py`，不要在 `context.py`、`screen_service.py`、`input_manager.py` 到处写配置键名。
- [ ] 不修改现有行为树节点文件，避免节点注册、序列化、旧项目兼容出现合并冲突。
- [ ] 不修改现有项目文件格式，OBS/CH9329 只作为全局运行配置，不写入每个行为树项目。
- [ ] 如果必须改高频文件，在文件顶部或独立小函数中形成清晰补丁块，减少后续手工冲突范围。
- [ ] 避免复制整段上游代码到二开文件；通过封装和调用现有公共接口接入。
- [ ] 为二开改动建立固定标记注释，例如 `# OBS_CH9329_EXTENSION`，便于上游合并时快速定位。
- [ ] 每次上游同步后优先检查接线文件：`main.py`、`settings_manager.py`、`screen_service.py`、`context.py`、`input_manager.py`、`settings_tab.py`。

## 推荐目录组织

- [ ] `bt_utils/obs_camera_capture.py`：OBS 虚拟摄像头采集实现。
- [ ] `bt_utils/ch9329_input.py`：CH9329 输入引擎实现。
- [ ] `bt_utils/extension_config.py`：集中读取 OBS/CH9329 配置，减少多处直接访问 `SettingsManager`。
- [ ] `bt_utils/capture_router.py`：集中处理截图源选择和裁剪规则，减少 `screen_service.py` 改动。
- [ ] `bt_utils/coordinate_policy.py`：集中判断 OBS/窗口/本机输入/CH9329 的坐标转换规则。
- [ ] `bt_gui/extension_settings.py`：独立实现 OBS/CH9329 设置区，再由 `settings_tab.py` 少量挂载。

## 合并优先级

- [ ] 优先保留上游对行为树执行、节点、序列化、项目管理的修改。
- [ ] 优先保留本地对 OBS 截图源和 CH9329 输入引擎的新增文件。
- [ ] 若 `settings_manager.py` 冲突，先接受上游结构，再补回 `capture` 和 CH9329 默认配置项。
- [ ] 若 `settings_tab.py` 冲突，先接受上游 UI，再重新挂载二开设置区。
- [ ] 若 `context.py` 冲突，先接受上游执行语义，再补回 OBS 坐标和 CH9329 坐标分支。
- [ ] 若 `input_manager.py` 冲突，先接受上游输入方式列表，再补回 `ch9329` 注册。
- [ ] 若 `screen_service.py` 冲突，先接受上游截图修复，再补回 `obs_camera` 分流。

## `main.py`

- [ ] 新增 `initialize_capture()`。
- [ ] `initialize_capture()` 读取 `SettingsManager` 的 `capture.source`。
- [ ] `capture.source == "screen"` 时不做额外初始化。
- [ ] `capture.source == "obs_camera"` 时只做配置合法性检查，不在启动期强制打开摄像头。
- [ ] 修改 `initialize_input()`，不要只实例化旧的 `InputController()`。
- [ ] `initialize_input()` 改为初始化 `InputControllerManager()`。
- [ ] 当前输入方式包含 `ch9329` 时，尝试创建 CH9329 输入引擎。
- [ ] CH9329 串口未配置或连接失败时记录日志，不阻断 GUI 启动。
- [ ] CH9329 初始化失败时保持已选择配置不变，不自动改回 `pyautogui`，避免误操作本机。
- [ ] `check_admin_for_driver()` 仍只处理 `dd`、`ib`，不要为 `ch9329` 做提权。
- [ ] `main()` 初始化顺序调整为：workspace、驱动权限、OCR、capture、input、节点注册、GUI。

## 配置

- [ ] 修改 `config/settings_manager.py` 的 `DEFAULT_SETTINGS`。
- [ ] 新增 `capture.source`，默认值 `screen`。
- [ ] 新增 `capture.obs_camera_index`，默认值 `0`。
- [ ] 新增 `capture.obs_width`，默认值 `1920`。
- [ ] 新增 `capture.obs_height`，默认值 `1080`。
- [ ] 新增 `capture.obs_fps`，默认值 `30`。
- [ ] 新增 `capture.obs_crop`，默认值 `None`。
- [ ] 在 `input` 下新增 `ch9329_port`，默认值空字符串。
- [ ] 在 `input` 下新增 `target_width`，默认值 `1920`。
- [ ] 在 `input` 下新增 `target_height`，默认值 `1080`。
- [ ] 在 `input` 下新增 `ch9329_baudrate`，默认值 `9600` 或按实际模块资料确认。
- [ ] 在 `input` 下新增 `ch9329_coordinate_mode`，默认值 `absolute`，预留后续相对模式或调试用。
- [ ] 配置迁移只负责补默认值，不强行覆盖用户已有 `input.keyboard_method`、`input.mouse_method`。

## 配置访问

- [ ] 新增 `ExtensionConfig` 或等价轻量函数，统一提供 `get_capture_source()`、`get_obs_config()`、`get_ch9329_config()`。
- [ ] `obs_crop` 统一解析为 `None` 或 `(left, top, right, bottom)`，非法值记录日志并按 `None` 处理。
- [ ] 分辨率、FPS、摄像头索引统一做整数转换和范围校验，调用方不重复写校验逻辑。
- [ ] 所有调用方只判断语义方法，例如 `is_obs_capture_enabled()`、`is_ch9329_enabled()`。

## OBS 摄像头采集

- [ ] 新增 `bt_utils/obs_camera_capture.py`。
- [ ] 实现 OBS 摄像头单例或可复用实例，避免每次截图反复打开设备。
- [ ] 使用 `cv2.VideoCapture(camera_index)` 打开 OBS Virtual Camera。
- [ ] 设置摄像头宽高和 FPS。
- [ ] 读取帧失败时返回 `None` 或抛出可诊断异常。
- [ ] 将 OpenCV BGR 帧转换为 `PIL.Image`。
- [ ] 支持 `capture(region=None)`。
- [ ] `region` 使用 OBS 输出帧坐标：`(left, top, right, bottom)`。
- [ ] 支持 `obs_crop`，优先对完整帧做裁剪，再应用节点传入的 `region`。
- [ ] 增加 `probe_devices(max_index=10)`，返回可打开索引、实际宽高、首帧状态。
- [ ] 摄像头实例检测到索引、宽高、FPS 配置变化时重建，避免重启前读到旧设备参数。
- [ ] 提供 `close()` 或 `release()`，由截图清理流程或应用退出时调用。
- [ ] 连续读取失败时记录最近错误和失败次数，避免日志刷屏。
- [ ] 参考 `二次开发资料/screen_monitor4/screen_monitor.py` 的摄像头读取方式。
- [ ] 不复制 `screen_monitor4` 的共享内存和场景调度逻辑。

## 截图服务

- [ ] 修改 `bt_utils/screen_service.py`。
- [ ] `capture_screen(region=None)` 根据 `capture.source` 分流。
- [ ] `screen` 模式保留 `ImageGrab.grab()`。
- [ ] `obs_camera` 模式调用 `ObsCameraCapture.capture(region)`。
- [ ] `capture_window(hwnd, region=None)` 在 `screen` 模式保留 `WindowCapture`。
- [ ] `capture_window(hwnd, region=None)` 在 `obs_camera` 模式忽略 `hwnd`，按 OBS 帧坐标截图。
- [ ] 修改 `bt_utils/screenshot.py`。
- [ ] `ScreenshotManager.get_full_screenshot()` 委托 `ScreenService.capture_screen()`。
- [ ] `ScreenshotManager.get_region_screenshot(region)` 委托 `ScreenService.capture_screen(region)`。
- [ ] 移除或绕开 `ScreenshotManager` 中直接调用 `ImageGrab.grab()` 的路径。
- [ ] 检查并收敛其他截图旁路：`bt_gui/bt_editor/property.py` 预览上下文、`bt_utils/magnifier.py` fallback、`bt_gui/widgets.py` 等。
- [ ] 已经通过 `bt_utils/proxies.py` 转发到 `ScreenService` 的路径无需重复改造，只确认调用方没有绕过代理。
- [ ] OBS 模式下 `get_virtual_screen_bounds()` 可继续返回本机虚拟桌面；不要把它当作 OBS 帧尺寸来源。

## 执行上下文

- [ ] 修改 `bt_core/context.py` 的 `ExecutionContext.get_screenshot()`。
- [ ] 保留现有帧级截图缓存。
- [ ] `screen` 模式保留 `_bound_window` 和 `WindowCapture` 分支。
- [ ] `obs_camera` 模式忽略 `_bound_window`，直接走 `ScreenService.capture_screen(region)`。
- [ ] 坐标转换判断委托给 `coordinate_policy.py` 或独立小函数，避免在点击、移动、滚轮中重复条件。
- [ ] 修改 `execute_mouse_click()`。
- [ ] 鼠标方法为 `ch9329` 时，不做窗口客户区到屏幕坐标转换。
- [ ] `capture.source == "obs_camera"` 时，不做窗口坐标转换。
- [ ] 修改 `execute_mouse_move()`，应用同样的坐标规则。
- [ ] 修改 `execute_mouse_scroll()`，带 position 时应用同样的坐标规则。
- [ ] 保留非 OBS、非 CH9329 场景下的现有坐标转换逻辑。

## CH9329 输入

- [ ] 新增 `bt_utils/ch9329_input.py`。
- [ ] 实现 `CH9329InputController(BaseInputController)`。
- [ ] 实现串口打开、关闭、写入队列、异常状态记录。
- [ ] 优先实现同步写入的最小可用版本；确认稳定后再引入后台写入队列。
- [ ] 实现 `key_press()`。
- [ ] 实现 `key_down()`。
- [ ] 实现 `key_up()`。
- [ ] 实现 `mouse_click()`。
- [ ] 实现 `mouse_down()`。
- [ ] 实现 `mouse_up()`。
- [ ] 实现 `mouse_move(position, relative=False)`。
- [ ] 实现 `mouse_scroll()`。
- [ ] 绝对鼠标坐标按 `target_width`、`target_height` 映射到 CH9329 绝对坐标。
- [ ] 绝对坐标映射时对 x/y 做边界夹取，避免超出 CH9329 协议范围。
- [ ] 相对鼠标位移超过 `-127..127` 时拆包发送。
- [ ] `is_driver_available()` 对 CH9329 表示依赖库和串口配置是否满足，不要求管理员权限。
- [ ] `cleanup()` 关闭串口并释放队列线程；重复调用必须安全。
- [ ] 参考 `二次开发资料/kaibo/OutPut/ch9329.py` 的协议封装和串口写入。
- [ ] 参考 `二次开发资料/docs/通信命令测试举例.txt` 的键盘、鼠标命令格式。
- [ ] 参考 `二次开发资料/docs/鼠标相对移动说明.txt` 的相对位移编码。

## 输入管理器

- [ ] 修改 `bt_utils/input_manager.py`。
- [ ] `get_available_methods()` 增加 `ch9329`。
- [ ] `ch9329` 显示名为 `CH9329 键鼠线`。
- [ ] `ch9329.requires_admin` 为 `False`。
- [ ] `_create_engine("ch9329")` 返回 `CH9329InputController`。
- [ ] 键盘和鼠标都允许选择 `ch9329`。
- [ ] CH9329 不可用时返回 `None`，让上层记录失败，不自动降级到本机输入。
- [ ] 修改 `bt_utils/input_controller_factory.py`。
- [ ] 旧的 `InputController()` 遇到 `ch9329` 时委托 `InputControllerManager`。
- [ ] `_get_input_method_from_settings()` 不把 `ch9329` 当成 `dd` 类驱动检测，也不触发管理员降级。
- [ ] 保持 `pyautogui`、`dd` 旧路径兼容。

## 设置界面

- [ ] 修改 `bt_gui/settings_tab.py`。
- [ ] 输入方式下拉框显示 `CH9329 键鼠线`。
- [ ] 新增 CH9329 串口配置项。
- [ ] 新增被控机分辨率配置项：宽、高。
- [ ] 新增画面采集配置区。
- [ ] 采集源选项：本机屏幕、OBS 虚拟摄像头。
- [ ] OBS 配置项：摄像头索引、宽、高、FPS、裁剪区域。
- [ ] 增加摄像头枚举按钮或入口。
- [ ] 枚举结果只展示索引、实际宽高、首帧是否可读。
- [ ] OBS/CH9329 设置区优先放入 `bt_gui/extension_settings.py`，`settings_tab.py` 只负责调用挂载函数。
- [ ] 裁剪区域输入采用明确格式提示：`left,top,right,bottom`；保存前解析失败则提示并不写入。
- [ ] 切换输入方式或采集源后沿用当前“重启应用才能生效”的交互。

## 行为树节点

- [ ] 不改 `bt_nodes/conditions/image.py`，继续走 `_get_region_image(context)`。
- [ ] 不改 `bt_nodes/conditions/ocr.py`，继续走 `_get_region_image(context)`。
- [ ] 不改 `bt_nodes/actions/mouse.py`，继续走 `context.execute_mouse_click()` 和 `context.execute_mouse_move()`。
- [ ] 不改 `bt_nodes/actions/keyboard.py`，继续走 `context.execute_key_press()`。
- [ ] OBS 模式下，节点区域和黑板坐标统一视为 OBS 输出帧坐标。

## 坐标规则

- [ ] `screen` + 本机输入：保留现有桌面/窗口坐标规则。
- [ ] `screen` + 后台输入：保留现有绑定窗口坐标规则。
- [ ] `obs_camera` + `ch9329`：节点坐标等于被控机画面坐标。
- [ ] `obs_camera` + 本机输入：截图坐标是 OBS 帧坐标，但本机输入无法直接保证命中被控机，界面应提示不推荐。
- [ ] `screen` + `ch9329`：只有当本机截图画面尺寸与被控机目标分辨率一致时坐标才可靠，界面应提示校准风险。
- [ ] OBS 输出有黑边时，优先在 OBS 中裁剪。
- [ ] 程序内部只处理 OBS 最终输出帧，不再绑定被控机窗口句柄。

## 验收检查

- [ ] 默认配置启动时截图仍来自本机屏幕，输入仍为 `pyautogui`。
- [ ] `capture.source = "obs_camera"` 时，行为树截图、区域截图、预览截图不再走直接 `ImageGrab.grab()`。
- [ ] 绑定窗口存在时，OBS 模式仍忽略窗口句柄；screen 模式仍保留原窗口截图行为。
- [ ] `ch9329` 连接失败时不会自动改用本机输入。
- [ ] `obs_camera` + `ch9329` 下，点击、移动、滚轮位置都不做窗口坐标转换。
- [ ] 上游同步后只需要重点检查接线文件和新增适配层。

## 参考资料

- [ ] `二次开发资料/screen_monitor4/screen_monitor.py`：参考 OBS 摄像头读取。
- [ ] `二次开发资料/kaibo/OutPut/ch9329.py`：参考 CH9329 串口 HID 封装。
- [ ] `二次开发资料/docs/通信命令测试举例.txt`：参考键盘和鼠标协议。
- [ ] `二次开发资料/docs/鼠标相对移动说明.txt`：参考相对鼠标位移编码。
- [ ] `二次开发资料/docs/按键编码.txt`：参考按键编码。
- [ ] `二次开发资料/docs/全键盘码表.txt`：参考键盘码表。
