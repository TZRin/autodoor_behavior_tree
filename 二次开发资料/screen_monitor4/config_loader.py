"""
配置加载器 — YAML 配置加载与自动修正

竞品实现:
    - 支持多层级配置覆盖 (config.yaml + screen_monitor.yaml)
    - _load_and_fix_yaml: 自动填充缺失键、修正兼容性问题
    - 提供 key_check / get 安全访问方法
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, Optional

import yaml


class ConfigLoader:
    """YAML 配置加载器，支持默认值填充和键缺失自动修正。

    Parameters
    ----------
    config_dir : str | Path
        配置文件所在目录
    main_config : str
        主配置文件名 (默认 config.yaml)
    monitor_config : str
        画面监控配置文件名 (默认 screen_monitor.yaml)
    """

    # ---- 内置默认值（与竞品行为一致） ----
    DEFAULT_CONFIG = {
        "obs_video": 2,
        "char_select": 1,
        "harvest": "space",
        "mini_map": "key_m",
        "jump": "key_c",
        "world_map": "key_m",
        "inventory": "key_i",
        "attack_skill_key": "key_a",
        "to_town_key": "F12",
        "change_channel_key": "F11",
        "record_stop_key": "key_p",
        "come_ppl_trigger": 15,
        "come_ppl_warming_time": 9999,
        "come_ppl_change_time": 20,
        "come_ppl_change_max_time": 9999,
        "max_restart_time": 2,
        "die_deal_warming_switch": True,
        "restart_warming_switch": True,
        "lie_detector_warming_switch": True,
        "lie_auto_deal": False,
        "white_room_miao_switch": False,
        "done_task_warming_switch": True,
    }

    DEFAULT_SCREEN_MONITOR = {
        "cap_prop_frame_width": 1920,
        "cap_prop_frame_height": 1080,
        "all_frame_sleep": 0.0,
        "game_real_time_sleep": 1.0,
        "get_frame_min_interval": 0.033,
        "opencl_umat_switch": True,
        "game_window_match_threshold": 0.75,
        "game_window_match_debug_window": True,
        "game_window_scan_top_ratio": 0.65,
        "game_window_max_candidates": 12,
        "minimap_detect_on_start": False,
        "minimap_window_scale": 3.0,
        "minimap_scan_top_ratio": 0.45,
        "minimap_border_white_lower": [170, 170, 170],
        "minimap_player_color": [84, 255, 255],
        "minimap_player_color_tolerance": 25,
        "minimap_player_min_pixels": 4,
        "minimap_min_width": 100,
        "minimap_min_height": 100,
        "minimap_max_width": 700,
        "minimap_max_height": 450,
        "rune_match_threshold": 0.75,
        "guilds_match_threshold": 0.75,
        "red_portal_match_diff_threshold": 10,
        "match_threshold": 0.6,
        "main_num_min": 10,
        "main_num_max": 220,
        "hp_num_min": 400,
        "hp_num_max": 5000,
        "all_num_min": 1,
        "all_num_max": 5000,
        "flame_wait_time": 1.5,
        "card_is_empty_threshold": 10,
    }

    def __init__(
        self,
        config_dir: str | Path = "config",
        main_config: str = "config.yaml",
        monitor_config: str = "screen_monitor.yaml",
    ):
        self._config_dir = Path(config_dir)
        self._main_path = self._config_dir / main_config
        self._monitor_path = self._config_dir / monitor_config
        self._data: Dict[str, Any] = {}

    # ---- public API ----

    def load(self) -> Dict[str, Any]:
        """加载并合并配置，返回完整配置字典。"""
        main = self._load_and_fix_yaml(self._main_path, self.DEFAULT_CONFIG)
        monitor = self._load_and_fix_yaml(self._monitor_path, self.DEFAULT_SCREEN_MONITOR)
        # 合并: monitor 覆盖 main 的同名键
        merged = dict(main)
        merged.update(monitor)
        self._data = merged
        return merged

    def get(self, key: str, default: Any = None) -> Any:
        """安全获取配置值。"""
        return self._data.get(key, default)

    def key_check(self, key: str) -> bool:
        """检查键是否存在。"""
        return key in self._data

    def items(self):
        """返回所有配置项。"""
        return self._data.items()

    # ---- internal ----

    @staticmethod
    def _load_and_fix_yaml(path: Path, defaults: Dict[str, Any]) -> Dict[str, Any]:
        """加载 YAML 并自动修正缺失键。

        1. 如果文件不存在，返回全部默认值
        2. 如果文件存在，加载后自动填充缺失的键
        3. 返回合并后的字典
        """
        if not path.exists():
            return dict(defaults)

        with open(path, "r", encoding="utf-8") as f:
            try:
                loaded = yaml.safe_load(f) or {}
            except yaml.YAMLError:
                loaded = {}

        # 自动填充缺失键
        result = dict(defaults)
        result.update(loaded)
        return result
