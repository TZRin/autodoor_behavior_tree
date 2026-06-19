"""OBS-specific action nodes."""

from bt_nodes.actions.keyboard import KeyPressNode
from bt_nodes.actions.mouse import MouseClickNode, MouseMoveNode
from bt_nodes.actions.scroll import MouseScrollNode
from bt_utils.log_manager import LogManager


class OBSInputContextProxy:
    """Proxy input calls so OBS coordinates are passed without window conversion."""

    def __init__(self, context):
        self._context = context

    def __getattr__(self, name):
        return getattr(self._context, name)

    def _get_input_manager(self):
        from bt_utils.input_manager import InputControllerManager
        return InputControllerManager()

    def execute_key_press(self, key: str, action: str = "press", duration: int = 0) -> None:
        manager = self._get_input_manager()
        engine = manager.get_keyboard_engine()
        if engine:
            engine.key_press(key, action, duration)
        self._clear_screenshot_cache()

    def execute_mouse_click(self, button: str = "left", position: tuple = None,
                            action: str = "press", duration: int = 0,
                            x_float: int = 0, y_float: int = 0) -> None:
        if position and (x_float > 0 or y_float > 0):
            from bt_utils.helpers import get_random_value
            px = get_random_value(position[0], x_float, min_value=0)
            py = get_random_value(position[1], y_float, min_value=0)
            position = (px, py)
        position = self._to_obs_frame_position(position)

        manager = self._get_input_manager()
        engine = manager.get_mouse_engine()
        if engine:
            engine.mouse_click(button, position, action, duration)
        self._clear_screenshot_cache()

    def execute_mouse_move(self, position: tuple, relative: bool = False,
                           x_float: int = 0, y_float: int = 0) -> None:
        if position and (x_float > 0 or y_float > 0):
            from bt_utils.helpers import get_random_value
            px = get_random_value(position[0], x_float, min_value=0)
            py = get_random_value(position[1], y_float, min_value=0)
            position = (px, py)
        if not relative:
            position = self._to_obs_frame_position(position)

        manager = self._get_input_manager()
        engine = manager.get_mouse_engine()
        if engine:
            engine.mouse_move(position, relative)
        self._clear_screenshot_cache()

    def execute_mouse_scroll(self, amount: int, position: tuple = None) -> None:
        position = self._to_obs_frame_position(position)
        manager = self._get_input_manager()
        engine = manager.get_mouse_engine()
        if engine:
            engine.mouse_scroll(amount, position)
        self._clear_screenshot_cache()

    def _to_obs_frame_position(self, position: tuple = None) -> tuple:
        converter = getattr(self._context, "obs_to_frame_position", None)
        if position and callable(converter):
            return converter(position)
        return position

    def _clear_screenshot_cache(self) -> None:
        cache = getattr(self._context, "_screenshot_cache", None)
        if cache is not None:
            cache.clear()


class OBSActionMixin:
    """Run normal action logic with OBS coordinate semantics."""

    def _execute_action(self, context):
        LogManager.debug_print(f"[OBS_NODE_EXTENSION] {self.NODE_TYPE}: using OBS coordinate semantics")
        return super()._execute_action(OBSInputContextProxy(context))


class OBSKeyPressNode(OBSActionMixin, KeyPressNode):
    NODE_TYPE = "OBSKeyPressNode"

    def _execute_action(self, context):
        try:
            if self._abort_flag or not context.check_running():
                LogManager.instance().log_aborted(
                    node_type="OBS按键节点",
                    node_name=self.name
                )
                from bt_core.status import NodeStatus
                return NodeStatus.ABORTED

            key = self.config.get("key", "space")
            action = self.config.get("action", "press")
            duration = self.config.get_int("duration", 0)
            duration_random = self.config.get_int("duration_random", 0)
            serial_port = self.config.get("serial_port", "")
            baudrate = self.config.get_int("serial_baudrate", 0)
            command_config = self.config.get("ch9392_config_path", "")
            if command_config.startswith("./") and hasattr(context, "resolve_path"):
                command_config = context.resolve_path(command_config)

            if not serial_port:
                LogManager.instance().log_failure(
                    node_type="OBS按键节点",
                    node_name=self.name,
                    reason="未选择串口设备"
                )
                return self._failure_status()

            if not key:
                LogManager.instance().log_failure(
                    node_type="OBS按键节点",
                    node_name=self.name,
                    reason="未配置按键"
                )
                return self._failure_status()

            from bt_utils.ch9392_serial import CH9392SerialManager
            from bt_utils.helpers import get_random_duration

            sent = CH9392SerialManager().send_key(
                port=serial_port,
                key=key,
                action=action,
                duration_ms=get_random_duration(duration, duration_random),
                config_path=command_config,
                baudrate=baudrate,
            )
            if not sent:
                LogManager.instance().log_failure(
                    node_type="OBS按键节点",
                    node_name=self.name,
                    reason=f"打开串口失败，未发送指令: {serial_port}"
                )
                return self._failure_status()

            LogManager.instance().log_success(
                node_type="OBS按键节点",
                node_name=self.name,
                message=f"已通过 {serial_port} 发送 {key} {action}"
            )
            return self._success_status()
        except Exception as e:
            from bt_utils.exception_handler import log_exception
            log_exception(e, f"OBSKeyPressNode '{self.name}' 串口发送失败")
            LogManager.instance().log_failure(
                node_type="OBS按键节点",
                node_name=self.name,
                reason="串口指令发送异常，详情见终端日志"
            )
            return self._failure_status()

    @staticmethod
    def _success_status():
        from bt_core.status import NodeStatus
        return NodeStatus.SUCCESS

    @staticmethod
    def _failure_status():
        from bt_core.status import NodeStatus
        return NodeStatus.FAILURE


class OBSMouseClickNode(OBSActionMixin, MouseClickNode):
    NODE_TYPE = "OBSMouseClickNode"


class OBSMouseMoveNode(OBSActionMixin, MouseMoveNode):
    NODE_TYPE = "OBSMouseMoveNode"


class OBSMouseScrollNode(OBSActionMixin, MouseScrollNode):
    NODE_TYPE = "OBSMouseScrollNode"
