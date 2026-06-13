"""
display_manager.py — 显示管理器

职责：
    - 管理主监视器窗口
    - 管理场景独立窗口的创建/销毁
"""

from __future__ import annotations

import cv2
import numpy as np


class DisplayManager:
    """OpenCV 窗口管理器。"""

    def __init__(self, window_name: str, width: int, height: int):
        self._window_name = window_name
        self._width = width
        self._height = height
        self._main_created = False
        self._minimap_window_name = "MINI_map"
        self._minimap_created = False
        self._game_window_debug_name = "GAME_WINDOW_match"
        self._game_window_debug_created = False
        self._mouse_x = 0
        self._mouse_y = 0
        self._mouse_inside = False

    def create_main_window(self):
        """创建主监视器窗口。"""
        if self._main_created:
            return
        try:
            cv2.namedWindow(self._window_name, cv2.WINDOW_AUTOSIZE | cv2.WINDOW_GUI_EXPANDED)
            cv2.setMouseCallback(self._window_name, self._on_mouse_event)
            self._main_created = True
            print(f"[DisplayManager] 显示窗口已创建: {self._width}x{self._height}")
        except Exception as e:
            print(f"[DisplayManager] 窗口创建失败: {e}")

    def show_main(self, frame):
        """在主窗口显示一帧。"""
        if not self._main_created:
            return
        cv2.imshow(self._window_name, frame)

    def get_mouse_position(self):
        """返回主窗口内鼠标实时坐标。"""
        return {
            "x": int(self._mouse_x),
            "y": int(self._mouse_y),
            "inside": bool(self._mouse_inside),
        }

    def show_minimap(self, minimap_result, scale: float = 3.0):
        """显示小地图独立窗口，并叠加玩家实时坐标。"""
        if not minimap_result or not minimap_result.get("matched"):
            self.close_minimap()
            return

        crop = minimap_result.get("crop")
        if crop is None or crop.size == 0:
            self.close_minimap()
            return

        if not self._minimap_created:
            cv2.namedWindow(self._minimap_window_name, cv2.WINDOW_AUTOSIZE | cv2.WINDOW_GUI_EXPANDED)
            self._minimap_created = True

        display = crop.copy()
        player_position = minimap_result.get("player_position")
        if player_position:
            px = int(player_position.get("x", 0))
            py = int(player_position.get("y", 0))
            cv2.circle(display, (px, py), 4, (0, 0, 255), 2)
            cv2.drawMarker(display, (px, py), (0, 255, 255), cv2.MARKER_CROSS, 12, 1)
            coord_text = f"player: ({px}, {py})"
        else:
            coord_text = "player: --"

        text_origin = (6, max(18, display.shape[0] - 8))
        (tw, th), baseline = cv2.getTextSize(coord_text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(
            display,
            (text_origin[0] - 3, text_origin[1] - th - baseline - 3),
            (text_origin[0] + tw + 3, text_origin[1] + baseline + 3),
            (0, 0, 0),
            cv2.FILLED,
        )
        cv2.putText(
            display,
            coord_text,
            text_origin,
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            1,
        )

        if scale > 1.0:
            display = cv2.resize(
                display,
                None,
                fx=scale,
                fy=scale,
                interpolation=cv2.INTER_NEAREST,
            )
        cv2.imshow(self._minimap_window_name, display)

    def show_game_window_match(self, match_result):
        """显示 mac_msworld 导航栏模板匹配调试窗口。"""
        debug = match_result.get("debug") if isinstance(match_result, dict) else None
        if not debug:
            return

        if not self._game_window_debug_created:
            cv2.namedWindow(
                self._game_window_debug_name,
                cv2.WINDOW_AUTOSIZE | cv2.WINDOW_GUI_EXPANDED,
            )
            self._game_window_debug_created = True

        template = debug.get("template")
        candidate = debug.get("candidate_crop")
        annotated = debug.get("annotated")
        if template is None or candidate is None or annotated is None:
            return

        template_panel = self._panel_with_title(template, "template: mac_msworld.png")
        candidate_title = (
            f"best candidate score={match_result.get('confidence', 0.0):.4f} "
            f"threshold={match_result.get('threshold', 0.0):.2f} "
            f"matched={match_result.get('matched', False)}"
        )
        candidate_panel = self._panel_with_title(candidate, candidate_title)
        top = self._hstack_panels([template_panel, candidate_panel])

        annotated_panel = self._panel_with_title(annotated, "best candidate on full frame")
        display = self._vstack_panels([top, annotated_panel])

        cv2.imshow(self._game_window_debug_name, display)

    def _on_mouse_event(self, event, x, y, flags, param):
        self._mouse_x = x
        self._mouse_y = y
        self._mouse_inside = event != cv2.EVENT_MOUSELEAVE

    def close_minimap(self):
        """关闭小地图独立窗口。"""
        if not self._minimap_created:
            return
        try:
            cv2.destroyWindow(self._minimap_window_name)
        except Exception:
            pass
        self._minimap_created = False

    def close_game_window_match(self):
        """关闭游戏窗口定位调试窗口。"""
        if not self._game_window_debug_created:
            return
        try:
            cv2.destroyWindow(self._game_window_debug_name)
        except Exception:
            pass
        self._game_window_debug_created = False

    def is_main_visible(self) -> bool:
        """检测主窗口是否仍然可见。"""
        if not self._main_created:
            return False
        try:
            return cv2.getWindowProperty(self._window_name, cv2.WND_PROP_VISIBLE) >= 1
        except cv2.error:
            return False

    def destroy_all(self):
        """销毁所有窗口。"""
        self.close_minimap()
        self.close_game_window_match()
        if self._main_created:
            try:
                cv2.destroyWindow(self._window_name)
            except Exception:
                pass
            self._main_created = False
        cv2.destroyAllWindows()

    @staticmethod
    def _panel_with_title(image, title: str):
        panel = image.copy()
        if panel.ndim == 2:
            panel = cv2.cvtColor(panel, cv2.COLOR_GRAY2BGR)
        max_w = 760
        if panel.shape[1] > max_w:
            scale = max_w / panel.shape[1]
            panel = cv2.resize(panel, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        title_h = 30
        canvas = np.zeros((panel.shape[0] + title_h, panel.shape[1], 3), dtype=np.uint8)
        canvas[title_h:title_h + panel.shape[0], :panel.shape[1]] = panel
        cv2.putText(canvas, title, (8, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
        return canvas

    @staticmethod
    def _hstack_panels(panels):
        max_h = max(panel.shape[0] for panel in panels)
        padded = []
        for panel in panels:
            if panel.shape[0] < max_h:
                pad = np.zeros((max_h - panel.shape[0], panel.shape[1], 3), dtype=np.uint8)
                panel = np.vstack([panel, pad])
            padded.append(panel)
        return np.hstack(padded)

    @staticmethod
    def _vstack_panels(panels):
        max_w = max(panel.shape[1] for panel in panels)
        padded = []
        for panel in panels:
            if panel.shape[1] < max_w:
                pad = np.zeros((panel.shape[0], max_w - panel.shape[1], 3), dtype=np.uint8)
                panel = np.hstack([panel, pad])
            padded.append(panel)
        return np.vstack(padded)
