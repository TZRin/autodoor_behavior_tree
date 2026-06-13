"""
OutPut — HID 输出控制子包

复刻自竞品 kaibo.exe 的 OutPut/ 目录。
包含 CH9329 键鼠控制、脚本录放、移动控制等模块。
"""

from OutPut.ch9329 import CH9329, find_ch340_port, list_all_com_ports
from OutPut.ch9329_keymap import CH9329KeyMap
from OutPut.jio import Jio
from OutPut.mid import MouseAbsolute
from OutPut.move_v2 import MoveV2
from OutPut.readRecord_v4 import KeyReader

__all__ = [
    "CH9329",
    "CH9329KeyMap",
    "Jio",
    "MouseAbsolute",
    "MoveV2",
    "KeyReader",
    "find_ch340_port",
    "list_all_com_ports",
]
