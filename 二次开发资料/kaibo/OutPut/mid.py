"""
MouseAbsolute — 鼠标绝对移动控制

复刻自竞品 OutPut/mid.py。
封装 CH9329 的绝对鼠标移动 (CMD 0x04)，提供平滑移动和坐标映射。
"""

import time
from typing import Optional, Tuple

from OutPut.ch9329 import CH9329


class MouseAbsolute:
    """鼠标绝对坐标控制器。"""

    def __init__(self, ch9329: CH9329):
        self.ch9329 = ch9329
        self.resolution_x = 1920
        self.resolution_y = 1080
        self.current_x = 0
        self.current_y = 0

    def set_resolution(self, width: int, height: int):
        """设置目标屏幕分辨率。"""
        self.resolution_x = width
        self.resolution_y = height

    def move_to(self, x: int, y: int, button: int = 0):
        """移动到绝对坐标。"""
        self.ch9329.send_mouse_abs(
            x, y, button,
            screen_w=self.resolution_x,
            screen_h=self.resolution_y
        )
        self.current_x = x
        self.current_y = y

    def smooth_move(self, x: int, y: int, duration: float = 0.3, steps: Optional[int] = None):
        """平滑移动到目标坐标（贝塞尔/线性插值）。"""
        if steps is None:
            steps = max(10, int(duration * 30))
        x0, y0 = self.current_x, self.current_y
        for i in range(1, steps + 1):
            t = i / steps
            # 简单线性插值（竞品可能使用贝塞尔曲线）
            cx = int(x0 + (x - x0) * t)
            cy = int(y0 + (y - y0) * t)
            self.move_to(cx, cy)
            time.sleep(duration / steps)

    def click(self, x: int, y: int, button: str = "left"):
        """在指定坐标点击。"""
        self.move_to(x, y)
        time.sleep(0.05)
        btn_map = {"left": 0x01, "right": 0x02, "middle": 0x04}
        b = btn_map.get(button, 0x01)
        self.move_to(x, y, b)
        time.sleep(0.05)
        self.move_to(x, y, 0)

    def get_position(self) -> Tuple[int, int]:
        """返回当前坐标（逻辑坐标，非系统查询）。"""
        return self.current_x, self.current_y
