"""
scene_instance.py — 单个场景的运行时实例

职责：
    - 持有场景配置（ROI、阈值、灵敏度、独立窗口等）
    - 管理该场景下所有模板的异步匹配上下文
    - 按 trigger_interval 控制匹配频率
    - 聚合匹配结果
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np

from .scene_matcher import SceneMatcher


def _compute_effective_threshold(threshold: float, sensitivity: int) -> float:
    """灵敏度映射到有效阈值。"""
    return max(0.05, min(0.99, threshold * (1 - (sensitivity - 50) / 200)))


class SceneInstance:
    """单个场景的运行时实例。"""

    def __init__(
        self,
        scene_config: Dict[str, Any],
        base_dir: Path,
        opencl_switch: bool = True,
    ):
        self.scene_id = str(scene_config.get("scene_id", ""))
        self.scene_name = str(scene_config.get("scene_name", "未命名场景"))
        self.roi = scene_config.get("roi", {"x": 0, "y": 0, "w": 0, "h": 0})
        self.fullscreen = bool(scene_config.get("fullscreen", False))
        self.threshold = float(scene_config.get("threshold", 0.75))
        self.sensitivity = int(scene_config.get("sensitivity", 50))
        self.standalone_window = bool(scene_config.get("standalone_window", False))
        self.trigger_interval = float(scene_config.get("trigger_interval", 1.0))

        self.effective_threshold = _compute_effective_threshold(self.threshold, self.sensitivity)

        self._base_dir = base_dir
        self._opencl_switch = opencl_switch

        # 每个模板一个 SceneMatcher
        self._matchers: List[SceneMatcher] = []
        self._load_matchers(scene_config.get("templates", []))

        self._last_trigger_time = 0.0
        self._last_results: List[Dict[str, Any]] = []

    def _load_matchers(self, templates: List[Dict[str, Any]]):
        """为场景中每个模板初始化匹配器。"""
        for tmpl_cfg in templates:
            if not isinstance(tmpl_cfg, dict):
                continue
            rel_path = tmpl_cfg.get("path", "")
            if not rel_path:
                continue

            full_path = self._base_dir / rel_path
            if not full_path.exists():
                print(f"[SceneInstance] 模板文件不存在，跳过: {full_path}")
                continue

            matcher = SceneMatcher(
                template_path=str(full_path),
                template_name=Path(rel_path).stem,
                threshold=self.effective_threshold,
                opencl_switch=self._opencl_switch,
            )
            self._matchers.append(matcher)

    def should_trigger(self) -> bool:
        """根据触发间隔决定是否执行本次匹配。"""
        now = time.time()
        if now - self._last_trigger_time >= self.trigger_interval:
            self._last_trigger_time = now
            return True
        return False

    def process(self, frame: np.ndarray) -> Dict[str, Any]:
        """执行一次场景匹配，返回结构化结果。"""
        if not self.should_trigger():
            return self._build_result()

        # 裁剪 ROI（全屏模式不裁剪）
        roi = self.roi
        x, y, w, h = roi.get("x", 0), roi.get("y", 0), roi.get("w", 0), roi.get("h", 0)
        roi_frame = frame
        if not getattr(self, "fullscreen", False):
            if w > 0 and h > 0:
                fh, fw = frame.shape[:2]
                x1 = max(0, min(x, fw))
                y1 = max(0, min(y, fh))
                x2 = max(0, min(x + w, fw))
                y2 = max(0, min(y + h, fh))
                if x2 > x1 and y2 > y1:
                    roi_frame = frame[y1:y2, x1:x2]

        self._last_results = []
        for matcher in self._matchers:
            result = matcher.match(roi_frame)
            tmpl_result = {
                "path": matcher.template_path_rel,
                "matched": False,
                "x": 0,
                "y": 0,
                "width": 0,
                "height": 0,
                "confidence": 0.0,
                "scale": 1.0,
            }
            if result is not None:
                # 坐标映射回全局
                tmpl_result["matched"] = True
                tmpl_result["x"] = int(result.x + x)
                tmpl_result["y"] = int(result.y + y)
                tmpl_result["width"] = int(result.width)
                tmpl_result["height"] = int(result.height)
                tmpl_result["confidence"] = round(float(result.confidence), 4)
                tmpl_result["scale"] = round(float(result.scale), 4)
            self._last_results.append(tmpl_result)

        return self._build_result()

    def _build_result(self) -> Dict[str, Any]:
        return {
            "scene_id": self.scene_id,
            "scene_name": self.scene_name,
            "roi": self.roi,
            "templates": self._last_results,
        }

    def get_standalone_display(self, frame: np.ndarray) -> Optional[np.ndarray]:
        """为独立窗口准备显示画面（ROI 裁剪 + 匹配结果叠加）。"""
        if getattr(self, "fullscreen", False):
            display = frame.copy()
            x1, y1 = 0, 0
        else:
            roi = self.roi
            x, y, w, h = roi.get("x", 0), roi.get("y", 0), roi.get("w", 0), roi.get("h", 0)
            if w <= 0 or h <= 0:
                return None

            fh, fw = frame.shape[:2]
            x1 = max(0, min(x, fw))
            y1 = max(0, min(y, fh))
            x2 = max(0, min(x + w, fw))
            y2 = max(0, min(y + h, fh))
            if x2 <= x1 or y2 <= y1:
                return None
            display = frame[y1:y2, x1:x2].copy()

        for tmpl in self._last_results:
            if not tmpl.get("matched"):
                continue
            cx = tmpl.get("x", 0) - x1
            cy = tmpl.get("y", 0) - y1
            tw = int(tmpl.get("width", 0) * tmpl.get("scale", 1.0))
            th = int(tmpl.get("height", 0) * tmpl.get("scale", 1.0))
            if tw > 0 and th > 0:
                x1_rect = max(0, cx - tw // 2)
                y1_rect = max(0, cy - th // 2)
                x2_rect = min(display.shape[1], cx + tw // 2)
                y2_rect = min(display.shape[0], cy + th // 2)
                cv2.rectangle(display, (x1_rect, y1_rect), (x2_rect, y2_rect), (0, 0, 255), 2)
                conf = tmpl.get("confidence", 0.0)
                cv2.putText(display, f"{conf:.2f}", (x1_rect, y1_rect - 5),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 1)

        return display

    def stop(self):
        """停止该场景下所有匹配器。"""
        for matcher in self._matchers:
            matcher.stop()
