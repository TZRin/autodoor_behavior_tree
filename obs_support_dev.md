# OBS 专属节点支持 TODO

## 新策略边界

- [x] 放弃全局 `capture.source`、`ScreenService` 分流、`ExecutionContext` 坐标规则、设置页和 CH9329 输入改造。
- [x] 默认节点、默认截图、默认输入、绑定窗口语义全部保持原样。
- [x] OBS 支持只通过左侧节点树新增“OBS支持”分类暴露。
- [x] OBS 节点是现有节点的独立版本，不改变现有节点文件的行为。
- [x] OBS 节点配置直接携带 OBS 摄像头参数，项目语义变化只发生在使用 OBS 节点时。
- [x] `二次开发资料/screen_monitor4` 只参考摄像头读取，不接入共享内存、场景管理器或额外主程序。

## 第一波：OBS 节点最小闭环

- [ ] 新增 OBS 摄像头采集适配层，例如 `bt_utils/obs_camera_capture.py`。
- [ ] 适配层使用 `cv2.VideoCapture(camera_index)` 读取 OBS Virtual Camera。
- [ ] 支持摄像头索引、宽、高、FPS、裁剪区域参数。
- [ ] 支持 `capture(region=None)`，`region` 使用 OBS 输出帧坐标。
- [ ] 读取失败返回 `None` 并记录可诊断日志，避免刷屏。
- [ ] 新增 OBS 条件节点公共基类或工具函数，统一从节点配置读取 OBS 参数并截图。
- [ ] 新增 `OBSImageConditionNode`，逻辑复用现有图片匹配能力，但截图来自 OBS。
- [ ] 新增 `OBSColorConditionNode`，逻辑复用现有颜色检测能力，但截图来自 OBS。
- [ ] 新增 `OBSOCRConditionNode`，逻辑复用现有 OCR 能力，但截图来自 OBS。
- [ ] 新增 `OBSNumberConditionNode`，逻辑复用现有数字识别能力，但截图来自 OBS。
- [ ] 新增 `OBSTextExtractNode`，逻辑复用现有文本提取能力，但截图来自 OBS。

## 第二波：左侧节点树与配置 UI

- [ ] 左侧当前节点树列表新增“OBS支持”分类。
- [ ] “OBS支持”分类下展示所有 OBS 版本节点。
- [ ] 节点显示名必须明确带 `OBS`，避免与原节点混淆。
- [ ] 属性面板为 OBS 节点提供 OBS 参数配置项：摄像头索引、宽、高、FPS、裁剪区域。
- [ ] OBS 节点的区域配置文案明确为 OBS 输出帧坐标，不再提示窗口/屏幕坐标语义。
- [ ] OBS 图片模板截图入口使用 OBS 摄像头截图，不走本机屏幕截图。
- [ ] 条件预览使用 OBS 节点自身截图逻辑，不修改普通节点预览。

## 第三波：OBS 动作节点

- [ ] 新增 `OBSMouseActionNode`，配置按 OBS/被控机画面坐标解释。
- [ ] 新增 `OBSKeyboardActionNode`，先复用现有输入执行链路。
- [ ] 若后续需要双机物理输入，再单独规划 CH9329，不与本次 OBS 节点最小闭环混合。
- [ ] OBS 动作节点不改变普通鼠标/键盘节点行为。

## 合并与冲突控制

- [ ] 新增代码优先放入 `bt_nodes/obs_support/` 和 `bt_utils/obs_camera_capture.py`。
- [ ] 对高频文件只做最小接线：节点注册、左侧节点树分类、属性 schema。
- [ ] 不修改 `bt_core/context.py`。
- [ ] 不修改 `bt_utils/screen_service.py`。
- [ ] 不修改 `bt_utils/screenshot.py`。
- [ ] 不修改 `config/settings_manager.py` 默认配置。
- [ ] 不修改 `bt_utils/input_manager.py` 和输入控制器。
- [ ] 不修改普通节点实现，必要时通过子类覆盖截图来源或配置 schema。
- [ ] 为二开改动建立固定标记注释：`# OBS_NODE_EXTENSION`。

## 验收检查

- [ ] 普通节点列表和普通节点行为保持不变。
- [ ] 左侧节点树出现“OBS支持”分类。
- [ ] OBS 分类下能创建 OBS 图片、颜色、OCR、数字、文本提取节点。
- [ ] OBS 节点配置里能设置摄像头索引、宽、高、FPS、裁剪区域。
- [ ] OBS 条件节点执行时截图来自 OBS Virtual Camera。
- [ ] OBS 节点区域坐标按 OBS 输出帧解释。
- [ ] 未使用 OBS 节点时不打开摄像头。

## 参考资料

- [ ] `二次开发资料/screen_monitor4/screen_monitor.py`：参考 OBS 摄像头读取方式。
- [ ] 现有 `bt_nodes/conditions/*.py`：复用条件判断逻辑。
- [ ] 现有 `bt_nodes/actions/*.py`：后续复用动作节点逻辑。
