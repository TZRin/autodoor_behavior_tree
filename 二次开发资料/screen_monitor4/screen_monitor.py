"""
画面监控主类 — ScreenMonitor

本模块为重构后的采集调度层，职责：
    1. 初始化摄像头，启动后台帧读取线程
    2. 维护场景管理器（SceneManager）
    3. 每帧调度场景匹配并写入共享内存
    4. 管理主显示窗口

旧的业务状态机、位置追踪、硬编码模板加载已全部移除。
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

import cv2
import numpy as np

from base.shared_memory import SharedMemoryBuffer

from .config_loader import ConfigLoader
from .scene_manager import SceneManager
from .display_manager import DisplayManager
from .minimap_detector import MinimapDetector
from .game_window_locator import GameWindowLocator


class ScreenMonitor:
    """画面监控引擎 — 采集、场景匹配、状态同步。"""

    # 共享内存名称（与 kaibo 共享）
    SHARED_MEMORY_NAME = "afk_coding_screen_monitor"

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.session_id = str(config.get("session_id") or "").strip()

        # 摄像头配置
        self.obs_video = config.get("obs_video", 0)
        self.cap_prop_frame_width = config.get("cap_prop_frame_width", 1920)
        self.cap_prop_frame_height = config.get("cap_prop_frame_height", 1080)
        self.game_area_rect = self._normalize_game_area_rect(config.get("game_area_rect"))
        self._game_area_base_rect = dict(self.game_area_rect) if self.game_area_rect else None
        self._game_area_locate_requested = bool(self.game_area_rect)
        self._last_game_window_match: Dict[str, Any] = {"matched": False}
        self._game_window_match_debug_window = bool(config.get("game_window_match_debug_window", True))
        self._minimap_detect_requested = bool(config.get("minimap_detect_on_start", False))

        # 时序控制
        self.all_frame_sleep = config.get("all_frame_sleep", 0.0)
        self.get_frame_min_interval = config.get("get_frame_min_interval", 0.033)

        # OpenCL
        self.opencl_umat_switch = config.get("opencl_umat_switch", True)
        if self.opencl_umat_switch and cv2.ocl.haveOpenCL():
            cv2.ocl.setUseOpenCL(True)

        # 摄像头
        self._cap: Optional[cv2.VideoCapture] = None
        self._cap_opened = False

        # 帧缓冲（线程安全）
        self._latest_frame: Optional[np.ndarray] = None
        self._frame_lock = threading.Lock()
        self._last_get_frame_time = 0.0

        # 运行标志
        self._running = False
        self._update_thread: Optional[threading.Thread] = None

        # 场景管理器
        base_dir = Path(__file__).resolve().parent.parent
        self._scene_manager = SceneManager(
            base_dir=base_dir,
            opencl_switch=self.opencl_umat_switch,
        )

        # 小地图检测器（手动触发边界识别，命中后持续更新玩家坐标）
        self._minimap_detector = MinimapDetector(
            base_dir=base_dir,
            config=config,
            opencl_switch=self.opencl_umat_switch,
        )
        self._game_window_locator = GameWindowLocator(
            base_dir=base_dir,
            config=config,
            opencl_switch=self.opencl_umat_switch,
        )

        # 显示管理器
        self._display_manager = DisplayManager(
            window_name="screen_monitor4",
            width=self.cap_prop_frame_width,
            height=self.cap_prop_frame_height,
        )
        self.show_window = config.get("show_window", True)

        # 共享内存写入器
        self._shared_memory = SharedMemoryBuffer(name=self.SHARED_MEMORY_NAME)

        # 控制通道（kaibo -> screen_monitor4）
        self._control_shm = SharedMemoryBuffer(name="afk_coding_control")

        # FPS / Cost time
        self._fps_time = time.time()
        self._fps = 0.0
        self._fps_frame_count = 0
        self._last_cost_time = 0.0

        # 调试
        self.show_debug = config.get("show_debug", False)

    # ---- lifecycle ----

    def start(self) -> bool:
        """启动监控：初始化摄像头、启动后台线程、创建共享内存、创建显示窗口。"""
        if not self._init_cap():
            return False

        self._running = True

        # 启动后台帧读取线程（daemon）
        self._update_thread = threading.Thread(
            target=self.update_last_frame,
            daemon=True,
            name="update_last_frame",
        )
        self._update_thread.start()

        # 创建共享内存
        if self._shared_memory.create():
            print(f"[ScreenMonitor] 共享内存已创建: {self.SHARED_MEMORY_NAME}")

        # 连接控制通道
        if self._control_shm.connect():
            print(f"[ScreenMonitor] 控制通道已连接: afk_coding_control")

        # 创建显示窗口
        if self.show_window:
            self._display_manager.create_main_window()

        print("[ScreenMonitor] 异步匹配引擎已就绪（按场景懒加载）")
        return True

    def stop(self):
        """停止监控。"""
        self._running = False
        if self._update_thread and self._update_thread.is_alive():
            self._update_thread.join(timeout=2.0)

        self._scene_manager.stop_all()

        if self._cap:
            self._cap.release()
            self._cap = None

        if self._shared_memory:
            self._shared_memory.close()

        if self._control_shm:
            self._control_shm.close()

        self._display_manager.destroy_all()

    def _init_cap(self) -> bool:
        """初始化 OpenCV VideoCapture。"""
        self._cap = cv2.VideoCapture(self.obs_video)
        if not self._cap.isOpened():
            print(f"[ScreenMonitor] 无法打开摄像头 {self.obs_video}")
            return False

        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.cap_prop_frame_width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.cap_prop_frame_height)
        self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        actual_w = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_h = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if actual_w != self.cap_prop_frame_width or actual_h != self.cap_prop_frame_height:
            print(
                f"[ScreenMonitor] 警告: 摄像头实际分辨率 {actual_w}x{actual_h} "
                f"与配置 {self.cap_prop_frame_width}x{self.cap_prop_frame_height} 不一致"
            )

        self._cap_opened = True
        return True

    # ---- background thread ----

    def update_last_frame(self):
        """后台 daemon 线程：持续读取摄像头帧。"""
        while self._running:
            t0 = time.time()

            if self._cap is None or not self._cap.isOpened():
                time.sleep(0.1)
                continue

            ret, frame = self._cap.read()
            if not ret or frame is None:
                time.sleep(0.01)
                continue

            # BGRA → BGR（竞品实际使用）
            if frame.ndim == 3 and frame.shape[2] == 4:
                frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)

            with self._frame_lock:
                self._latest_frame = frame.copy()
            self._last_get_frame_time = time.time()

            elapsed = time.time() - t0
            sleep_time = max(0, self.get_frame_min_interval - elapsed)
            if sleep_time > 0:
                time.sleep(sleep_time)

    def get_last_frame(self) -> Optional[np.ndarray]:
        """获取最新帧（线程安全）。"""
        with self._frame_lock:
            return self._latest_frame.copy() if self._latest_frame is not None else None

    # ---- main processing ----

    def process_frame(self) -> bool:
        """主处理流程：获取帧、执行场景匹配、写入共享内存、显示画面。"""
        t_start = time.time()

        frame = self.get_last_frame()
        if frame is None:
            return False

        # 1. 检查控制指令
        self._check_control_commands()

        # 2. 按需重新定位游戏窗口识别框
        self._locate_game_area_if_requested(frame)

        # 3. 小地图检测：仅按手动指令重新识别边界，命中后持续更新人物坐标
        minimap_force = self._minimap_detect_requested
        minimap_result = self._minimap_detector.detect(
            frame,
            force_locate=minimap_force,
            search_region=self.game_area_rect,
        )
        self._minimap_detect_requested = False
        if minimap_force:
            self._log_minimap_detect_result(minimap_result)

        # 4. 场景匹配调度
        scene_results = self._scene_manager.process(frame)

        # 5. 写入共享内存
        self._write_shared_memory(scene_results)

        # 6. 显示画面
        if self.show_window:
            display = self._prepare_display(frame, scene_results, minimap_result)
            self._display_manager.show_main(display)
            if self._game_window_match_debug_window:
                self._display_manager.show_game_window_match(self._last_game_window_match)
            self._display_manager.show_minimap(
                minimap_result,
                scale=self._minimap_detector.window_scale,
            )

            if cv2.waitKey(1) & 0xFF == 27:  # ESC 退出
                self._running = False
                print("[ScreenMonitor] ESC pressed, exiting...")

            if not self._display_manager.is_main_visible():
                self._running = False
                print("[ScreenMonitor] Window closed, exiting...")

        # 7. 耗时统计
        t_end = time.time()
        self._last_cost_time = t_end - t_start
        if self.show_debug:
            print(f"[ScreenMonitor] 处理图片用时 {self._last_cost_time:.3f}s")

        return True

    def load_scenes_from_data(self, scenes_data: list):
        """外部接口：从内存数据加载场景列表。"""
        self._scene_manager.load_scenes_from_data(scenes_data)

    # ---- shared memory ----

    def _check_control_commands(self):
        """检查控制通道指令。"""
        if not self._control_shm or not self._control_shm.is_connected():
            return

        data = self._control_shm.read_json()
        if not isinstance(data, dict):
            return

        command = data.get("command")
        if not command:
            return

        if command == "reload_scenes":
            scenes = data.get("scenes", [])
            if isinstance(scenes, list):
                self._scene_manager.load_scenes_from_data(scenes)
                print(f"[ScreenMonitor] 控制指令: 重新加载 {len(scenes)} 个场景")
        elif command == "relocate_game_window":
            self._game_area_locate_requested = True
            print("[ScreenMonitor] 控制指令: 重新定位游戏窗口")
        elif command == "detect_minimap":
            self._minimap_detect_requested = True
            print("[ScreenMonitor] 控制指令: 手动识别小地图")

        # 清空控制通道，避免重复执行
        self._control_shm.write_json({})

    def _write_shared_memory(self, scene_results: list):
        """将场景匹配结果写入共享内存。"""
        if not self._shared_memory.is_connected():
            return

        payload = {
            "type": "scene_results",
            "session_id": self.session_id or None,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "game_area": self.game_area_rect,
            "game_window_match": self._get_shared_game_window_match(),
            "mouse_position": self._display_manager.get_mouse_position(),
            "minimap": self._minimap_detector.get_shared_result(),
            "scenes": scene_results,
        }
        self._shared_memory.write_json(payload)

    # ---- display ----

    def _prepare_display(
        self,
        frame: np.ndarray,
        scene_results: list,
        minimap_result: dict,
    ) -> np.ndarray:
        """准备显示画面：叠加 FPS、Cost time、场景匹配框。"""
        self._update_fps()
        display = frame.copy()

        # 叠加 Cost time（右上角）
        cost_text = f"Cost: {self._last_cost_time:.3f}s"
        cv2.putText(display, cost_text, (display.shape[1] - 220, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

        # 叠加 FPS
        fps_text = f"FPS: {self._fps:.1f}"
        cv2.putText(display, fps_text, (display.shape[1] - 220, 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

        # 叠加主窗口鼠标实时坐标
        mouse_position = self._display_manager.get_mouse_position()
        mouse_text = f"Mouse: ({mouse_position['x']}, {mouse_position['y']})"
        cv2.putText(display, mouse_text, (10, display.shape[0] - 35),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

        # 绘制开波主控选择的游戏矩形区域
        if self.game_area_rect:
            gx = int(self.game_area_rect.get("x", 0))
            gy = int(self.game_area_rect.get("y", 0))
            gw = int(self.game_area_rect.get("w", 0))
            gh = int(self.game_area_rect.get("h", 0))
            if gw > 0 and gh > 0:
                x2 = min(display.shape[1] - 1, gx + gw)
                y2 = min(display.shape[0] - 1, gy + gh)
                cv2.rectangle(display, (gx, gy), (x2, y2), (0, 255, 0), 2)
                cv2.putText(display, f"GameArea {gw}x{gh}", (gx + 8, gy + 24),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

        # 绘制导航栏模板匹配候选结果；未达阈值也显示，方便调试比例和阈值。
        best_rect = self._last_game_window_match.get("best_rect")
        if best_rect:
            bx = int(best_rect.get("x", 0))
            by = int(best_rect.get("y", 0))
            bw = int(best_rect.get("w", 0))
            bh = int(best_rect.get("h", 0))
            if bw > 0 and bh > 0:
                matched = bool(self._last_game_window_match.get("matched", False))
                color = (0, 255, 0) if matched else (0, 165, 255)
                confidence = float(self._last_game_window_match.get("confidence", 0.0))
                threshold = float(self._last_game_window_match.get("threshold", 0.0))
                cv2.rectangle(display, (bx, by), (bx + bw, by + bh), color, 2)
                cv2.putText(
                    display,
                    f"mac_msworld {confidence:.4f}/{threshold:.2f}",
                    (bx, max(20, by - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    color,
                    2,
                )

        # 叠加小地图检测框与人物坐标
        if minimap_result.get("matched") and minimap_result.get("rect"):
            rect = minimap_result["rect"]
            mx, my, mw, mh = rect["x"], rect["y"], rect["w"], rect["h"]
            cv2.rectangle(display, (mx, my), (mx + mw, my + mh), (0, 255, 255), 2)
            player_position = minimap_result.get("player_position")
            if player_position:
                px = mx + int(player_position.get("x", 0))
                py = my + int(player_position.get("y", 0))
                cv2.circle(display, (px, py), 5, (0, 0, 255), 2)
                cv2.putText(
                    display,
                    f"MINI_map ({player_position.get('x', 0)}, {player_position.get('y', 0)})",
                    (mx, max(18, my - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (0, 255, 255),
                    1,
                )
            else:
                cv2.putText(display, "MINI_map", (mx, max(18, my - 8)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)

        # 叠加场景匹配框
        for scene in scene_results:
            roi = scene.get("roi", {})
            x, y, w, h = roi.get("x", 0), roi.get("y", 0), roi.get("w", 0), roi.get("h", 0)
            if w > 0 and h > 0:
                cv2.rectangle(display, (x, y), (x + w, y + h), (255, 255, 0), 2)
                label = f"[{scene.get('scene_name', '?')}]"
                cv2.putText(display, label, (x, y - 8),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 1)

            for tmpl in scene.get("templates", []):
                if not tmpl.get("matched"):
                    continue
                cx, cy = tmpl.get("x", 0), tmpl.get("y", 0)
                tw = int(tmpl.get("width", 0) * tmpl.get("scale", 1.0))
                th = int(tmpl.get("height", 0) * tmpl.get("scale", 1.0))
                if cx and cy and tw > 0 and th > 0:
                    x1_rect = cx - tw // 2
                    y1_rect = cy - th // 2
                    x2_rect = cx + tw // 2
                    y2_rect = cy + th // 2
                    cv2.rectangle(display, (x1_rect, y1_rect), (x2_rect, y2_rect), (0, 0, 255), 2)
                    conf = tmpl.get("confidence", 0.0)
                    cv2.putText(display, f"{conf:.2f}", (x1_rect, y1_rect - 5),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)

        cv2.putText(display, "ESC to exit", (10, display.shape[0] - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (128, 128, 128), 1)

        return display

    def _update_fps(self):
        now = time.time()
        self._fps_frame_count += 1
        elapsed = now - self._fps_time
        if elapsed >= 1.0:
            self._fps = self._fps_frame_count / elapsed
            self._fps_frame_count = 0
            self._fps_time = now

    def _log_minimap_detect_result(self, minimap_result: Dict[str, Any]):
        if minimap_result.get("matched"):
            rect = minimap_result.get("rect") or {}
            player = minimap_result.get("player_position")
            print(
                "[ScreenMonitor] 小地图已识别: "
                f"{rect.get('x')},{rect.get('y')} "
                f"{rect.get('w')}x{rect.get('h')} "
                f"player={player} "
                f"method={minimap_result.get('method')}"
            )
            return
        print(
            "[ScreenMonitor] 小地图识别失败: "
            f"reason={minimap_result.get('reason', '未知原因')} "
            f"search_region={self.game_area_rect}"
        )

    def _get_shared_game_window_match(self) -> Dict[str, Any]:
        """返回可 JSON 序列化的游戏窗口定位结果。"""
        return {
            key: value
            for key, value in self._last_game_window_match.items()
            if key != "debug"
        }

    def _locate_game_area_if_requested(self, frame: np.ndarray):
        if not self._game_area_locate_requested:
            return
        self._game_area_locate_requested = False
        match = self._game_window_locator.locate(frame, self._game_area_base_rect)
        self._last_game_window_match = match
        if not match.get("matched"):
            confidence = float(match.get("confidence", 0.0))
            threshold = float(match.get("threshold", 0.0))
            best_rect = match.get("best_rect")
            reason = match.get("reason", "分数低于阈值")
            color_detail = match.get("color_detail")
            print(
                "[ScreenMonitor] 未识别到游戏窗口导航栏: "
                f"confidence={confidence:.4f}, threshold={threshold:.4f}, "
                f"best_rect={best_rect}, detail={color_detail}, reason={reason}"
            )
            return
        self.game_area_rect = match["rect"]
        print(
            "[ScreenMonitor] 游戏窗口已定位: "
            f"{self.game_area_rect['x']},{self.game_area_rect['y']} "
            f"{self.game_area_rect['w']}x{self.game_area_rect['h']} "
            f"confidence={match['confidence']:.4f} scale={match.get('scale')}"
        )

    @staticmethod
    def _normalize_game_area_rect(value: Any) -> Optional[Dict[str, int]]:
        if not isinstance(value, dict):
            return None
        try:
            x = int(value.get("x", 0))
            y = int(value.get("y", 0))
            w = int(value.get("w", 0))
            h = int(value.get("h", 0))
        except (TypeError, ValueError):
            return None
        if w <= 0 or h <= 0:
            return None
        return {"x": x, "y": y, "w": w, "h": h}
