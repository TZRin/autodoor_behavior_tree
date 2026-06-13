"""
kaibo_core.py — 主协调器 (Kaibo/Manager)

复刻自竞品 kaibo.exe 的核心协调类。
负责整合所有子系统：通信、决策、脚本、HID、GUI、警报。
增强版：支持详细日志、screen_monitor 进程管理。
"""

import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from alert_service import AlertService
from audio_player import AudioPlayer
from decision_engine import DecisionEngine
from gui_panel import GuiPanel
from process_manager import ProcessManager
from script_scheduler import ScriptScheduler
from state_machine import StateMachine
from base.shared_memory import SharedMemoryBuffer

from OutPut.ch9329 import CH9329, find_ch340_port, list_all_com_ports
from OutPut.ch9329_keymap import CH9329KeyMap
from OutPut.jio import Jio


class KaiboCore:
    """Kaibo 主协调器 — 整合所有子系统的中央控制器。"""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.running = False
        self.paused = False

        # 状态机
        self.state_machine = StateMachine()

        # HID 控制
        self.ch9329 = CH9329()
        self.keymap = CH9329KeyMap(self.ch9329)
        self.jio = Jio(self.ch9329)

        # 共享内存读取器（连接 screen_monitor4）
        self._shared_memory_reader = SharedMemoryBuffer()
        self._first_frame_received = False

        # rune_client / lie_client 暂未实现，先保留占位但不初始化、不连接。
        self.rune_client = None
        self.lie_client = None

        # 决策与编排
        self.decision_engine = DecisionEngine(self.state_machine)
        self.decision_engine.mobbing_enabled = False  # 默认关闭刷怪脚本，由用户手动控制
        script_dir = config.get("script_dir", "../config/default_jio")
        self.script_scheduler = ScriptScheduler(self.jio, script_dir)

        # 服务
        self.alert_service = AlertService(
            enabled=config.get("miaotx", False),
            api_url=config.get("miaotx_url", "")
        )
        self.audio_player = AudioPlayer()
        self.process_manager = ProcessManager()
        self.last_init_error = ""
        self.user_cancelled = False

        # GUI
        self.gui = GuiPanel(self.state_machine, title="开波主控面板")
        self.gui.on("close", self.stop)
        self.gui.on("start_screen_monitor", self.start_screen_monitor)
        self.gui.on("open_scene_editor", self.open_scene_editor)
        self.gui.on("relocate_game_window", self.relocate_game_window)
        self.gui.on("detect_minimap", self.detect_minimap)
        self.gui.on("refresh_scene_list", self.refresh_scene_list)
        self.gui.on("reload_scenes", self.reload_scenes)
        self.gui.on("refresh_shared_memory", self.refresh_shared_memory)
        self.gui.on("connect_serial", self._on_connect_serial)

        # 内部状态
        self._last_monitor_data: Dict[str, Any] = {}
        self._main_loop_interval = config.get("game_real_time_sleep", 0.5)
        self._first_frame_received = False
        self._last_apple_log_time: float = 0.0
        self._screen_monitor_session_id: Optional[str] = None
        self._available_ports: List[Dict[str, str]] = []
        self._connected_port: Optional[str] = None

        # 控制通道（kaibo -> screen_monitor4）
        self._control_shm = SharedMemoryBuffer(name="afk_coding_control")
        self._control_shm.create()

    def _log(self, message: str, source: str = "主控"):
        """统一日志输出。GUI 建立后只写 GUI，避免 cmd 刷日志。"""
        formatted = f"[{source}] {message}"
        if self.gui:
            self.gui.log(formatted)

    def _verify_ch9329_port(self, port: str) -> bool:
        """打开指定串口。打开成功即认为 CH9329 可用。

        Args:
            port: COM 端口号（如 COM3）

        Returns:
            True: 串口打开成功
            False: 串口打开失败
        """
        try:
            self.ch9329.connect(port)
            self._log(f"串口已打开: {port}", source="CH9329")

            # 保存到配置，下次自动使用
            self.config["ch9329_port"] = port
            self._connected_port = port
            self.gui.set_serial_port(port)
            return True

        except Exception as e:
            self.last_init_error = f"CH9329 连接失败: {e}"
            self._log(self.last_init_error, source="CH9329")
            self._connected_port = None
            if self.gui:
                self.gui.set_serial_port(None)
            return False

    def _refresh_serial_ports(self):
        """枚举系统串口并刷新到 GUI 列表。"""
        try:
            ports = list_all_com_ports()
        except Exception as e:
            self._log(f"枚举串口失败: {e}", source="CH9329")
            ports = []
        self._available_ports = ports
        self.gui.set_serial_ports(ports, connected_port=self._connected_port)
        self._log(f"发现 {len(ports)} 个串口", source="CH9329")

    def _on_connect_serial(self, port: str):
        """用户点击「连接键鼠线」后的回调。"""
        if not port:
            return
        self.gui.set_connect_button_state(False)
        self._log(f"用户请求连接串口: {port}", source="CH9329")
        if self._verify_ch9329_port(port):
            self._log(f"串口连接成功: {port}", source="CH9329")
            self._refresh_serial_ports()
            self.gui.set_serial_connected(True)
        else:
            error_msg = self.last_init_error or "未知错误"
            self._log(f"串口连接失败: {error_msg}", source="CH9329")
            self.gui.show_error_dialog("串口打开失败", error_msg)
            self._refresh_serial_ports()
            self.gui.set_connect_button_state(True)

    def initialize(self) -> bool:
        """初始化所有子系统。GUI 优先显示，串口由用户在 GUI 内选择。"""
        # 1. 设置分辨率
        res_x = self.config.get("resolution_x", self.config.get("master_resolution_x", 1920))
        res_y = self.config.get("resolution_y", self.config.get("master_resolution_y", 1080))
        self.keymap.set_master_resolution(res_x, res_y)
        self._log(f"设置被控机分辨率: {res_x}x{res_y}", source="主控")

        # 2. 构建 GUI
        try:
            self.gui.build()
        except Exception as e:
            self.last_init_error = f"GUI 启动失败: {e}"
            return False
        print("GUI 启动成功")
        self._log("GUI 启动成功", source="主控")

        # 3. 刷新串口列表（用户未选择前全部显示为未连接）
        self._refresh_serial_ports()

        # 若配置中已有端口，尝试自动连接；失败时仅记录错误，不阻塞 GUI
        saved_port = self.config.get("ch9329_port", "")
        if saved_port:
            self._log(f"配置指定端口: {saved_port}，尝试自动连接...", source="CH9329")
            if self._verify_ch9329_port(saved_port):
                self.gui.set_serial_connected(True)
            else:
                self._log(f"配置端口自动连接失败: {self.last_init_error}", source="CH9329")
                self.gui.set_serial_port(None)

        # 4. 连接共享内存（screen_monitor4 状态通道）
        self._log("正在连接 screen_monitor4 共享内存...", source="画面监控")
        if self._shared_memory_reader.connect():
            self._log("共享内存已连接", source="画面监控")
            self.gui.set_connection_status("shm", True)
        else:
            self._log("共享内存未就绪（等待 screen_monitor4 启动）", source="画面监控")
            self.gui.set_connection_status("shm", False)

        # rune_client / lie_client 暂未实现：不启动连接，不注册回调。

        # 5. 检查 screen_monitor 进程状态
        self._check_screen_monitor_status()
        self.refresh_shared_memory()

        return True

    def start_screen_monitor(self):
        """启动 screen_monitor4 进程。"""
        self._log("用户请求启动 Screen Monitor", source="被控机监视器")

        game_area = self.gui.get_selected_game_area()
        if not game_area:
            self.gui.show_error_dialog("未选择游戏区域", "请先在控制面板选择游戏区域。")
            self._log("未选择游戏区域，取消启动", source="被控机监视器")
            return

        if self.process_manager.is_running("screen_monitor4") and self._screen_monitor_session_id:
            self._log(
                f"被控机监视器已在运行，session_id={self._screen_monitor_session_id}",
                source="被控机监视器",
            )
            self.gui.set_screen_monitor_status(True, self._screen_monitor_session_id)
            if not self._bring_screen_monitor_to_front():
                self.gui.show_error_dialog(
                    "窗口拉起失败",
                    "无法将被控机监视器窗口置前，请检查窗口是否被关闭。"
                )
            return

        # 计算 screen_monitor4 路径（与 kaibo 同级目录）
        kaibo_dir = Path(__file__).parent
        sm_dir = kaibo_dir.parent / "screen_monitor4"
        sm_main = sm_dir / "main.py"

        if not sm_main.exists():
            self._log(f"screen_monitor4 主程序未找到: {sm_main}", source="被控机监视器")
            return

        # 计算配置目录路径
        config_dir = kaibo_dir.parent / "config"
        base_dir = kaibo_dir.parent
        session_id = self._generate_session_id()
        area_arg = f"{game_area['w']}x{game_area['h']}"

        self._log(f"正在启动 screen_monitor4...", source="被控机监视器")
        self._log(f"  session_id: {session_id}", source="被控机监视器")
        self._log(f"  工作目录: {base_dir}", source="被控机监视器")
        self._log(f"  配置目录: {config_dir}", source="被控机监视器")
        self._log(f"  游戏区域: {area_arg}", source="被控机监视器")

        try:
            args = [
                "-m",
                "screen_monitor4.main",
                "--config-dir",
                "config",
                "--session-id",
                session_id,
                "--game-area",
                area_arg,
            ]
            self._log(
                f"执行命令: {sys.executable} {' '.join(args)}",
                source="被控机监视器",
            )
            started = self.process_manager.start(
                "screen_monitor4",
                sys.executable,
                *args,
                cwd=str(base_dir),
                creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
            )
            if not started:
                self.gui.set_screen_monitor_status(False)
                self._log("被控机监视器启动失败", source="被控机监视器")
                return

            self._screen_monitor_session_id = session_id
            self._log(f"被控机监视器启动成功", source="被控机监视器")
            self.gui.set_screen_monitor_status(True, session_id)
            self.relocate_game_window(silent=True)
            self.refresh_scene_list()
        except Exception as e:
            self._screen_monitor_session_id = None
            self.gui.set_screen_monitor_status(False)
            self._log(f"被控机监视器启动失败: {e}", source="被控机监视器")

    def _check_screen_monitor_status(self):
        """检查本次 kaibo 启动的 screen_monitor4 会话状态。"""
        self._log("正在检查 screen_monitor4 进程状态...", source="被控机监视器")

        if self.process_manager.is_running("screen_monitor4") and self._screen_monitor_session_id:
            self._log("screen_monitor4 进程已就绪", source="被控机监视器")
            self.gui.set_screen_monitor_status(True, self._screen_monitor_session_id)
        else:
            self._log("screen_monitor4 未启动", source="被控机监视器")
            self.gui.set_screen_monitor_status(False)

    def _bring_screen_monitor_to_front(self) -> bool:
        """将被控机监视器窗口置前（如果存在）。

        Returns:
            True: 成功置前
            False: 窗口未找到或置前失败
        """
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.WinDLL("user32", use_last_error=True)

            # 查找 OpenCV 窗口（标题为 "screen_monitor4"）
            hwnd = user32.FindWindowW(None, "screen_monitor4")
            if not hwnd:
                return False

            # 如果窗口最小化，先恢复
            SW_RESTORE = 9
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, SW_RESTORE)

            # 置前
            SW_SHOW = 5
            user32.ShowWindow(hwnd, SW_SHOW)

            # 设置前台窗口
            foreground_hwnd = user32.GetForegroundWindow()
            current_thread = ctypes.windll.kernel32.GetCurrentThreadId()
            foreground_thread = user32.GetWindowThreadProcessId(foreground_hwnd, None)

            if current_thread != foreground_thread:
                user32.AttachThreadInput(current_thread, foreground_thread, True)
                user32.SetForegroundWindow(hwnd)
                user32.AttachThreadInput(current_thread, foreground_thread, False)
            else:
                user32.SetForegroundWindow(hwnd)

            return True
        except Exception as e:
            self._log(f"置前窗口失败: {e}", source="被控机监视器")
            return False

    def _generate_session_id(self) -> str:
        """生成便于人工查看的会话 ID。"""
        return datetime.now().strftime("%Y%m%d_%H%M%S")

    def open_scene_editor(self):
        """打开场景编辑器。"""
        if self.process_manager.is_running("scene_editor"):
            self._log("场景编辑器已在运行", source="场景编辑器")
            return

        base_dir = Path(__file__).parent.parent
        editor_main = base_dir / "scene_editor" / "main.py"
        if not editor_main.exists():
            self._log(f"场景编辑器主程序未找到: {editor_main}", source="场景编辑器")
            return

        started = self.process_manager.start(
            "scene_editor",
            sys.executable,
            "-m",
            "scene_editor.main",
            cwd=str(base_dir),
        )
        if started:
            self._log("场景编辑器已启动", source="场景编辑器")
        else:
            self._log("场景编辑器启动失败", source="场景编辑器")

    def refresh_scene_list(self):
        """读取场景编辑器中的场景列表。"""
        kaibo_dir = Path(__file__).parent
        scene_list_path = kaibo_dir.parent / "scene_editor" / "scene_list.json"

        if not scene_list_path.exists():
            self.gui.set_scene_list([])
            self._log("场景列表文件不存在，请先在场景编辑器中创建场景", source="场景监控")
            return

        try:
            with scene_list_path.open("r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            self.gui.set_scene_list([])
            self._log(f"读取场景列表失败: {e}", source="场景监控")
            return

        scenes = self._extract_scenes(data)
        self.gui.set_scene_list(scenes)
        self._log(f"已刷新场景列表: {len(scenes)} 个场景", source="场景监控")

    def _extract_scenes(self, data: Any) -> List[Any]:
        if isinstance(data, list):
            return data
        if not isinstance(data, dict):
            return []
        scenes = data.get("scenes")
        if isinstance(scenes, list):
            return scenes
        scene_list = data.get("scene_list")
        if isinstance(scene_list, list):
            return scene_list
        return []

    def reload_scenes(self):
        """重新加载已勾选的场景到 screen_monitor4。"""
        if not self._screen_monitor_session_id:
            self.gui.show_error_dialog("未开启监视器", "请先启动被控机监视器后再操作。")
            self._log("重新加载场景失败：监视器未启动", source="场景监控")
            return

        # 先刷新 GUI 列表，显示最新场景数据
        self.refresh_scene_list()

        # 读取场景列表文件
        kaibo_dir = Path(__file__).parent
        scene_list_path = kaibo_dir.parent / "scene_editor" / "scene_list.json"

        if not scene_list_path.exists():
            self.gui.show_error_dialog("无场景数据", "场景列表文件不存在，请先在场景编辑器中创建场景。")
            return

        try:
            with scene_list_path.open("r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            self.gui.show_error_dialog("读取失败", f"读取场景列表失败: {e}")
            return

        all_scenes = self._extract_scenes(data)

        # 直接过滤已启用的场景
        enabled_scenes = [
            scene for scene in all_scenes
            if isinstance(scene, dict) and scene.get("enabled", False)
        ]

        # 通过控制通道发送
        try:
            if not self._control_shm.is_connected():
                self._control_shm.connect()
            if self._control_shm.is_connected():
                self._control_shm.write_json({
                    "command": "reload_scenes",
                    "scenes": enabled_scenes,
                })
                self._log(f"已发送场景重载指令，{len(enabled_scenes)} 个场景", source="场景监控")
            else:
                self._log("控制通道未连接，无法发送重载指令", source="场景监控")
        except Exception as e:
            self._log(f"发送重载指令失败: {e}", source="场景监控")

    def relocate_game_window(self, silent: bool = False):
        """触发 screen_monitor4 重新识别游戏窗口位置。"""
        if not self._screen_monitor_session_id:
            if not silent:
                self.gui.show_error_dialog("未开启监视器", "请先启动被控机监视器后再操作。")
            self._log("重新定位游戏窗口失败：监视器未启动", source="游戏窗口")
            return

        try:
            if not self._control_shm.is_connected():
                self._control_shm.connect()
            if self._control_shm.is_connected():
                self._control_shm.write_json({"command": "relocate_game_window"})
                self._log("已发送游戏窗口重新定位指令", source="游戏窗口")
            else:
                self._log("控制通道未连接，无法发送游戏窗口重新定位指令", source="游戏窗口")
        except Exception as e:
            self._log(f"发送游戏窗口重新定位指令失败: {e}", source="游戏窗口")

    def detect_minimap(self, silent: bool = False):
        """触发 screen_monitor4 手动识别小地图边界。"""
        if not self._screen_monitor_session_id:
            if not silent:
                self.gui.show_error_dialog("未开启监视器", "请先启动被控机监视器后再操作。")
            self._log("识别小地图失败：监视器未启动", source="小地图")
            return

        try:
            if not self._control_shm.is_connected():
                self._control_shm.connect()
            if self._control_shm.is_connected():
                self._control_shm.write_json({"command": "detect_minimap"})
                self._log("已发送小地图识别指令", source="小地图")
            else:
                self._log("控制通道未连接，无法发送小地图识别指令", source="小地图")
        except Exception as e:
            self._log(f"发送小地图识别指令失败: {e}", source="小地图")

    def refresh_shared_memory(self):
        """读取共享内存并刷新 GUI 表格。"""
        data: Dict[str, Any] = {}

        if self._shared_memory_reader:
            try:
                if not self._shared_memory_reader.is_connected():
                    self._shared_memory_reader.connect()
                if self._shared_memory_reader.is_connected():
                    raw_data = self._shared_memory_reader.read_json()
                    if isinstance(raw_data, dict):
                        data = raw_data
                        self._last_monitor_data = raw_data
            except Exception as e:
                self._log(f"刷新共享内存失败: {e}", source="共享内存")

        self.gui.set_shared_memory_data(data)
        scene_count = 0
        if isinstance(data, dict):
            scenes = data.get("scenes")
            if isinstance(scenes, list):
                scene_count = len(scenes)
        self._log(f"刷新共享内存，已读取到 {scene_count} 个场景结果。", source="共享内存")

    def start(self):
        """启动主循环。"""
        if self.running:
            return
        self.running = True
        self.paused = False
        self._log("Kaibo 主循环启动", source="主控")

        # 暂不执行刷怪脚本
        self._log("刷怪脚本执行已禁用（等待用户手动触发）", source="主控")

        try:
            while self.running:
                if not self.paused:
                    self._main_loop()
                time.sleep(self._main_loop_interval)
        except KeyboardInterrupt:
            self._log("收到 KeyboardInterrupt，正在停止...", source="主控")
        except Exception as e:
            self._log(f"主循环异常: {e}", source="主控")
        finally:
            self.stop()

    def stop(self):
        """停止所有子系统。即使已经停止，也执行完整清理（确保串口等资源被释放）。"""
        was_running = self.running
        self.running = False

        if was_running:
            self._log("Kaibo 正在停止...", source="主控")

        self._log("正在关闭共享内存读取器...", source="画面监控")
        try:
            if self._shared_memory_reader:
                self._shared_memory_reader.close()
        except Exception as e:
            self._log(f"关闭共享内存时出错: {e}", source="画面监控")

        # rune_client / lie_client 暂未实现，未初始化也无需关闭。

        self._log("正在停止脚本播放...", source="脚本")
        try:
            self.jio.stop()
            self.script_scheduler.stop()
        except Exception as e:
            self._log(f"停止脚本时出错: {e}", source="脚本")

        self._log("正在停止所有子进程...", source="主控")
        try:
            self.process_manager.stop_all()
        except Exception as e:
            self._log(f"停止子进程时出错: {e}", source="主控")

        self._log("正在断开 CH9329...", source="CH9329")
        try:
            self.ch9329.disconnect()
            self._log("CH9329 已断开", source="CH9329")
        except Exception as e:
            self._log(f"断开 CH9329 时出错: {e}", source="CH9329")

        self._log("Kaibo 已停止", source="主控")

    def toggle_pause(self):
        """暂停/恢复。"""
        self.paused = not self.paused
        status = "暂停" if self.paused else "恢复"
        self._log(f"Kaibo {status}", source="主控")

    def emergency_stop(self):
        """紧急停止 — 立即停止所有动作。调用完整的 stop() 确保所有资源被释放。"""
        self._log("紧急停止！立即停止所有动作", source="主控")
        self.stop()

    def _main_loop(self):
        """主循环 — 决策 + 执行 + 苹果坐标监测。"""
        # 从共享内存读取最新 monitor 数据
        monitor_data = None
        if self._shared_memory_reader and self._shared_memory_reader.is_connected():
            monitor_data = self._shared_memory_reader.read_json()

        if monitor_data:
            self._last_monitor_data = monitor_data

            # 首次数据检测
            if not self._first_frame_received:
                self._first_frame_received = True
                self._on_monitor_data(monitor_data)

        # 决策
        actions = self.decision_engine.decide(self._last_monitor_data)

        # 执行动作
        for action in actions:
            self._execute_action(action)

    def _execute_action(self, action: Dict[str, Any]):
        """执行单个动作。"""
        action_type = action.get("action", "")
        try:
            if action_type == "key":
                key = action.get("key", "")
                duration = action.get("duration", 0.05)
                self._log(f"发送按键: {key} ({duration}s)", source="脚本")
                self.keymap.send_key_name(key, duration)
            elif action_type == "script":
                script_name = action.get("name", "")
                self._log(f"执行脚本: {script_name}", source="脚本")
                script_path = Path(self.script_scheduler.script_dir) / script_name
                if self.jio.load(str(script_path)):
                    self.jio.play(blocking=False)
            elif action_type == "run_mobbing":
                if not self.script_scheduler.is_running:
                    self._log("执行刷怪脚本", source="脚本")
                    self.script_scheduler.run()
            elif action_type == "alert":
                alert_type = action.get("type", "")
                message = action.get("message", "")
                self._log(f"警报: [{alert_type}] {message}", source="警报")
                self._handle_alert(alert_type, message)
            elif action_type == "move_to_portal":
                pos = self._last_monitor_data.get("portal_position")
                if pos:
                    self._log(f"移动到传送门: ({pos['x']}, {pos['y']})", source="脚本")
                    self.keymap.mouse_move_to(pos["x"], pos["y"])
            elif action_type == "request_rune":
                self._log("请求符文检测", source="符文检测")
        except Exception as e:
            self._log(f"执行动作失败 [{action_type}]: {e}", source="主控")

    def _handle_alert(self, alert_type: str, message: str):
        """处理警报。"""
        # 播放音频
        wav_map = {
            "died": self.config.get("warining_wav_path", "../wav/warining.wav"),
            "lie_detector": self.config.get("warining_wav_path", "../wav/warining.wav"),
            "come_ppl": self.config.get("ding_dong_wav_path", "../wav/ding_dong.wav"),
            "white_room": self.config.get("warining_wav_path", "../wav/warining.wav"),
            "portal": self.config.get("portal_wav_path", "../wav/portal.wav"),
            "rune": self.config.get("ding_dong_wav_path", "../wav/ding_dong.wav"),
        }
        wav_path = wav_map.get(alert_type, "")
        if wav_path:
            self.audio_player.play(wav_path)

        # 发送远程警报
        if self.alert_service.enabled:
            alert_methods = {
                "died": self.alert_service.alert_died,
                "lie_detector": self.alert_service.alert_lie_detector,
                "come_ppl": self.alert_service.alert_come_ppl,
                "white_room": self.alert_service.alert_white_room,
                "portal": self.alert_service.alert_portal,
                "rune": self.alert_service.alert_rune,
            }
            method = alert_methods.get(alert_type)
            if method:
                method()

    def _on_monitor_data(self, data: Dict[str, Any]):
        """共享内存数据回调（首次获取画面信号时触发）。"""
        self.gui.set_connection_status("shm", True)

        # 首次获取场景结果时输出简要描述
        scenes = data.get("scenes", []) if isinstance(data, dict) else []
        scene_count = len(scenes) if isinstance(scenes, list) else 0
        matched_count = 0
        for scene in scenes:
            if not isinstance(scene, dict):
                continue
            for tmpl in scene.get("templates", []):
                if isinstance(tmpl, dict) and tmpl.get("matched"):
                    matched_count += 1

        self._log(
            f"首次获取画面信号成功，"
            f"场景数: {scene_count}，"
            f"匹配到的模板数: {matched_count}",
            source="画面监控"
        )

    def _on_lie_data(self, data: Dict[str, Any]):
        """测谎追踪数据回调。"""
        self.gui.set_connection_status("lie", True)

    def _on_mobbing_toggle(self):
        """刷怪脚本开关回调。"""
        enabled = self.gui.mobbing_enabled
        self.decision_engine.mobbing_enabled = enabled
        status = "开启" if enabled else "关闭"
        self._log(f"用户{status}刷怪脚本", source="主控")

    def run_gui(self):
        """运行 GUI（阻塞）。"""
        self.gui.run()
