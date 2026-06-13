"""
CH9329 键位映射 + 鼠标控制

复刻自竞品 OutPut/ch9329_keymap.py。
提供键位名称到 HID scan code 的映射，以及鼠标控制的高层封装。
"""

from typing import Dict, List, Optional, Tuple

from OutPut.ch9329 import CH9329, keysym_to_hid

# 竞品特有的键位名称映射（游戏内按键别名）
_KEY_ALIASES = {
    "attack": "A",
    "jump": "SPACE",
    "pick": "Z",
    "skill1": "Q",
    "skill2": "W",
    "skill3": "E",
    "skill4": "R",
    "buff1": "1",
    "buff2": "2",
    "buff3": "3",
    "potion": "5",
    "up": "UP",
    "down": "DOWN",
    "left": "LEFT",
    "right": "RIGHT",
}

# HID scan code 反向映射（用于脚本解析）
_HID_NAME_MAP = {
    "A": 0x04, "B": 0x05, "C": 0x06, "D": 0x07, "E": 0x08, "F": 0x09,
    "G": 0x0A, "H": 0x0B, "I": 0x0C, "J": 0x0D, "K": 0x0E, "L": 0x0F,
    "M": 0x10, "N": 0x11, "O": 0x12, "P": 0x13, "Q": 0x14, "R": 0x15,
    "S": 0x16, "T": 0x17, "U": 0x18, "V": 0x19, "W": 0x1A, "X": 0x1B,
    "Y": 0x1C, "Z": 0x1D,
    "0": 0x27, "1": 0x1E, "2": 0x1F, "3": 0x20, "4": 0x21,
    "5": 0x22, "6": 0x23, "7": 0x24, "8": 0x25, "9": 0x26,
    "SPACE": 0x2C, "ENTER": 0x28, "ESC": 0x29, "BACKSPACE": 0x2A,
    "TAB": 0x2B, "MINUS": 0x2D, "EQUAL": 0x2E,
    "UP": 0x52, "DOWN": 0x51, "LEFT": 0x50, "RIGHT": 0x4F,
    "F1": 0x3A, "F2": 0x3B, "F3": 0x3C, "F4": 0x3D,
    "F5": 0x3E, "F6": 0x3F, "F7": 0x40, "F8": 0x41,
    "F9": 0x42, "F10": 0x43, "F11": 0x44, "F12": 0x45,
    "INSERT": 0x49, "HOME": 0x4A, "PAGEUP": 0x4B,
    "DELETE": 0x4C, "END": 0x4D, "PAGEDOWN": 0x4E,
    "PRINT": 0x46, "SCROLL_LOCK": 0x47, "PAUSE": 0x48,
}

# 修饰键映射
_MOD_MAP = {
    "CTRL": 0x01,
    "SHIFT": 0x02,
    "ALT": 0x04,
}


class CH9329KeyMap:
    """CH9329 键位映射器，将人类可读的键名转换为 HID scan code。"""

    def __init__(self, ch9329: CH9329):
        self.ch9329 = ch9329
        self.master_resolution_x = 1920
        self.master_resolution_y = 1080

    def resolve_key(self, key_name: str) -> Tuple[int, int]:
        """
        解析键名 → (modifier, scan_code)。
        支持格式: "KEY", "CTRL+KEY", "SHIFT+KEY", "ALT+KEY" 等组合。
        """
        key_name = key_name.strip().upper()
        parts = [p.strip() for p in key_name.split("+")]

        modifier = 0
        key_part = parts[-1]

        for mod_name in parts[:-1]:
            mod_name = mod_name.strip().upper()
            if mod_name in _MOD_MAP:
                modifier |= _MOD_MAP[mod_name]

        # 检查别名
        if key_part.lower() in _KEY_ALIASES:
            key_part = _KEY_ALIASES[key_part.lower()].upper()

        scan_code = _HID_NAME_MAP.get(key_part)
        if scan_code is None:
            # 尝试单字符
            if len(key_part) == 1 and key_part.isalpha():
                scan_code = _HID_NAME_MAP.get(key_part.upper())
            elif len(key_part) == 1 and key_part.isdigit():
                scan_code = _HID_NAME_MAP.get(key_part)

        return modifier, scan_code or 0x00

    def send_key_name(self, key_name: str, duration: float = 0.05):
        """发送按键（按名称）。"""
        mod, code = self.resolve_key(key_name)
        if code != 0x00:
            self.ch9329.send_key(code, mod, duration)

    def send_keys(self, key_names: List[str], interval: float = 0.05):
        """发送多个按键。"""
        for name in key_names:
            self.send_key_name(name, duration=interval)
            time.sleep(interval)

    def set_master_resolution(self, width: int, height: int):
        """设置主控分辨率（用于鼠标绝对坐标映射）。"""
        self.master_resolution_x = width
        self.master_resolution_y = height

    def mouse_move_to(self, x: int, y: int):
        """绝对鼠标移动到指定坐标。"""
        self.ch9329.send_mouse_abs(
            x, y,
            screen_w=self.master_resolution_x,
            screen_h=self.master_resolution_y
        )

    def mouse_click_at(self, x: int, y: int, button: str = "left"):
        """在指定坐标点击。"""
        self.mouse_move_to(x, y)
        time.sleep(0.05)
        btn_map = {"left": 0x01, "right": 0x02, "middle": 0x04}
        b = btn_map.get(button, 0x01)
        self.ch9329.send_mouse_abs(x, y, b,
                                    screen_w=self.master_resolution_x,
                                    screen_h=self.master_resolution_y)
        time.sleep(0.05)
        self.ch9329.send_mouse_abs(x, y, 0,
                                    screen_w=self.master_resolution_x,
                                    screen_h=self.master_resolution_y)

    def mouse_drag(self, x1: int, y1: int, x2: int, y2: int, duration: float = 0.5):
        """从 (x1,y1) 拖拽到 (x2,y2)。"""
        self.mouse_move_to(x1, y1)
        time.sleep(0.05)
        self.ch9329.send_mouse_abs(x1, y1, 0x01,
                                    screen_w=self.master_resolution_x,
                                    screen_h=self.master_resolution_y)
        time.sleep(0.1)
        steps = max(1, int(duration * 20))
        for i in range(1, steps + 1):
            t = i / steps
            cx = int(x1 + (x2 - x1) * t)
            cy = int(y1 + (y2 - y1) * t)
            self.ch9329.send_mouse_abs(cx, cy, 0x01,
                                        screen_w=self.master_resolution_x,
                                        screen_h=self.master_resolution_y)
            time.sleep(duration / steps)
        self.ch9329.send_mouse_abs(x2, y2, 0,
                                    screen_w=self.master_resolution_x,
                                    screen_h=self.master_resolution_y)


import time
