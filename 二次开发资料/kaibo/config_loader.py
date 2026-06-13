"""
ConfigLoader — YAML 多层配置加载器

复刻自竞品 config_loader.py。
支持多层配置合并: 全局配置 → 地图专属配置 → 运行时覆盖。
包含 _load_and_fix_yaml 方法用于自动修正/填充缺失键。
"""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import yaml
except ImportError:
    yaml = None


class ConfigLoader:
    """YAML 配置加载器，支持多层配置合并和缺失键自动填充。"""

    def __init__(self, config_dir: str = "../config"):
        self.config_dir = Path(config_dir)
        self.yaml_config: Dict[str, Any] = {}

    def load(self, map_name: Optional[str] = None) -> Dict[str, Any]:
        """
        加载配置（按优先级合并）：
        1. 地图专属配置 config/<map>/config_ss.yaml
        2. 用户主配置 config/config.yaml
        3. 画面监控配置 config/screen_monitor.yaml
        4. 备用配置 config/configtt.yaml
        """
        config: Dict[str, Any] = {}

        # 最低优先级: 备用配置
        self._merge_file(config, self.config_dir / "configtt.yaml")

        # 画面监控配置
        self._merge_file(config, self.config_dir / "screen_monitor.yaml")

        # 用户主配置
        self._merge_file(config, self.config_dir / "config.yaml")

        # 最高优先级: 地图专属配置
        if map_name:
            map_config_path = self.config_dir / map_name / "config_ss.yaml"
            self._merge_file(config, map_config_path)
            map_sm_path = self.config_dir / map_name / "screen_monitor.yaml"
            self._merge_file(config, map_sm_path)

        self.yaml_config = config
        return config

    def _merge_file(self, target: Dict[str, Any], path: Path):
        """将 YAML 文件内容合并到 target（递归合并 dict）。"""
        if not path.exists():
            return
        data = self._load_yaml(path)
        if isinstance(data, dict):
            self._deep_merge(target, data)

    @staticmethod
    def _load_yaml(path: Path) -> Any:
        """加载单个 YAML 文件。"""
        if yaml is None:
            raise ImportError("PyYAML 未安装: pip install pyyaml")
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)

    @staticmethod
    def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]):
        """递归合并两个字典，override 优先级更高。"""
        for key, value in override.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                ConfigLoader._deep_merge(base[key], value)
            else:
                base[key] = value

    def _load_and_fix_yaml(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """
        自动修正/填充缺失的配置键，确保兼容性。
        返回修正后的配置副本。
        """
        fixed = dict(config)

        # 默认配置模板
        defaults = {
            "kaibo_priority": False,
            "control_mode": "manual",
            "game_real_time_sleep": 0.5,
            "tolerate_detect_time": 3.0,
            "come_ppl_trigger": False,
            "too_many_people_num": 3,
            "auto_lie": True,
            "auto_change_channel_interval": 300,
            "miaotx": False,
            "white_room_miao_switch": False,
            "ding_dong_wav_path": "../wav/ding_dong.wav",
            "portal_wav_path": "../wav/portal.wav",
            "warining_wav_path": "../wav/warining.wav",
            "rune_server_ip": "127.0.0.1",
            "rune_server_port": 18812,
            "lie_server_ip": "127.0.0.1",
            "lie_server_port": 15512,
            "master_resolution_x": 1920,
            "master_resolution_y": 1080,
            "resolution_x": 1920,
            "resolution_y": 1080,
            "ch9329_port": "",
            "show_window": True,
            "show_debug": False,
        }

        for key, default_value in defaults.items():
            if key not in fixed or fixed[key] is None:
                fixed[key] = default_value

        return fixed

    def get(self, key: str, default: Any = None) -> Any:
        """获取配置项。"""
        return self.yaml_config.get(key, default)

    def set(self, key: str, value: Any):
        """设置配置项（运行时覆盖）。"""
        self.yaml_config[key] = value
