"""
script_scheduler.py — mobbing.cfg 脚本编排器

复刻自竞品 kaibo.exe 中的脚本编排系统。
解析 mobbing.cfg / mobbing_place.yaml，按序列/循环/条件执行脚本。

编排格式:
    sequence:
      - script: jianqian.txt
      - script: buff_cast.txt
      - loop: 10
        - script: skill_1.txt
        - script: move_left.txt
      - script: return_portal.txt
"""

import random
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import yaml
except ImportError:
    yaml = None

from OutPut.jio import Jio


class ScriptScheduler:
    """脚本编排器 — 解析 mobbing.cfg 并按序执行脚本片段。"""

    def __init__(self, jio: Jio, script_dir: str = "../config/default_jio"):
        self.jio = jio
        self.script_dir = Path(script_dir)
        self.sequence: List[Dict[str, Any]] = []
        self.current_index: int = 0
        self.loop_counters: Dict[int, int] = {}
        self.is_running: bool = False
        self._stop_flag: bool = False

    def load_cfg(self, cfg_path: str) -> bool:
        """加载编排配置文件。"""
        path = Path(cfg_path)
        if not path.exists():
            # 尝试在 script_dir 下查找
            path = self.script_dir.parent / cfg_path
            if not path.exists():
                return False
        try:
            if yaml is None:
                raise ImportError("PyYAML 未安装")
            with open(path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            self.sequence = data.get("sequence", [])
            self.current_index = 0
            self.loop_counters.clear()
            return True
        except Exception as e:
            print(f"[ScriptScheduler] 加载配置失败: {e}")
            return False

    def run(self):
        """执行编排序列。"""
        if not self.sequence:
            return
        self.is_running = True
        self._stop_flag = False
        self._execute_sequence(self.sequence)
        self.is_running = False

    def stop(self):
        """停止执行。"""
        self._stop_flag = True
        self.jio.stop()

    def _execute_sequence(self, sequence: List[Dict[str, Any]]):
        """递归执行序列。"""
        for i, item in enumerate(sequence):
            if self._stop_flag:
                break
            if isinstance(item, str):
                # 简写格式: 直接是脚本名
                self._run_script(item)
            elif isinstance(item, dict):
                if "script" in item:
                    self._run_script(item["script"])
                elif "loop" in item:
                    count = item["loop"]
                    sub_sequence = []
                    for key, val in item.items():
                        if key != "loop":
                            if isinstance(val, list):
                                sub_sequence = val
                            elif isinstance(val, dict):
                                sub_sequence.append(val)
                    for _ in range(count):
                        if self._stop_flag:
                            break
                        self._execute_sequence(sub_sequence)
                elif "condition" in item:
                    # 条件执行
                    cond = item["condition"]
                    if self._evaluate_condition(cond):
                        sub = item.get("then", [])
                        self._execute_sequence(sub)
                    else:
                        sub = item.get("else", [])
                        self._execute_sequence(sub)
                elif "random" in item:
                    # 随机执行其中一个
                    choices = item.get("choices", [])
                    if choices:
                        choice = random.choice(choices)
                        if isinstance(choice, dict) and "script" in choice:
                            self._run_script(choice["script"])

    def _run_script(self, script_name: str):
        """执行单个脚本文件。"""
        script_path = self.script_dir / script_name
        if not script_path.exists():
            # 尝试绝对路径
            script_path = Path(script_name)
        if not script_path.exists():
            print(f"[ScriptScheduler] 脚本不存在: {script_name}")
            return
        if self.jio.load(str(script_path)):
            self.jio.play(blocking=True)
            self.jio.wait(timeout=300.0)
        else:
            print(f"[ScriptScheduler] 加载脚本失败: {script_name}")

    def _evaluate_condition(self, condition: str) -> bool:
        """评估条件表达式（简化实现）。"""
        # 支持的条件变量: state.died, state.rune, state.portal, etc.
        condition = condition.lower().strip()
        # 这里应该与 state_machine 联动，简化处理
        return False

    def get_current_script(self) -> Optional[str]:
        """返回当前正在执行的脚本名。"""
        if self.current_index < len(self.sequence):
            item = self.sequence[self.current_index]
            if isinstance(item, dict) and "script" in item:
                return item["script"]
        return None
