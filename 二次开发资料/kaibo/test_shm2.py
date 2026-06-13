"""
诊断脚本2：测试共享内存读写
"""
import sys
sys.path.insert(0, r'E:\AI\afk_coding\复刻竞品\base')
from shared_memory import SharedMemoryBuffer
import time

# 先清理可能存在的残留共享内存
try:
    old = SharedMemoryBuffer()
    old.connect()
    old.close()
    print("[诊断] 清理旧共享内存")
except:
    pass

# 创建新的共享内存
print("[诊断] 创建测试共享内存...")
shm = SharedMemoryBuffer()
if shm.create():
    print("[诊断] 共享内存创建成功")
    
    # 写入测试数据
    test_data = {
        "apple_position": {"x": 100, "y": 200},
        "screen_case": "GAME_CASE"
    }
    shm.write_json(test_data)
    print(f"[诊断] 写入数据: {test_data}")
    
    # 创建读取端
    reader = SharedMemoryBuffer()
    if reader.connect():
        print("[诊断] 读取端连接成功")
        data = reader.read_json()
        print(f"[诊断] 读取数据: {data}")
        apple = data.get("apple_position") if data else None
        print(f"[诊断] 苹果坐标: {apple}")
    else:
        print("[诊断] 读取端连接失败")
else:
    print("[诊断] 共享内存创建失败")

# 清理
try:
    shm.close()
except:
    pass
