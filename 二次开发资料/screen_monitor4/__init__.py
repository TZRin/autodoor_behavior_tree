"""
screen_monitor4 — 画面监控引擎

复刻自竞品 screen_monitor4.exe 打包前源码。

核心模块:
    - screen_monitor.py : ScreenMonitor 主类（采集 + 调度）
    - scene_manager.py : 场景生命周期管理
    - scene_instance.py : 单个场景运行时实例
    - scene_matcher.py : 单个模板异步匹配器
    - display_manager.py : 窗口管理器
    - template_matcher.py : 多尺度/区域化模板匹配引擎
    - async_template_matcher.py : 异步高性能模板匹配引擎
    - config_loader.py : YAML 配置加载器
"""

from .config_loader import ConfigLoader
from .screen_monitor import ScreenMonitor
from .scene_manager import SceneManager
from .scene_instance import SceneInstance
from .scene_matcher import SceneMatcher
from .display_manager import DisplayManager
from .template_matcher import TemplateMatcher, MatchResult
from .async_template_matcher import AsyncTemplateMatcher, MatchResult as AsyncMatchResult

__all__ = [
    "ConfigLoader",
    "ScreenMonitor",
    "SceneManager",
    "SceneInstance",
    "SceneMatcher",
    "DisplayManager",
    "TemplateMatcher",
    "MatchResult",
    "AsyncTemplateMatcher",
    "AsyncMatchResult",
]
