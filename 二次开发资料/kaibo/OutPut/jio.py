"""
Jio — 脚本播放器核心

复刻自竞品 OutPut/jio.py。
负责解析和执行录制的动作脚本（*_record.txt）。

脚本格式:
    [00:00.200] KEY_DOWN A
    [00:00.500] KEY_UP A
    [00:00.800] MOUSE_MOVE 800 400
    [00:01.200] MOUSE_CLICK LEFT
    [00:01.500] WAIT 500
"""

import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from OutPut.ch9329 import CH9329
from OutPut.ch9329_keymap import CH9329KeyMap


class Jio:
    """脚本播放器 — 解析录制文件并按时间戳执行。"""

    def __init__(self, ch9329: CH9329):
        self.ch9329 = ch9329
        self.keymap = CH9329KeyMap(ch9329)
        self.commands: List[Dict[str, Any]] = []
        self.shared_data: Dict[str, Any] = {}
        self.photo_delay: float = 0.0
        self.total_stop_duration: float = 0.0
        self.is_done: bool = True
        self._stop_flag: threading.Event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def load(self, file_path: str) -> bool:
        """加载录制脚本文件。"""
        self.commands.clear()
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    cmd = self._parse_line(line)
                    if cmd:
                        self.commands.append(cmd)
            return len(self.commands) > 0
        except FileNotFoundError:
            return False

    def load_commands(self, commands: List[Dict[str, Any]]):
        """直接加载已解析的命令列表。"""
        self.commands = list(commands)

    @staticmethod
    def _parse_line(line: str) -> Optional[Dict[str, Any]]:
        """解析单行脚本。"""
        # 格式: [MM:SS.mmm] ACTION args...
        match = re.match(r"\[(\d{2}):(\d{2})\.(\d{3})\]\s+(.+)", line)
        if not match:
            return None
        minutes = int(match.group(1))
        seconds = int(match.group(2))
        millis = int(match.group(3))
        timestamp = minutes * 60 + seconds + millis / 1000.0
        action_text = match.group(4).strip()
        parts = action_text.split()
        action = parts[0].upper()
        args = parts[1:]
        return {
            "timestamp": timestamp,
            "action": action,
            "args": args,
            "raw": line,
        }

    def play(self, blocking: bool = False) -> bool:
        """播放脚本。"""
        if not self.commands:
            return False
        self.is_done = False
        self._stop_flag.clear()
        if blocking:
            self._run()
        else:
            self._thread = threading.Thread(target=self._run, daemon=True, name="jio-player")
            self._thread.start()
        return True

    def stop(self):
        """停止播放。"""
        self._stop_flag.set()
        self.is_done = True

    def wait(self, timeout: Optional[float] = None) -> bool:
        """等待播放完成。"""
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout)
            return not self._thread.is_alive()
        return True

    def _run(self):
        """播放主循环。"""
        start_time = time.time()
        last_ts = 0.0
        for cmd in self.commands:
            if self._stop_flag.is_set():
                break
            ts = cmd["timestamp"]
            wait_time = ts - last_ts
            if wait_time > 0:
                time.sleep(wait_time)
            last_ts = ts
            self._execute(cmd)
        self.is_done = True

    def _execute(self, cmd: Dict[str, Any]):
        """执行单个命令。"""
        action = cmd["action"]
        args = cmd["args"]
        try:
            if action == "KEY_DOWN":
                key = args[0] if args else ""
                mod, code = self.keymap.resolve_key(key)
                self.ch9329.send_key(code, mod, duration=0.05)
            elif action == "KEY_UP":
                # CH9329 send_key 已包含自动释放，KEY_UP 为兼容性保留
                pass
            elif action == "MOUSE_MOVE":
                if len(args) >= 2:
                    x, y = int(args[0]), int(args[1])
                    self.keymap.mouse_move_to(x, y)
            elif action == "MOUSE_CLICK":
                button = args[0].lower() if args else "left"
                self.ch9329.click(button)
            elif action == "MOUSE_DOWN":
                # 按住鼠标（需配合 MOUSE_UP）
                pass
            elif action == "MOUSE_UP":
                # 释放鼠标
                pass
            elif action == "WAIT":
                if args:
                    time.sleep(int(args[0]) / 1000.0)
            elif action == "START":
                pass
            elif action == "END":
                pass
        except Exception as e:
            print(f"[Jio] 执行命令失败: {cmd['raw']} — {e}")
