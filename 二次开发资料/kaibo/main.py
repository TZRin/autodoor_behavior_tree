"""
kaibo — 开波协调主控入口点

复刻自竞品 kaibo.exe 打包前源码。

用法:
    python main.py                    # 使用默认配置
    python main.py --config-dir ./config --map default
    python main.py --no-gui           # 无 GUI 模式
    python main.py --require-serial   # 已废弃：串口选择已迁移到 GUI
"""

from __future__ import annotations

import argparse
import atexit
import signal
import sys
import threading
import time
from pathlib import Path

try:
    from kaibo_core import KaiboCore
    from config_loader import ConfigLoader
except ImportError:
    from kaibo_core import KaiboCore
    from config_loader import ConfigLoader


def main():
    parser = argparse.ArgumentParser(description="Kaibo — 开波协调主控")
    parser.add_argument(
        "--config-dir", "-c",
        default="../config",
        help="配置目录路径 (默认: ../config)",
    )
    parser.add_argument(
        "--map", "-m",
        default="",
        help="地图名称（加载地图专属配置）",
    )
    parser.add_argument(
        "--no-gui",
        action="store_true",
        help="禁用 GUI 面板（纯命令行模式）",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="启用调试输出",
    )
    parser.add_argument(
        "--require-serial",
        action="store_true",
        help="已废弃：串口选择已迁移到 GUI，保留此参数仅作兼容",
    )
    args = parser.parse_args()

    # ---- 加载配置 ----
    config_dir = Path(args.config_dir)
    if not config_dir.exists():
        print(f"[错误] 配置目录不存在: {config_dir}")
        sys.exit(1)

    loader = ConfigLoader(config_dir=str(config_dir))
    config = loader.load(map_name=args.map or None)
    config = loader._load_and_fix_yaml(config)

    if args.debug:
        config["show_debug"] = True

    # ---- 初始化 Kaibo ----
    kaibo = KaiboCore(config)

    if not kaibo.initialize():
        if kaibo.user_cancelled:
            sys.exit(0)
        reason = kaibo.last_init_error or "初始化失败"
        print(f"[错误] {reason}")
        sys.exit(1)

    # ---- 退出时确保资源释放 ----
    def cleanup_on_exit():
        """atexit 处理器 — 确保程序退出时关闭串口等资源。"""
        try:
            kaibo.stop()
        except Exception as e:
            if args.no_gui:
                print(f"[Kaibo] 清理资源时出错: {e}")

    atexit.register(cleanup_on_exit)

    # ---- 信号处理 ----
    def signal_handler(sig, frame):
        kaibo.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # ---- 启动 ----
    if args.no_gui:
        # 无 GUI 模式 — 直接启动主循环
        kaibo.start()
    else:
        # GUI 模式 — 在主线程启动 GUI，在后台线程启动主循环
        def run_loop():
            kaibo.start()

        loop_thread = threading.Thread(target=run_loop, daemon=True, name="kaibo-main")
        loop_thread.start()

        # 运行 GUI（阻塞）
        try:
            kaibo.run_gui()
        except Exception as e:
            print(f"[Kaibo] GUI 异常: {e}")
        finally:
            # GUI 关闭后停止主循环，确保串口和子进程资源被释放。
            kaibo.stop()
            loop_thread.join(timeout=5.0)


if __name__ == "__main__":
    main()
