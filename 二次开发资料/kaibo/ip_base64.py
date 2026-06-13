"""
ip_base64.py — IP/端口 Base64 编解码

复刻自竞品 ip_base64.py。
用于将 IP:Port 字符串编码为 Base64，或从 Base64 解码。
常用于配置中的连接地址编码。
"""

import base64
from typing import Optional, Tuple


def encode_ip_port(ip: str, port: int) -> str:
    """将 IP:Port 编码为 Base64 字符串。"""
    ip_port = f"{ip}:{port}"
    ip_port_bytes = ip_port.encode("utf-8")
    encoded = base64.b64encode(ip_port_bytes).decode("ascii")
    return encoded


def decode_ip_port(encoded: str) -> Tuple[str, int]:
    """从 Base64 字符串解码 IP:Port。"""
    decoded_bytes = base64.b64decode(encoded)
    ip_port = decoded_bytes.decode("utf-8")
    ip, port_str = ip_port.rsplit(":", 1)
    return ip, int(port_str)


def extract_ip_and_port(text: str) -> Optional[Tuple[str, int]]:
    """从文本中提取 IP:Port（支持明文和 Base64）。"""
    text = text.strip()
    if ":" in text and not text.endswith(":"):
        try:
            # 尝试明文
            ip, port_str = text.rsplit(":", 1)
            return ip, int(port_str)
        except ValueError:
            pass
    # 尝试 Base64
    try:
        return decode_ip_port(text)
    except Exception:
        pass
    return None
