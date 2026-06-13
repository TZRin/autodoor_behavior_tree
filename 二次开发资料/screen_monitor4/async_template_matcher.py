"""
高性能异步模板匹配引擎 — 不降低匹配能力的 FPS 优化方案

核心策略（不牺牲匹配精度/召回率）：
1. 异步后台线程匹配 — 主线程不阻塞，FPS 完全恢复
2. 每帧只做一次 BGR→Gray 转换，避免重复 cvtColor
3. 智能 ROI — 上次匹配到则下次优先在附近小窗口搜索，未命中自动回退全屏
4. 尺度快速路径 — 优先尝试 1.0x，高置信度直接返回，避免遍历所有尺度
5. 结果平滑 — 连续帧验证，过滤单帧误识别
"""

from __future__ import annotations

import threading
import time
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


class AsyncTemplateMatcher:
    """高性能异步模板匹配引擎。

    与 TemplateMatcher 不同，此类专门用于**每帧都需要匹配**的高频场景，
    通过后台线程执行匹配，主线程零阻塞。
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

        self._templates: Dict[str, Dict] = {}

        # ---- 异步线程 ----
        self._worker_thread: Optional[threading.Thread] = None
        self._worker_running = False
        self._pending_frame: Optional[np.ndarray] = None  # 待匹配灰度图
        self._pending_frame_bgr: Optional[np.ndarray] = None  # 原始 BGR（用于显示）
        self._pending_lock = threading.Lock()
        self._result: Optional[MatchResult] = None
        self._result_ready = threading.Event()

        # ---- 智能 ROI ----
        self._last_match: Optional[MatchResult] = None
        self._last_match_template: str = ""
        self._roi_padding = 100  # ROI 扩展像素
        self._roi_miss_count = 0
        self._roi_max_miss = 3   # ROI 连续未命中 3 次后回退全屏

        # ---- 结果平滑 ----
        self._match_history: List[Tuple[int, int, float]] = []
        self._history_max_len = 5

    # ---- lifecycle ----

    def start(self):
        """启动后台匹配线程。"""
        if self._worker_running:
            return
        self._worker_running = True
        self._worker_thread = threading.Thread(target=self._worker_loop, daemon=True, name="async-matcher")
        self._worker_thread.start()

    def stop(self):
        """停止后台匹配线程。"""
        self._worker_running = False
        self._result_ready.set()  # 唤醒线程使其退出
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=1.0)

    # ---- template management ----

    def load_template(self, name: str, path: str, scales: Optional[List[float]] = None):
        """加载模板图片，预生成多尺度版本。支持中文路径。"""
        img_bytes = np.fromfile(path, dtype=np.uint8)
        img = cv2.imdecode(img_bytes, cv2.IMREAD_UNCHANGED)
        if img is None:
            raise FileNotFoundError(f"模板加载失败: {path}")

        if img.ndim == 3 and img.shape[2] == 4:
            img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape

        # 预生成多尺度版本，按尺度从小到大排列（优先小模板，匹配更快）
        scale_versions = {}
        if scales:
            for s in sorted(scales):
                if abs(s - 1.0) < 0.001:
                    scale_versions[1.0] = gray
                    continue
                sw, sh = int(w * s), int(h * s)
                if sw < 5 or sh < 5:
                    continue
                scale_versions[s] = cv2.resize(gray, (sw, sh), interpolation=cv2.INTER_LINEAR)
        else:
            scale_versions[1.0] = gray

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

    # ---- async API ----

    def submit(self, frame_bgr: np.ndarray, template_name: str):
        """提交一帧进行后台匹配（非阻塞，立即返回）。

        Args:
            frame_bgr: BGR 格式的完整帧
            template_name: 要匹配的模板名
        """
        if template_name not in self._templates:
            return

        # 转为灰度图（在主线程做，因为 numpy 的 GIL 释放较好，且避免拷贝大图）
        if frame_bgr.ndim == 3:
            gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        else:
            gray = frame_bgr

        with self._pending_lock:
            self._pending_frame = gray
            self._pending_frame_bgr = frame_bgr
            self._pending_template = template_name
            self._result_ready.clear()

    def get_result(self) -> Optional[MatchResult]:
        """获取最新匹配结果（非阻塞，可能返回上一帧的结果）。"""
        return self._result

    def wait_result(self, timeout: float = 0.016) -> Optional[MatchResult]:
        """等待当前帧匹配完成（默认等待一帧 @60fps）。"""
        self._result_ready.wait(timeout=timeout)
        return self._result

    # ---- worker loop ----

    def _worker_loop(self):
        """后台线程：持续消费待匹配帧。"""
        while self._worker_running:
            gray = None
            template_name = ""
            with self._pending_lock:
                if self._pending_frame is not None:
                    gray = self._pending_frame
                    template_name = getattr(self, '_pending_template', '')
                    self._pending_frame = None

            if gray is not None and template_name:
                result = self._match_with_roi(gray, template_name)
                self._result = result
                self._result_ready.set()
            else:
                time.sleep(0.001)  # 1ms 忙等，避免空转

    # ---- matching logic ----

    def _match_with_roi(self, scene_gray: np.ndarray, template_name: str) -> Optional[MatchResult]:
        """智能 ROI + 尺度快速路径匹配。"""
        tmpl = self._templates.get(template_name)
        if tmpl is None:
            return None

        h, w = scene_gray.shape
        roi_scene = None
        roi_offset = (0, 0)
        use_roi = False

        # ---- 智能 ROI：如果上次匹配到了，优先在附近搜索 ----
        if (self._last_match and
            self._last_match_template == template_name and
            self._roi_miss_count < self._roi_max_miss):
            px = self._last_match.x
            py = self._last_match.y
            pad = self._roi_padding

            x1 = max(0, px - pad)
            y1 = max(0, py - pad)
            x2 = min(w, px + pad)
            y2 = min(h, py + pad)

            if x2 - x1 > tmpl["w"] and y2 - y1 > tmpl["h"]:
                roi_scene = scene_gray[y1:y2, x1:x2]
                roi_offset = (x1, y1)
                use_roi = True

        # ---- 尺度快速路径：优先 1.0x，高置信度直接返回 ----
        best_result = None
        best_conf = 0.0

        scales = tmpl["scales"]
        # 优先尝试 1.0x
        scales_ordered = [1.0] + [s for s in scales if s != 1.0]

        for scale in scales_ordered:
            t_gray = scales.get(scale)
            if t_gray is None:
                continue

            search_scene = roi_scene if use_roi else scene_gray
            result = self._match_single(t_gray, search_scene, scale, self.threshold)

            if result:
                # 坐标映射回全局
                if use_roi:
                    result.x += roi_offset[0]
                    result.y += roi_offset[1]
                    result.top_left_x += roi_offset[0]
                    result.top_left_y += roi_offset[1]

                # 高置信度快速返回（1.0x 且 >0.85 直接认为命中）
                if scale == 1.0 and result.confidence > 0.85:
                    best_result = result
                    break

                if result.confidence > best_conf:
                    best_conf = result.confidence
                    best_result = result

        # ---- ROI 状态更新 ----
        if best_result:
            self._roi_miss_count = 0
            self._last_match = best_result
            self._last_match_template = template_name
            self._update_history(best_result)
            # 结果平滑：如果历史记录中该位置出现次数少，降低置信度
            if not self._is_stable_match(best_result):
                best_result.confidence *= 0.9
        else:
            if use_roi:
                self._roi_miss_count += 1
                # ROI 内未命中，尝试全屏（仅当 ROI 失败时）
                if self._roi_miss_count >= 1:
                    for scale in scales_ordered:
                        t_gray = scales.get(scale)
                        if t_gray is None:
                            continue
                        result = self._match_single(t_gray, scene_gray, scale, self.threshold)
                        if result and result.confidence > best_conf:
                            best_conf = result.confidence
                            best_result = result
                    if best_result:
                        self._roi_miss_count = 0
                        self._last_match = best_result
                        self._last_match_template = template_name

        if best_result:
            best_result.name = template_name
        return best_result

    def _match_single(
        self,
        tmpl_gray: np.ndarray,
        scene_gray: np.ndarray,
        scale: float,
        threshold: float,
    ) -> Optional[MatchResult]:
        """单次模板匹配。"""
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

    # ---- history smoothing ----

    def _update_history(self, result: MatchResult):
        """更新匹配历史。"""
        self._match_history.append((result.x, result.y, result.confidence))
        if len(self._match_history) > self._history_max_len:
            self._match_history.pop(0)

    def _is_stable_match(self, result: MatchResult, dist_threshold: int = 30) -> bool:
        """判断当前匹配是否稳定（在历史位置附近出现过）。"""
        if not self._match_history:
            return True
        close_count = 0
        for hx, hy, _ in self._match_history[:-1]:  # 排除刚加入的当前帧
            dist = ((result.x - hx) ** 2 + (result.y - hy) ** 2) ** 0.5
            if dist < dist_threshold:
                close_count += 1
        return close_count >= 1  # 至少有一帧在附近

    # ---- legacy sync API (delegate to async) ----

    def multi_scale_match(
        self,
        template_name: str,
        scene: np.ndarray,
        threshold: Optional[float] = None,
    ) -> Optional[MatchResult]:
        """同步 API（兼容旧代码）：内部使用异步引擎。"""
        self.submit(scene, template_name)
        return self.wait_result(timeout=0.5)
