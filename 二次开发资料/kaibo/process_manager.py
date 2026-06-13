"""
process_manager.py — 子进程管理

复刻自竞品 kaibo.exe 的进程管理功能。
负责启动/停止 screen_monitor4、rune_server、lie_server 等子进程。
"""

import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional

try:
    import psutil
except ImportError:
    psutil = None


class ProcessManager:
    """子进程管理器 — 启动/停止/监控子进程。"""

    def __init__(self):
        self.processes: Dict[str, subprocess.Popen] = {}
        self._start_times: Dict[str, float] = {}
        self._enabled = psutil is not None

    def start(self, name: str, executable: str, *args, cwd: Optional[str] = None, **kwargs) -> bool:
        """启动子进程。"""
        if name in self.processes:
            proc = self.processes[name]
            if proc.poll() is None:
                return True
        try:
            proc = subprocess.Popen(
                [executable] + list(args),
                cwd=cwd,
                **kwargs
            )
            self.processes[name] = proc
            self._start_times[name] = time.time()
            return True
        except Exception:
            return False

    def stop(self, name: str, timeout: float = 5.0) -> bool:
        """停止子进程。"""
        if name not in self.processes:
            return False
        proc = self.processes[name]
        try:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=timeout)
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=1.0)
            del self.processes[name]
            if name in self._start_times:
                del self._start_times[name]
            return True
        except Exception:
            return False

    def stop_all(self, timeout: float = 5.0):
        """停止所有子进程。"""
        for name in list(self.processes.keys()):
            self.stop(name, timeout)

    def is_running(self, name: str) -> bool:
        """检查子进程是否在运行。"""
        if name not in self.processes:
            return False
        return self.processes[name].poll() is None

    def get_running(self) -> List[str]:
        """返回正在运行的进程名称列表。"""
        return [name for name, proc in self.processes.items() if proc.poll() is None]

    def get_start_time(self, name: str) -> Optional[float]:
        """获取进程启动时间（Unix 时间戳）。"""
        return self._start_times.get(name)

    def get_uptime(self, name: str) -> Optional[float]:
        """获取进程运行时长（秒）。"""
        start = self._start_times.get(name)
        if start is None:
            return None
        return time.time() - start

    def monitor_resources(self) -> Dict[str, Dict]:
        """监控子进程资源使用情况（需要 psutil）。"""
        if not self._enabled:
            return {}
        result = {}
        for name, proc in self.processes.items():
            if proc.poll() is not None:
                continue
            try:
                p = psutil.Process(proc.pid)
                result[name] = {
                    "cpu_percent": p.cpu_percent(interval=0.1),
                    "memory_mb": p.memory_info().rss / 1024 / 1024,
                    "status": p.status(),
                }
            except Exception:
                pass
        return result
