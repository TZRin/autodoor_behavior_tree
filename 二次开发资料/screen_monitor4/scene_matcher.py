"""
scene_matcher.py — 单个模板的异步匹配器

职责：
    - 加载单个模板图片（含多尺度预生成）
    - 使用 AsyncTemplateMatcher 执行异步匹配
    - 对外提供同步 match(frame) 接口
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from .async_template_matcher import AsyncTemplateMatcher, MatchResult


class SceneMatcher:
    """单个模板的异步匹配器。"""

    def __init__(
        self,
        template_path: str,
        template_name: str,
        threshold: float = 0.75,
        opencl_switch: bool = True,
        scales: Optional[list] = None,
    ):
        self.template_path = template_path
        self.template_path_rel = template_path
        self.template_name = template_name
        self.threshold = threshold

        self._matcher = AsyncTemplateMatcher(
            threshold=threshold,
            match_algorithm=cv2.TM_CCOEFF_NORMED,
            opencl_switch=opencl_switch,
        )

        # 默认多尺度：竞品常用 scale 列表
        default_scales = [0.5, 0.75, 1.0, 1.25, 1.5]
        self._matcher.load_template(template_name, template_path, scales=scales or default_scales)
        self._matcher.start()

    def match(self, frame: np.ndarray) -> Optional[MatchResult]:
        """同步接口：提交一帧并等待匹配结果。"""
        if frame is None or frame.size == 0:
            return None

        self._matcher.submit(frame, self.template_name)
        return self._matcher.wait_result(timeout=0.5)

    def stop(self):
        """停止后台匹配线程。"""
        self._matcher.stop()
