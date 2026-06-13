"""
screen_monitor4 — 画面监控引擎入口点

用法:
    python main.py                    # 使用默认配置
    python main.py --config-dir ./config
    python main.py --config-dir ./config --session-id 20260531_200000
    python main.py --config-dir ./config --scenes scene_editor/scene_list.json

依赖:
    pip install -r requirements.txt
"""

from __future__ import annotations

import argparse
import signal
import sys
import time
from pathlib import Path

try:
    from screen_monitor4.config_loader import ConfigLoader
    from screen_monitor4.screen_monitor import ScreenMonitor
except ImportError:
    from config_loader import ConfigLoader
    from screen_monitor import ScreenMonitor


def main():
    parser = argparse.ArgumentParser(description="Screen Monitor 4")
    parser.add_argument(
        "--config-dir", "-c",
        default="../config",
        help="配置目录路径 (默认: ../config)",
    )
    parser.add_argument(
        "--show-debug",
        action="store_true",
        help="启用调试输出",
    )
    parser.add_argument(
        "--session-id",
        default="",
        help="开波主控传入的会话 ID；为空时按无会话预览模式启动",
    )
    parser.add_argument(
        "--game-area",
        default="",
        help="开波主控选择的游戏区域尺寸，例如 1920x1080 或 1280x720",
    )
    args = parser.parse_args()

    # ---- 加载配置 ----
    config_dir = Path(args.config_dir)
    if not config_dir.exists():
        print(f"[错误] 配置目录不存在: {config_dir}")
        sys.exit(1)

    loader = ConfigLoader(config_dir=str(config_dir))
    config = loader.load()

    if args.show_debug:
        config["show_debug"] = True
    config["session_id"] = args.session_id.strip()
    if args.game_area:
        config["game_area"] = args.game_area.strip()
        game_area_rect = _parse_game_area(args.game_area)
        if game_area_rect is None:
            print(f"[错误] 游戏区域格式无效: {args.game_area}")
            sys.exit(1)
        config["game_area_rect"] = game_area_rect

    # ---- 启动监控 ----
    monitor = ScreenMonitor(config)

    if not monitor.start():
        print("[错误] 启动监控失败")
        sys.exit(1)

    print(f"[ScreenMonitor] 已启动")
    print(f"  摄像头: {monitor.obs_video}")
    print(f"  分辨率: {monitor.cap_prop_frame_width}x{monitor.cap_prop_frame_height}")
    print(f"  OpenCL: {'启用' if monitor.opencl_umat_switch else '禁用'}")
    print(f"  session_id: {monitor.session_id or '无'}")
    print(f"  游戏区域: {monitor.game_area_rect or '未设置'}")
    print(f"  共享内存: 已创建 ({monitor.SHARED_MEMORY_NAME})")
    print(f"  窗口: {'启用' if monitor.show_window else '禁用'}")
    print(f"  按 ESC 或关闭窗口停止")

    # ---- 主循环 ----
    try:
        while monitor._running:
            monitor.process_frame()

            if monitor.all_frame_sleep > 0:
                time.sleep(monitor.all_frame_sleep)
            else:
                time.sleep(0.001)

    except KeyboardInterrupt:
        print("\n[ScreenMonitor] 收到停止信号...")
    finally:
        print("[ScreenMonitor] 正在停止...")
        monitor.stop()
        print("[ScreenMonitor] 已停止")


def _parse_game_area(value: str):
    try:
        width_text, height_text = value.lower().split("x", 1)
        width = int(width_text)
        height = int(height_text)
    except (ValueError, TypeError):
        return None
    if width <= 0 or height <= 0:
        return None
    return {"x": 0, "y": 0, "w": width, "h": height}


if __name__ == "__main__":
    main()
