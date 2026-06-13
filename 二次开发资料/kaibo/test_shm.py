"""
诊断脚本：验证共享内存是否正常工作
"""
import sys
sys.path.insert(0, r'E:\AI\afk_coding\复刻竞品\base')
from shared_memory import SharedMemoryBuffer
import time

print("[诊断] 正在连接共享内存...")
shm = SharedMemoryBuffer()
connected = shm.connect()
print(f"[诊断] 连接结果: {connected}")

if connected:
    print("[诊断] 开始读取共享内存数据（按 Ctrl+C 停止）...")
    try:
        while True:
            data = shm.read_json()
            if data:
                apple = data.get("apple_position")
                screen = data.get("screen_case", "UNKNOWN")
                print(f"[诊断] screen={screen}, apple={apple}")
            else:
                print("[诊断] 读取到空数据")
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[诊断] 停止")
else:
    print("[诊断] 共享内存未连接，请确保 screen_monitor4 已启动")
