"""
共享内存缓冲区 — 跨进程 JSON 数据交换

screen_monitor4 (写入器 Writer) ←→ 共享内存 ←→ kaibo (读取器 Reader)

协议格式:
    [4 bytes: JSON 长度 (little-endian uint32)]
    [N bytes: JSON 字符串 (utf-8)]
    [剩余: 填充零]

使用方式:
    # screen_monitor4 侧（写入）
    shm = SharedMemoryBuffer()
    shm.create()
    shm.write_json({"player_position": {"x": 100, "y": 200}})
    
    # kaibo 侧（读取）
    shm = SharedMemoryBuffer()
    shm.connect()
    data = shm.read_json()
"""

import json
import struct
import threading
from typing import Any, Dict, Optional

try:
    from multiprocessing import shared_memory
except ImportError:
    shared_memory = None


class SharedMemoryBuffer:
    """命名共享内存缓冲区，支持 JSON 序列化/反序列化。"""
    
    # 默认共享内存名称
    DEFAULT_NAME = "afk_coding_screen_monitor"
    # 默认缓冲区大小 (8KB)
    DEFAULT_SIZE = 8192
    
    def __init__(self, name: str = DEFAULT_NAME, size: int = DEFAULT_SIZE):
        self.name = name
        self.size = size
        self._shm = None
        self._lock = threading.Lock()
    
    def create(self) -> bool:
        """创建共享内存（供 screen_monitor4 调用）"""
        if shared_memory is None:
            print("[SharedMemory] 当前平台不支持共享内存")
            return False
        try:
            try:
                # 尝试连接已有内存（清理残留）
                old_shm = shared_memory.SharedMemory(name=self.name)
                old_shm.close()
                old_shm.unlink()
            except FileNotFoundError:
                pass
            
            self._shm = shared_memory.SharedMemory(
                create=True, size=self.size, name=self.name
            )
            # 初始化为空 JSON
            self.write_json({})
            return True
        except Exception as e:
            print(f"[SharedMemory] 创建失败: {e}")
            return False
    
    def connect(self) -> bool:
        """连接已有共享内存（供 kaibo 调用）"""
        if shared_memory is None:
            return False
        try:
            self._shm = shared_memory.SharedMemory(name=self.name)
            return True
        except FileNotFoundError:
            return False
        except Exception as e:
            print(f"[SharedMemory] 连接失败: {e}")
            return False
    
    def close(self):
        """关闭连接"""
        if self._shm:
            try:
                self._shm.close()
                # 尝试 unlink（创建者会成功，连接者会静默失败）
                try:
                    self._shm.unlink()
                except Exception:
                    pass
            except Exception:
                pass
            self._shm = None
    
    def is_connected(self) -> bool:
        return self._shm is not None
    
    def write_json(self, data: Dict[str, Any]) -> bool:
        """写入 JSON 数据（线程安全）"""
        if self._shm is None:
            return False
        try:
            with self._lock:
                json_bytes = json.dumps(data, ensure_ascii=False).encode('utf-8')
                length = len(json_bytes)
                if length + 4 > self.size:
                    print(f"[SharedMemory] 数据过大: {length} > {self.size - 4}")
                    return False
                
                # 写入长度前缀 (4 bytes, little-endian)
                self._shm.buf[0:4] = struct.pack('<I', length)
                # 写入 JSON 数据
                self._shm.buf[4:4+length] = json_bytes
                # 剩余清零
                self._shm.buf[4+length:self.size] = b'\x00' * (self.size - 4 - length)
            return True
        except Exception as e:
            print(f"[SharedMemory] 写入失败: {e}")
            return False
    
    def read_json(self) -> Optional[Dict[str, Any]]:
        """读取 JSON 数据"""
        if self._shm is None:
            return None
        try:
            # 读取长度前缀
            length = struct.unpack('<I', self._shm.buf[0:4])[0]
            if length == 0 or length > self.size - 4:
                return None
            
            # 读取 JSON 数据
            json_bytes = bytes(self._shm.buf[4:4+length])
            return json.loads(json_bytes.decode('utf-8'))
        except Exception as e:
            print(f"[SharedMemory] 读取失败: {e}")
            return None
