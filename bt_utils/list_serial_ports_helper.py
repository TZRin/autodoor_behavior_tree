#!/usr/bin/env python3
"""独立脚本：使用 pyserial 获取串口列表并输出 JSON。

此脚本仅依赖 pyserial，不依赖项目其他模块。主项目通过 subprocess
调用它，从而把 pyserial 这一可选依赖隔离在此脚本中。
"""
import json
import sys


def main() -> int:
    try:
        import serial.tools.list_ports
    except ImportError:
        print(json.dumps({"error": "pyserial not installed"}), file=sys.stderr)
        return 1

    ports = [
        {
            "port": item.device,
            "description": item.description,
            "hwid": item.hwid,
        }
        for item in serial.tools.list_ports.comports()
    ]
    print(json.dumps(ports, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
