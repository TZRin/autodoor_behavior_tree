"""
模板匹配引擎 — 多尺度 + 区域化 + OpenCL UMat 加速

竞品实现:
    - 支持多种匹配算法切换 (match_algorithm)
    - 多尺度匹配 (multi_scale_match): 预生成 scale 列表
    - 区域化匹配 (match_to_elements): 按 sector 分区搜索
    - OpenCL UMat 加速 (opencl_umat_switch)
    - 局部函数 find_best_multi_match 在多个候选中取最优
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np


@dataclass
class MatchResult:
    """单次匹配结果"""
    name: str
    x: int
    y: int
    confidence: float
    top_left_x: int = 0
    top_left_y: int = 0
    width: int = 0
    height: int = 0
    scale: float = 1.0


class TemplateMatcher:
    """多尺度、区域化模板匹配引擎。

    Parameters
    ----------
    threshold : float
        默认匹配阈值
    match_algorithm : int
        OpenCV matchTemplate 方法 (默认 TM_CCOEFF_NORMED)
    opencl_switch : bool
        是否启用 OpenCL UMat 加速
    """

    def __init__(
        self,
        threshold: float = 0.75,
        match_algorithm: int = cv2.TM_CCOEFF_NORMED,
        opencl_switch: bool = True,
    ):
        self.threshold = threshold
        self.match_algorithm = match_algorithm
        self.opencl_switch = opencl_switch
        self._templates: Dict[str, Dict] = {}  # name -> {img, gray, scales, w, h}

    # ---- template management ----

    def load_template(self, name: str, path: str, scales: Optional[List[float]] = None):
        """加载模板图片，预生成多尺度版本。支持中文路径。"""
        # OpenCV imread 不支持中文路径，使用 imdecode 替代
        img_bytes = np.fromfile(path, dtype=np.uint8)
        img = cv2.imdecode(img_bytes, cv2.IMREAD_UNCHANGED)
        if img is None:
            raise FileNotFoundError(f"模板加载失败: {path}")

        # 处理 BGRA (丢弃 Alpha)
        if img.ndim == 3 and img.shape[2] == 4:
            img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape

        # 预生成多尺度版本
        scale_versions = {1.0: gray}
        if scales:
            for s in scales:
                if abs(s - 1.0) < 0.001:
                    continue
                sw, sh = int(w * s), int(h * s)
                if sw < 5 or sh < 5:
                    continue
                scale_versions[s] = cv2.resize(gray, (sw, sh), interpolation=cv2.INTER_LINEAR)

        self._templates[name] = {
            "img": img,
            "gray": gray,
            "scales": scale_versions,
            "w": w,
            "h": h,
            "path": path,
        }

    def has_template(self, name: str) -> bool:
        return name in self._templates

    # ---- multi-scale matching ----

    def multi_scale_match(
        self,
        template_name: str,
        scene: np.ndarray,
        threshold: Optional[float] = None,
    ) -> Optional[MatchResult]:
        """对单个模板在多个尺度上匹配，返回最佳结果。"""
        tmpl = self._templates.get(template_name)
        if tmpl is None:
            return None

        th = threshold or self.threshold
        scene_gray = cv2.cvtColor(scene, cv2.COLOR_BGR2GRAY) if scene.ndim == 3 else scene

        best_result = None
        best_conf = 0.0

        for scale, t_gray in tmpl["scales"].items():
            result = self._match_single(t_gray, scene_gray, scale, th)
            if result and result.confidence > best_conf:
                best_conf = result.confidence
                best_result = result

        if best_result:
            best_result.name = template_name
        return best_result

    def find_best_multi_match(
        self,
        template_name: str,
        scene: np.ndarray,
        threshold: Optional[float] = None,
    ) -> List[MatchResult]:
        """查找所有满足阈值的多尺度匹配结果（去重后）。"""
        tmpl = self._templates.get(template_name)
        if tmpl is None:
            return []

        th = threshold or self.threshold
        scene_gray = cv2.cvtColor(scene, cv2.COLOR_BGR2GRAY) if scene.ndim == 3 else scene

        all_results: List[MatchResult] = []

        for scale, t_gray in tmpl["scales"].items():
            results = self._match_all(t_gray, scene_gray, scale, th)
            for r in results:
                r.name = template_name
                all_results.append(r)

        # 按置信度排序，简单去重（重叠区域取最优）
        all_results.sort(key=lambda x: x.confidence, reverse=True)
        filtered: List[MatchResult] = []
        for r in all_results:
            if not any(self._is_overlap(r, existing) for existing in filtered):
                filtered.append(r)
        return filtered

    # ---- sector-based matching ----

    def match_to_elements(
        self,
        template_name: str,
        scene: np.ndarray,
        sectors: List[Tuple[int, int, int, int]],
        threshold: Optional[float] = None,
    ) -> List[MatchResult]:
        """区域化匹配：在指定的多个 sector 中分别搜索。

        sectors: [(x, y, w, h), ...]  ROI 列表
        """
        results = []
        for sector in sectors:
            sx, sy, sw, sh = sector
            roi = scene[sy : sy + sh, sx : sx + sw]
            if roi.size == 0:
                continue
            result = self.multi_scale_match(template_name, roi, threshold)
            if result:
                # 坐标转换回全局
                result.x += sx
                result.y += sy
                result.top_left_x += sx
                result.top_left_y += sy
                results.append(result)
        return results

    # ---- internal ----

    def _match_single(
        self,
        tmpl_gray: np.ndarray,
        scene_gray: np.ndarray,
        scale: float,
        threshold: float,
    ) -> Optional[MatchResult]:
        """单次模板匹配，返回最佳结果或 None。"""
        th, tw = tmpl_gray.shape
        sh, sw = scene_gray.shape

        if tw > sw or th > sh:
            return None

        # OpenCL UMat 加速
        if self.opencl_switch and cv2.ocl.haveOpenCL():
            try:
                u_scene = cv2.UMat(scene_gray)
                u_tmpl = cv2.UMat(tmpl_gray)
                res = cv2.matchTemplate(u_scene, u_tmpl, self.match_algorithm).get()
            except Exception:
                res = cv2.matchTemplate(scene_gray, tmpl_gray, self.match_algorithm)
        else:
            res = cv2.matchTemplate(scene_gray, tmpl_gray, self.match_algorithm)

        _, max_val, _, max_loc = cv2.minMaxLoc(res)

        if max_val < threshold:
            return None

        return MatchResult(
            name="",
            x=max_loc[0] + tw // 2,
            y=max_loc[1] + th // 2,
            confidence=float(max_val),
            top_left_x=max_loc[0],
            top_left_y=max_loc[1],
            width=tw,
            height=th,
            scale=scale,
        )

    def _match_all(
        self,
        tmpl_gray: np.ndarray,
        scene_gray: np.ndarray,
        scale: float,
        threshold: float,
    ) -> List[MatchResult]:
        """单次模板匹配，返回所有满足阈值的结果。"""
        th, tw = tmpl_gray.shape
        sh, sw = scene_gray.shape

        if tw > sw or th > sh:
            return []

        if self.opencl_switch and cv2.ocl.haveOpenCL():
            try:
                u_scene = cv2.UMat(scene_gray)
                u_tmpl = cv2.UMat(tmpl_gray)
                res = cv2.matchTemplate(u_scene, u_tmpl, self.match_algorithm).get()
            except Exception:
                res = cv2.matchTemplate(scene_gray, tmpl_gray, self.match_algorithm)
        else:
            res = cv2.matchTemplate(scene_gray, tmpl_gray, self.match_algorithm)

        results = []
        loc = np.where(res >= threshold)
        for pt in zip(*loc[::-1]):
            conf = float(res[pt[1], pt[0]])
            results.append(
                MatchResult(
                    name="",
                    x=pt[0] + tw // 2,
                    y=pt[1] + th // 2,
                    confidence=conf,
                    top_left_x=pt[0],
                    top_left_y=pt[1],
                    width=tw,
                    height=th,
                    scale=scale,
                )
            )
        return results

    @staticmethod
    def _is_overlap(a: MatchResult, b: MatchResult, iou_threshold: float = 0.5) -> bool:
        """判断两个匹配结果是否重叠。"""
        ax1, ay1 = a.top_left_x, a.top_left_y
        ax2, ay2 = ax1 + a.width, ay1 + a.height
        bx1, by1 = b.top_left_x, b.top_left_y
        bx2, by2 = bx1 + b.width, by1 + b.height

        inter_w = max(0, min(ax2, bx2) - max(ax1, bx1))
        inter_h = max(0, min(ay2, by2) - max(ay1, by1))
        inter = inter_w * inter_h
        union = a.width * a.height + b.width * b.height - inter
        return (inter / (union + 1e-6)) > iou_threshold
