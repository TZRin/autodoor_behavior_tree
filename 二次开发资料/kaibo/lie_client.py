"""
lie_client.py — 测谎追踪 TCP 客户端

复刻自竞品 kaibo.exe 中的测谎客户端。
通过 TCP :15512 连接 lie_server_gpu (TrackerServer)，接收实时追踪坐标。

协议: 自定义 TCP 协议（单向推送）
接收: JSON {"x": int, "y": int, "w": int, "h": int, "confidence": float}
"""

import json
import socket
import struct
import threading
import time
from typing import Any, Callable, Dict, List, Optional


class LieClient:
    """测谎追踪客户端 — 接收 lie_server_gpu 的实时追踪结果。"""

    def __init__(self, host: str = "127.0.0.1", port: int = 15512):
        self.host = host
        self.port = port
        self._sock: Optional[socket.socket] = None
        self._connected = False
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._callbacks: List[Callable[[Dict[str, Any]], None]] = []
        self._last_tracking: Dict[str, Any] = {}
        self._reconnect_delay = 5.0

    def initialize_connection(self) -> bool:
        """初始化 TCP 连接。"""
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._sock.settimeout(5.0)
            self._sock.connect((self.host, self.port))
            self._sock.settimeout(None)
            self._connected = True
            print(f"[LieClient] 已连接到 {self.host}:{self.port}")
            return True
        except Exception as e:
            print(f"[LieClient] 连接失败: {e}")
            self._connected = False
            return False

    def close(self):
        """关闭连接。"""
        self._running = False
        self._connected = False
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None

    def start(self):
        """启动后台接收线程。"""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._receive_loop, daemon=True, name="lie-client")
        self._thread.start()

    def _receive_loop(self):
        """后台接收循环 — 持续接收追踪坐标推送。"""
        while self._running:
            if not self._connected:
                if self.initialize_connection():
                    pass
                else:
                    time.sleep(self._reconnect_delay)
                    continue
            try:
                data = self._recv_raw()
                if data:
                    result = json.loads(data.decode("utf-8"))
                    self._last_tracking = result
                    self._notify(result)
            except Exception as e:
                print(f"[LieClient] 接收错误: {e}")
                self._connected = False
                if self._sock:
                    try:
                        self._sock.close()
                    except Exception:
                        pass
                    self._sock = None
                time.sleep(self._reconnect_delay)

    def _recv_raw(self) -> bytes:
        """接收原始数据（带长度前缀）。"""
        if self._sock is None:
            raise ConnectionError("未连接")
        length_bytes = self._recv_all(4)
        length = struct.unpack("<I", length_bytes)[0]
        return self._recv_all(length)

    def _recv_all(self, n: int) -> bytes:
        """接收指定字节数。"""
        data = b""
        while len(data) < n:
            chunk = self._sock.recv(n - len(data))
            if not chunk:
                raise ConnectionError("连接已断开")
            data += chunk
        return data

    def _notify(self, data: Dict[str, Any]):
        """通知所有回调。"""
        for cb in self._callbacks:
            try:
                cb(data)
            except Exception as e:
                print(f"[LieClient] 回调错误: {e}")

    def add_callback(self, callback: Callable[[Dict[str, Any]], None]):
        """添加追踪结果回调。"""
        self._callbacks.append(callback)

    def remove_callback(self, callback: Callable[[Dict[str, Any]], None]):
        """移除追踪结果回调。"""
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def get_last_tracking(self) -> Dict[str, Any]:
        """返回最近一次追踪结果。"""
        return dict(self._last_tracking)

    @property
    def is_connected(self) -> bool:
        return self._connected
