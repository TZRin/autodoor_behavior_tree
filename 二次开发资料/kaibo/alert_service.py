"""
alert_service.py — HTTP 警报服务

复刻自竞品 kaibo.exe 的 miaotixing.com 警报推送。
通过 HTTP POST 发送远程警报通知。
"""

import threading
import time
from typing import Optional

try:
    import urllib.request
    import urllib.parse
except ImportError:
    urllib = None


class AlertService:
    """警报服务 — 通过 HTTP 发送远程通知。"""

    def __init__(self, enabled: bool = False, api_url: str = ""):
        self.enabled = enabled
        self.api_url = api_url or "https://miaotixing.com/trigger"
        self._queue: list = []
        self._thread: Optional[threading.Thread] = None
        self._running = False

    def send(self, title: str, content: str) -> bool:
        """立即发送警报。"""
        if not self.enabled:
            return False
        try:
            data = urllib.parse.urlencode({
                "title": title,
                "content": content,
            }).encode("utf-8")
            req = urllib.request.Request(
                self.api_url, data=data, method="POST",
                headers={"Content-Type": "application/x-www-form-urlencoded"}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status == 200
        except Exception as e:
            print(f"[AlertService] 发送失败: {e}")
            return False

    def alert_died(self):
        """角色死亡警报。"""
        self.send("角色死亡", "检测到角色死亡，请检查！")

    def alert_lie_detector(self):
        """测谎触发警报。"""
        self.send("测谎触发", "检测到测谎小游戏，请处理！")

    def alert_come_ppl(self):
        """来人检测警报。"""
        self.send("来人警告", "检测到其他玩家进入地图！")

    def alert_white_room(self):
        """白屋警报。"""
        self.send("白屋警告", "角色进入白屋，请处理！")

    def alert_portal(self):
        """传送门警报。"""
        self.send("传送门", "检测到传送门出现！")

    def alert_rune(self):
        """符文警报。"""
        self.send("符文出现", "检测到符文，请处理！")
