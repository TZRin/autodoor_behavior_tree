"""
decision_engine.py — 决策引擎

复刻自竞品 kaibo.exe 中的决策逻辑。
基于状态机 + screen_monitor 上报数据，综合决策动作序列。

决策规则:
- IF died:              → 复活逻辑 + 警报
- IF rune_direction:    → 按对应方向键
- IF portal_detected:   → 移动到传送门, 按键("上")
- IF lie_detector:      → 执行测谎应对脚本
- IF come_ppl:          → 来人检测应对
- IF white_room:        → 执行白屋脚本
- ELSE:                 → 执行刷怪脚本 (mobbing.cfg)
"""

import time
from typing import Any, Callable, Dict, List, Optional

from state_machine import GameRealTimeCase, StateMachine


class DecisionEngine:
    """决策引擎 — 根据当前状态决定下一步动作。"""

    def __init__(self, state_machine: StateMachine):
        self.state = state_machine
        self.actions: List[Dict[str, Any]] = []
        self._handlers: Dict[str, Callable[[], bool]] = {}
        self._last_decision_time: float = 0.0
        self.decision_interval: float = 0.5
        self.mobbing_enabled: bool = False  # 刷怪脚本开关（默认关闭，由用户手动控制）

        # 注册默认处理器
        self._register_default_handlers()

    def _register_default_handlers(self):
        """注册默认状态处理器。"""
        self._handlers["died"] = self._handle_died
        self._handlers["rune"] = self._handle_rune
        self._handlers["portal"] = self._handle_portal
        self._handlers["lie_detector"] = self._handle_lie_detector
        self._handlers["come_ppl"] = self._handle_come_ppl
        self._handlers["white_room"] = self._handle_white_room
        self._handlers["normal"] = self._handle_normal

    def register_handler(self, case_name: str, handler: Callable[[], bool]):
        """注册自定义状态处理器。"""
        self._handlers[case_name] = handler

    def decide(self, monitor_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        基于 monitor 数据做出决策。
        返回动作列表: [{"action": "key", "key": "A", "duration": 0.5}, ...]
        """
        now = time.time()
        if now - self._last_decision_time < self.decision_interval:
            return []
        self._last_decision_time = now

        self.actions.clear()

        # 更新状态机
        self._update_state(monitor_data)

        # 根据实时状态决策
        rt_case = self.state.game_real_time_case
        handler_name = rt_case.name.lower()
        handler = self._handlers.get(handler_name, self._handlers.get("normal"))
        if handler:
            handler()

        return list(self.actions)

    def _update_state(self, data: Dict[str, Any]):
        """根据 monitor 数据更新状态机。"""
        if data.get("died"):
            self.state.set_real_time(GameRealTimeCase.DIED)
        elif data.get("lie_detector_doing"):
            self.state.set_real_time(GameRealTimeCase.LIE_DETECTOR)
        elif data.get("rune_detected"):
            self.state.set_real_time(GameRealTimeCase.RUNE)
        elif data.get("portal_detected"):
            self.state.set_real_time(GameRealTimeCase.PORTAL)
        elif data.get("come_ppl"):
            self.state.set_real_time(GameRealTimeCase.COME_PPL)
        elif data.get("white_room"):
            self.state.set_real_time(GameRealTimeCase.WHITE_ROOM)
        elif data.get("buff_needed"):
            self.state.set_real_time(GameRealTimeCase.BUFF)
        else:
            self.state.set_real_time(GameRealTimeCase.NORMAL)

    def _handle_died(self) -> bool:
        """处理死亡状态。"""
        self.actions.append({"action": "alert", "type": "died", "message": "角色死亡"})
        self.actions.append({"action": "script", "name": "white_room_jio.txt"})
        return True

    def _handle_rune(self) -> bool:
        """处理符文状态。"""
        self.actions.append({"action": "request_rune", "type": "detect"})
        return True

    def _handle_portal(self) -> bool:
        """处理传送门状态。"""
        self.actions.append({"action": "move_to_portal"})
        self.actions.append({"action": "key", "key": "UP", "duration": 0.5})
        return True

    def _handle_lie_detector(self) -> bool:
        """处理测谎状态。"""
        self.actions.append({"action": "alert", "type": "lie_detector", "message": "测谎触发"})
        self.actions.append({"action": "script", "name": "white_room_jio.txt"})
        return True

    def _handle_come_ppl(self) -> bool:
        """处理来人检测。"""
        self.actions.append({"action": "alert", "type": "come_ppl", "message": "检测到其他玩家"})
        return True

    def _handle_white_room(self) -> bool:
        """处理白屋状态。"""
        self.actions.append({"action": "alert", "type": "white_room", "message": "进入白屋"})
        self.actions.append({"action": "script", "name": "white_room_jio.txt"})
        return True

    def _handle_normal(self) -> bool:
        """正常刷怪状态 — 仅在用户开启开关时才执行 mobbing 脚本。"""
        if self.mobbing_enabled:
            self.actions.append({"action": "run_mobbing"})
        return True
