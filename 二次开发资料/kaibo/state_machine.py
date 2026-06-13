"""
state_machine.py — 状态机体系

复刻自竞品 kaibo.exe 中的 ScreenCase / GameCase / GameRealTimeCase 枚举。
定义了完整的游戏状态流转体系。
"""

from enum import Enum, auto
from typing import Any, Dict, List, Optional


class ScreenCase(Enum):
    """屏幕/登录界面状态。"""
    UNKNOWN = auto()
    SCREEN_CASE = auto()


class GameCase(Enum):
    """游戏主界面状态。"""
    GAME_CASE = auto()
    WORLDMAP = auto()


class GameRealTimeCase(Enum):
    """游戏实时状态（运行中）。"""
    NORMAL = auto()
    RUNE = auto()
    LIE_DETECTOR = auto()
    PORTAL = auto()
    DIED = auto()
    BUFF = auto()
    COME_PPL = auto()
    WHITE_ROOM = auto()


class StateMachine:
    """状态机 — 管理 screen_case, game_case, game_real_time_case 的流转。"""

    def __init__(self):
        self.screen_case: ScreenCase = ScreenCase.UNKNOWN
        self.game_case: GameCase = GameCase.GAME_CASE
        self.game_real_time_case: GameRealTimeCase = GameRealTimeCase.NORMAL
        self._history: List[Dict[str, Any]] = []

    def set_screen(self, case: ScreenCase):
        self.screen_case = case
        self._log_state()

    def set_game(self, case: GameCase):
        self.game_case = case
        self._log_state()

    def set_real_time(self, case: GameRealTimeCase):
        self.game_real_time_case = case
        self._log_state()

    def _log_state(self):
        self._history.append({
            "screen": self.screen_case.name,
            "game": self.game_case.name,
            "real_time": self.game_real_time_case.name,
        })

    def is_in_game(self) -> bool:
        """是否在游戏内（非登录界面）。"""
        return self.screen_case == ScreenCase.SCREEN_CASE

    def is_normal(self) -> bool:
        """是否处于正常刷怪状态。"""
        return (self.screen_case == ScreenCase.SCREEN_CASE and
                self.game_case == GameCase.GAME_CASE and
                self.game_real_time_case == GameRealTimeCase.NORMAL)

    def is_emergency(self) -> bool:
        """是否处于紧急状态（死亡/测谎/白屋等）。"""
        return self.game_real_time_case in (
            GameRealTimeCase.DIED,
            GameRealTimeCase.LIE_DETECTOR,
            GameRealTimeCase.WHITE_ROOM,
        )

    def get_state_dict(self) -> Dict[str, str]:
        """返回当前状态字典。"""
        return {
            "screen_case": self.screen_case.name.lower(),
            "game_case": self.game_case.name.lower(),
            "game_real_time_case": self.game_real_time_case.name.lower(),
        }

    def get_history(self) -> List[Dict[str, str]]:
        """返回状态历史。"""
        return list(self._history)
