"""
readRecord_v4 — 录制文件读取器 (KeyReader)

复刻自竞品 OutPut/readRecord_v4.py。
读取 *_record.txt 格式的录制文件，提取为命令列表供 Jio 播放器使用。
支持 v4 格式扩展（包含更多元数据）。
"""

import re
from typing import Any, Dict, List, Optional


class KeyReader:
    """录制文件读取器 — 将 *_record.txt 解析为结构化命令列表。"""

    def __init__(self, input_file_path: Optional[str] = None):
        self.input_file_path = input_file_path
        self.commands: List[Dict[str, Any]] = []

    def load(self, file_path: Optional[str] = None) -> bool:
        """加载录制文件。"""
        path = file_path or self.input_file_path
        if not path:
            return False
        self.input_file_path = path
        self.commands.clear()
        try:
            with open(path, "r", encoding="utf-8") as f:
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

    @staticmethod
    def _parse_line(line: str) -> Optional[Dict[str, Any]]:
        """解析单行录制脚本。
        格式: [MM:SS.mmm] ACTION args...
        """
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

    def extract_commands(self) -> List[Dict[str, Any]]:
        """返回已解析的命令列表。"""
        return list(self.commands)

    def get_duration(self) -> float:
        """返回脚本总时长（秒）。"""
        if not self.commands:
            return 0.0
        return self.commands[-1]["timestamp"]

    def get_actions(self) -> List[str]:
        """返回所有动作类型列表。"""
        return list(dict.fromkeys(cmd["action"] for cmd in self.commands))

    def filter_actions(self, action_type: str) -> List[Dict[str, Any]]:
        """筛选指定类型的动作。"""
        return [cmd for cmd in self.commands if cmd["action"] == action_type.upper()]
