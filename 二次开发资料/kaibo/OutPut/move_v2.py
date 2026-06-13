"""
MoveV2 — 移动控制 v2

复刻自竞品 OutPut/move_v2.py。
提供基于位移文件的平滑鼠标移动，支持从录制文件读取位移序列并回放。
常用于实现随机移动、防检测轨迹等。
"""

import json
import time
from typing import List, Optional, Tuple

from OutPut.ch9329 import CH9329


class MoveV2:
    """基于位移序列的平滑移动控制器。"""

    def __init__(self, ch9329: CH9329):
        self.ch9329 = ch9329
        self.file_path: Optional[str] = None
        self.x_displacement: int = 0
        self.y_displacement: int = 0
        self.down_time: float = 0.05
        self._sequence: List[Tuple[int, int]] = []

    def load_file(self, file_path: str) -> bool:
        """加载位移序列文件（JSON 或文本格式）。"""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read().strip()
            # 尝试 JSON
            if content.startswith("["):
                data = json.loads(content)
                self._sequence = [(int(item[0]), int(item[1])) for item in data]
            else:
                # 文本格式: 每行 "dx dy"
                self._sequence = []
                for line in content.splitlines():
                    parts = line.strip().split()
                    if len(parts) >= 2:
                        self._sequence.append((int(parts[0]), int(parts[1])))
            self.file_path = file_path
            return True
        except Exception as e:
            print(f"[MoveV2] 加载文件失败: {file_path} — {e}")
            return False

    def set_displacement(self, x: int, y: int):
        """设置目标位移。"""
        self.x_displacement = x
        self.y_displacement = y

    def set_down_time(self, duration: float):
        """设置按下持续时间。"""
        self.down_time = duration

    def execute(self, start_x: int = 0, start_y: int = 0):
        """执行移动序列。"""
        if not self._sequence:
            # 使用简单线性位移
            steps = max(10, int(abs(self.x_displacement + self.y_displacement) / 10))
            for i in range(1, steps + 1):
                t = i / steps
                dx = int(self.x_displacement * t)
                dy = int(self.y_displacement * t)
                self.ch9329.send_mouse_rel(0, dx, dy)
                time.sleep(self.down_time / steps)
            return

        # 执行录制的位移序列
        cx, cy = start_x, start_y
        for dx, dy in self._sequence:
            self.ch9329.send_mouse_rel(0, dx, dy)
            cx += dx
            cy += dy
            time.sleep(self.down_time / len(self._sequence))

    def execute_from_current(self):
        """从当前位置执行移动（使用相对坐标）。"""
        self.execute()
