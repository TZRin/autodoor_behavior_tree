"""
minimap_detector.py - 小地图检测与玩家坐标定位

按 MapleStoryAutoLevelUp 的小地图组件复刻：
    1. 手动触发时，通过近白色边框连通域识别左上角小地图区域。
    2. 命中后持续裁剪该小地图区域，用 BGR 容差 + 连通域检测黄色玩家点。

不再依赖旧游戏版本的角标模板。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import cv2
import numpy as np


class MinimapDetector:
    """检测小地图位置，并返回人物在小地图内的实时坐标。"""

    def __init__(
        self,
        base_dir: Path,
        config: Dict[str, Any],
        opencl_switch: bool = True,
    ):
        self._base_dir = base_dir
        self._config = config
        self._opencl_switch = opencl_switch

        self._window_scale = float(config.get("minimap_window_scale", 3.0))
        self._min_width = int(config.get("minimap_min_width", 100))
        self._min_height = int(config.get("minimap_min_height", 100))
        self._max_width = int(config.get("minimap_max_width", 700))
        self._max_height = int(config.get("minimap_max_height", 450))
        self._scan_top_ratio = float(config.get("minimap_scan_top_ratio", 0.45))
        self._white_lower = np.array(config.get("minimap_border_white_lower", [170, 170, 170]), dtype=np.uint8)
        self._player_color = tuple(int(v) for v in config.get("minimap_player_color", [84, 255, 255]))
        self._player_tolerance = int(config.get("minimap_player_color_tolerance", 25))
        self._player_min_pixels = int(config.get("minimap_player_min_pixels", 4))
        self._last_rect: Optional[Dict[str, int]] = None
        self._last_shared_result: Dict[str, Any] = self._build_empty_result()

    @property
    def window_scale(self) -> float:
        return self._window_scale

    def detect(
        self,
        frame: np.ndarray,
        force_locate: bool = False,
        search_region: Optional[Dict[str, int]] = None,
    ) -> Dict[str, Any]:
        """检测当前帧小地图，并返回含 crop 的运行时结果。

        force_locate=True 时重新识别小地图边界；否则只用已缓存边界更新玩家点。
        search_region 指定时，仅在该矩形内搜索小地图（通常为 game_area）。
        """
        if force_locate:
            result = self._locate_minimap(frame, search_region=search_region)
            if result is None:
                self._last_rect = None
                self._last_shared_result = self._build_empty_result(reason="未找到近白色小地图边框")
                return {
                    **self._last_shared_result,
                    "crop": None,
                }
            rect, confidence = result
            self._last_rect = rect
        elif self._last_rect is None:
            return {
                **self._last_shared_result,
                "crop": None,
            }
        else:
            rect = self._last_rect
            confidence = float(self._last_shared_result.get("confidence", 1.0))

        x, y, w, h = rect["x"], rect["y"], rect["w"], rect["h"]
        if y + h > frame.shape[0] or x + w > frame.shape[1]:
            self._last_rect = None
            self._last_shared_result = self._build_empty_result(reason="小地图缓存区域超出画面")
            return {**self._last_shared_result, "crop": None}

        crop = frame[y : y + h, x : x + w].copy()
        player_position, player_details = self._detect_player(crop)
        player_position_abs = None
        if player_position is not None:
            player_position_abs = {
                "x": x + player_position["x"],
                "y": y + player_position["y"],
            }

        self._last_rect = rect
        self._last_shared_result = {
            "matched": True,
            "rect": rect,
            "char_position": player_position,
            "player_position": player_position,
            "player_position_abs": player_position_abs,
            "map_size": {"w": int(w), "h": int(h)},
            "ax_len": int(w),
            "ay_len": int(h),
            "player_confidence": round(float(player_details.get("score", 0.0)), 4),
            "player_details": player_details,
            "confidence": round(confidence, 4),
            "method": "white_border_bgr_player",
            "reason": None,
        }

        return {
            **self._last_shared_result,
            "crop": crop,
        }

    def get_shared_result(self) -> Dict[str, Any]:
        """返回可 JSON 序列化的小地图结果。"""
        return dict(self._last_shared_result)

    @staticmethod
    def _build_empty_result(reason: Optional[str] = None) -> Dict[str, Any]:
        return {
            "matched": False,
            "rect": None,
            "char_position": None,
            "player_position": None,
            "player_position_abs": None,
            "map_size": None,
            "ax_len": 0,
            "ay_len": 0,
            "player_confidence": 0.0,
            "player_details": None,
            "confidence": 0.0,
            "method": "white_border_bgr_player",
            "reason": reason,
        }

    def _locate_minimap(
        self,
        frame: np.ndarray,
        search_region: Optional[Dict[str, int]] = None,
    ) -> Optional[Tuple[Dict[str, int], float]]:
        """复刻 get_minimap_loc_size：通过近白色边框找小地图。"""
        frame_bgr = frame if frame.ndim == 3 else cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
        offset_x, offset_y = 0, 0
        search = frame_bgr

        if search_region:
            try:
                rx = int(search_region.get("x", 0))
                ry = int(search_region.get("y", 0))
                rw = int(search_region.get("w", 0))
                rh = int(search_region.get("h", 0))
            except (TypeError, ValueError):
                rx = ry = rw = rh = 0
            if rw > 0 and rh > 0:
                x2 = min(frame_bgr.shape[1], rx + rw)
                y2 = min(frame_bgr.shape[0], ry + rh)
                rx = max(0, min(rx, frame_bgr.shape[1] - 1))
                ry = max(0, min(ry, frame_bgr.shape[0] - 1))
                if x2 > rx and y2 > ry:
                    search = frame_bgr[ry:y2, rx:x2]
                    offset_x, offset_y = rx, ry

        if search_region and (offset_x != 0 or offset_y != 0 or search is not frame_bgr):
            # 已在 game_area 内，扫描整个游戏区域即可
            scan_h = search.shape[0]
        else:
            scan_h = min(search.shape[0], max(1, int(search.shape[0] * self._scan_top_ratio)))
        scan = search[:scan_h]

        mask_white = cv2.inRange(scan, self._white_lower, np.array([255, 255, 255], dtype=np.uint8))
        num_labels, _labels, stats, _centroids = cv2.connectedComponentsWithStats(mask_white, connectivity=8)

        candidates = []
        for i in range(1, num_labels):
            x0, y0, rw, rh, area = stats[i]
            if not self._is_valid_rect(int(rw), int(rh)):
                continue
            x1 = int(x0 + rw - 1)
            y1 = int(y0 + rh - 1)

            top_margin = scan[y0, x0:x0 + rw]
            bottom_margin = scan[y1, x0:x0 + rw]
            left_margin = scan[y0:y0 + rh, x0]
            right_margin = scan[y0:y0 + rh, x1]
            if not (
                np.all(np.all(top_margin >= self._white_lower, axis=1))
                and np.all(np.all(bottom_margin >= self._white_lower, axis=1))
                and np.all(np.all(left_margin >= self._white_lower, axis=1))
                and np.all(np.all(right_margin >= self._white_lower, axis=1))
            ):
                continue

            minimap_mask = np.any(scan[y0:y0 + rh, x0:x0 + rw] < self._white_lower, axis=2).astype(np.uint8)
            coords = cv2.findNonZero(minimap_mask)
            if coords is None:
                continue
            mx, my, mw, mh = cv2.boundingRect(coords)
            if not self._is_valid_rect(int(mw), int(mh)):
                continue
            rect = {
                "x": int(offset_x + x0 + mx + 1),
                "y": int(offset_y + y0 + my + 1),
                "w": int(max(1, mw - 2)),
                "h": int(max(1, mh - 2)),
            }
            # 小地图应位于游戏内容区左上，越靠左上越可信。
            local_x = rect["x"] - offset_x
            local_y = rect["y"] - offset_y
            score = 1.0 - min(0.4, (local_x + local_y) / 5000.0)
            candidates.append((rect, score, int(area)))

        if not candidates:
            return None
        rect, score, _ = max(candidates, key=lambda item: (item[1], item[2]))
        return rect, score

    def _detect_player(self, crop: np.ndarray) -> Tuple[Optional[Dict[str, int]], Dict[str, Any]]:
        """复刻 get_player_location_on_minimap：BGR 容差 + 连通域质心。"""
        details: Dict[str, Any] = {
            "match_count": 0,
            "component_area": 0,
            "score": 0.0,
            "method": "bgr_tolerance",
            "target_color": list(self._player_color),
            "tolerance": self._player_tolerance,
        }
        if crop is None or crop.size == 0:
            return None, details

        player_color = np.array(self._player_color, dtype=np.int16)
        lower_bgr = np.clip(player_color - self._player_tolerance, 0, 255).astype(np.uint8)
        upper_bgr = np.clip(player_color + self._player_tolerance, 0, 255).astype(np.uint8)
        mask = cv2.inRange(crop, lower_bgr, upper_bgr)
        coords = cv2.findNonZero(mask)
        details["match_count"] = 0 if coords is None else int(len(coords))
        if coords is None or len(coords) < self._player_min_pixels:
            return None, details

        num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
        candidates = []
        for i in range(1, num_labels):
            area = int(stats[i, cv2.CC_STAT_AREA])
            if area < self._player_min_pixels:
                continue
            x, y, w, h = (
                int(stats[i, cv2.CC_STAT_LEFT]),
                int(stats[i, cv2.CC_STAT_TOP]),
                int(stats[i, cv2.CC_STAT_WIDTH]),
                int(stats[i, cv2.CC_STAT_HEIGHT]),
            )
            if w > 16 or h > 16:
                continue
            component_pixels = crop[labels == i]
            avg_color = component_pixels.mean(axis=0)
            color_distance = float(np.linalg.norm(avg_color - player_color))
            compactness_penalty = abs(w - h)
            score = area - color_distance * 0.15 - compactness_penalty * 2
            candidates.append((score, area, centroids[i]))

        if not candidates:
            return None, details
        score, area, centroid = max(candidates, key=lambda item: item[0])
        details["component_area"] = int(area)
        details["score"] = float(max(0.0, score))
        return {"x": int(round(centroid[0])), "y": int(round(centroid[1]))}, details

    def _is_valid_rect(self, width: int, height: int) -> bool:
        return (
            self._min_width <= width <= self._max_width
            and self._min_height <= height <= self._max_height
        )
