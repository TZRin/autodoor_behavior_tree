"""
scene_manager.py — 场景生命周期管理器

职责：
    - 从 scene_list.json 加载/卸载场景
    - 调度所有激活场景的匹配任务
    - 管理独立窗口显示
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np

from .scene_instance import SceneInstance


class SceneManager:
    """场景生命周期管理器。"""

    def __init__(self, base_dir: Path, opencl_switch: bool = True):
        self._base_dir = base_dir
        self._opencl_switch = opencl_switch
        self._scenes: Dict[str, SceneInstance] = {}
        self._scene_list_path: Optional[Path] = None

    def load_scenes_from_data(self, scenes_data: list):
        """从内存数据加载所有场景。"""
        if not isinstance(scenes_data, list):
            return

        # 只增删，保留未变更的场景实例
        new_ids = set()
        for scene_cfg in scenes_data:
            if not isinstance(scene_cfg, dict):
                continue
            scene_id = str(scene_cfg.get("scene_id", ""))
            if not scene_id:
                continue
            new_ids.add(scene_id)

            if scene_id in self._scenes:
                # 简单处理：配置变更时重建
                old = self._scenes[scene_id]
                old.stop()

            instance = SceneInstance(
                scene_config=scene_cfg,
                base_dir=self._base_dir,
                opencl_switch=self._opencl_switch,
            )
            self._scenes[scene_id] = instance

        # 移除已不存在的场景
        for scene_id in list(self._scenes.keys()):
            if scene_id not in new_ids:
                self._scenes[scene_id].stop()
                del self._scenes[scene_id]

        print(f"[SceneManager] 已加载 {len(self._scenes)} 个场景")

    def process(self, frame: np.ndarray) -> List[Dict[str, Any]]:
        """执行一帧的所有场景匹配，返回结果列表。"""
        results: List[Dict[str, Any]] = []
        for scene in list(self._scenes.values()):
            scene_result = scene.process(frame)
            results.append(scene_result)

            # 独立窗口显示
            if scene.standalone_window:
                standalone_frame = scene.get_standalone_display(frame)
                if standalone_frame is not None:
                    window_name = f"scene_{scene.scene_id}"
                    cv2.imshow(window_name, standalone_frame)

        return results

    def stop_all(self):
        """停止所有场景。"""
        for scene in self._scenes.values():
            scene.stop()
        self._scenes.clear()
        cv2.destroyAllWindows()

    def get_scene_ids(self) -> List[str]:
        return list(self._scenes.keys())
