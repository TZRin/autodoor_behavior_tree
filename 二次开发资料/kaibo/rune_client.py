"""
rune_client.py — 符文检测 TCP 客户端 (RuneClient)

复刻自竞品 kaibo.exe 中的 RuneClient。
通过 TCP :18812 连接 rune_server，请求符文方向检测。

协议: 自定义 TCP 协议
请求: 发送截图数据（PNG/JPEG bytes）
响应: JSON {"direction": "left|right|up|down", "confidence": 0.95}
"""

import json
import socket
import struct
import threading
import time
from typing import Any, Callable, Dict, List, Optional


class RuneClient:
    """符文检测客户端 — 连接 rune_server 获取符文方向。"""

    def __init__(self, host: str = "127.0.0.1", port: int = 18812):
        self.host = host
        self.port = port
        self._sock: Optional[socket.socket] = None
        self._connected = False
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._callbacks: List[Callable[[Dict[str, Any]], None]] = []
        self._last_result: Dict[str, Any] = {}
        self._reconnect_delay = 5.0

    def initialize_connection(self) -> bool:
        """初始化 TCP 连接。"""
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._sock.settimeout(5.0)
            self._sock.connect((self.host, self.port))
            self._sock.settimeout(10.0)
            self._connected = True
            print(f"[RuneClient] 已连接到 {self.host}:{self.port}")
            return True
        except Exception as e:
            print(f"[RuneClient] 连接失败: {e}")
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

    def start_ping(self):
        """启动心跳线程（保持连接）。"""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._ping_loop, daemon=True, name="rune-ping")
        self._thread.start()

    def _ping_loop(self):
        """心跳循环 — 定期发送 ping 保持连接活跃。"""
        while self._running:
            if not self._connected:
                if self.initialize_connection():
                    pass
                else:
                    time.sleep(self._reconnect_delay)
                    continue
            try:
                # 发送心跳包（空 JSON 或特定 ping 消息）
                self._send_raw(b'{"type":"ping"}')
                time.sleep(10.0)
            except Exception as e:
                print(f"[RuneClient] 心跳错误: {e}")
                self._connected = False
                if self._sock:
                    try:
                        self._sock.close()
                    except Exception:
                        pass
                    self._sock = None

    def _send_raw(self, data: bytes):
        """发送原始数据（带长度前缀）。"""
        if self._sock is None:
            raise ConnectionError("未连接")
        length = struct.pack("<I", len(data))
        self._sock.sendall(length + data)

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

    def get_rune_arrow(self, image_bytes: bytes) -> Optional[Dict[str, Any]]:
        """
        请求符文方向检测。
        image_bytes: 截图的 PNG/JPEG 数据
        返回: {"direction": "left|right|up|down", "confidence": float} 或 None
        """
        if not self._connected:
            if not self.initialize_connection():
                return None
        try:
            # 发送图像数据
            request = json.dumps({"type": "detect", "image": image_bytes.hex()}).encode("utf-8")
            self._send_raw(request)
            # 接收响应
            response = self._recv_raw()
            result = json.loads(response.decode("utf-8"))
            self._last_result = result
            return result
        except Exception as e:
            print(f"[RuneClient] 检测请求失败: {e}")
            self._connected = False
            return None

    def get_last_result(self) -> Dict[str, Any]:
        """返回最近一次检测结果。"""
        return dict(self._last_result)

    @property
    def is_connected(self) -> bool:
        return self._connected
