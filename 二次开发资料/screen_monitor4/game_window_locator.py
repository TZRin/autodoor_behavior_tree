"""
game_window_locator.py - 通过导航栏模板定位游戏窗体区域

当前用于 macOS MapleStory Worlds 窗口：匹配窗口左上角导航栏模板，
命中后把游戏识别框移动到该导航栏所在位置。

匹配策略：
    1. 先按 HSV 颜色分割查找 macOS 红/黄/绿交通灯圆点三连组合。
    2. 再在候选附近使用导航栏模板做局部彩色差异评分确认。

注意：不再用整张导航栏模板对全画面做 TM_CCOEFF_NORMED 取最高分。
该方法在低纹理/纯色区域会出现 1.0 假满分，容易把黑色背景当成命中。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np


class GameWindowLocator:
    """基于交通灯三连组合定位游戏窗口左上角。"""

    def __init__(self, base_dir: Path, config: Dict[str, Any], opencl_switch: bool = True):
        self._base_dir = base_dir
        self._opencl_switch = opencl_switch
        self._threshold = float(config.get("game_window_match_threshold", 0.75))
        self._scan_top_ratio = float(config.get("game_window_scan_top_ratio", 0.65))
        self._max_candidates = int(config.get("game_window_max_candidates", 12))

        self._template_path = base_dir / "template" / "navi_bar" / "mac_msworld.png"
        self._template = self._load_template(self._template_path)
        self._template_w = int(self._template.shape[1])
        self._template_h = int(self._template.shape[0])
        self._template_light_counts = self._count_traffic_lights(self._template)
        self._template_gray = cv2.cvtColor(self._template, cv2.COLOR_BGR2GRAY)
        self._template_light_centers = self._extract_template_light_centers()

    def locate(self, frame: np.ndarray, base_rect: Optional[Dict[str, int]]) -> Dict[str, Any]:
        """返回导航栏模板匹配诊断结果。

        即使分数低于阈值，也返回最高分候选，方便在画面和共享内存里 debug。
        """
        if base_rect is None:
            return self._empty_result("game_area_rect 未设置")

        try:
            base_w = int(base_rect.get("w", 0))
            base_h = int(base_rect.get("h", 0))
        except (TypeError, ValueError):
            return self._empty_result("game_area_rect 格式错误")
        if base_w <= 0 or base_h <= 0:
            return self._empty_result("game_area_rect 宽高无效")

        frame_bgr = frame if frame.ndim == 3 else cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
        if self._template_w > frame_bgr.shape[1] or self._template_h > frame_bgr.shape[0]:
            return self._empty_result("模板尺寸大于画面尺寸")

        best = self._find_best_candidate(frame_bgr)
        if best is None:
            return self._empty_result("未找到红/黄/绿交通灯三连组合")

        score, x, y, tw, th, scale, color_detail = best
        frame_h, frame_w = frame_bgr.shape[:2]
        template_rect = {"x": x, "y": y, "w": tw, "h": th}

        score_ok = score >= self._threshold
        matched = bool(score_ok)

        title_bar_height = th
        content_y = min(frame_h - 1, y + title_bar_height)
        rect = {
            "x": x,
            "y": content_y,
            "w": min(base_w, max(1, frame_w - x)),
            "h": min(base_h, max(1, frame_h - content_y)),
        }

        reason = None
        if not score_ok:
            reason = "导航栏局部确认分数低于阈值"

        return {
            "matched": matched,
            "rect": rect,
            "confidence": round(float(score), 4),
            "threshold": round(float(self._threshold), 4),
            "score_ok": bool(score_ok),
            "color_ok": True,
            "color_detail": color_detail,
            "scale": round(float(scale), 3),
            "title_bar_height": int(title_bar_height),
            "reason": reason,
            "template": str(self._template_path),
            "template_rect": template_rect,
            "best_rect": template_rect,
            "debug": self._build_debug_payload(
                frame_bgr, template_rect, float(score), matched, color_detail
            ),
        }

    def _empty_result(self, reason: str) -> Dict[str, Any]:
        return {
            "matched": False,
            "rect": None,
            "confidence": 0.0,
            "threshold": round(float(self._threshold), 4),
            "score_ok": False,
            "color_ok": False,
            "color_detail": None,
            "reason": reason,
            "template": str(self._template_path),
            "template_rect": None,
            "best_rect": None,
            "debug": None,
        }

    # ---- 交通灯候选定位 ----

    def _find_best_candidate(self, frame_bgr: np.ndarray):
        lights = self._find_traffic_light_blobs(frame_bgr)
        triples = self._build_light_triples(lights)
        if not triples:
            return None

        best = None
        for triple in triples[:self._max_candidates]:
            candidate = self._candidate_from_triple(frame_bgr, triple)
            if candidate is None:
                continue
            if best is None or candidate[0] > best[0]:
                best = candidate
        return best

    def _find_traffic_light_blobs(self, frame_bgr: np.ndarray) -> Dict[str, List[Dict[str, float]]]:
        scan_h = min(frame_bgr.shape[0], max(1, int(frame_bgr.shape[0] * self._scan_top_ratio)))
        roi = frame_bgr[:scan_h]
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)

        masks = {
            "red": cv2.bitwise_or(
                cv2.inRange(hsv, (0, 90, 90), (12, 255, 255)),
                cv2.inRange(hsv, (168, 90, 90), (179, 255, 255)),
            ),
            "yellow": cv2.inRange(hsv, (16, 80, 100), (38, 255, 255)),
            "green": cv2.inRange(hsv, (38, 60, 80), (90, 255, 255)),
        }

        blobs: Dict[str, List[Dict[str, float]]] = {}
        kernel = np.ones((3, 3), np.uint8)
        for color, mask in masks.items():
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
            num, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, 8)
            color_blobs: List[Dict[str, float]] = []
            for idx in range(1, num):
                area = int(stats[idx, cv2.CC_STAT_AREA])
                w = int(stats[idx, cv2.CC_STAT_WIDTH])
                h = int(stats[idx, cv2.CC_STAT_HEIGHT])
                if area < 12 or area > 2500 or w < 4 or h < 4:
                    continue
                ratio = w / max(1, h)
                if ratio < 0.45 or ratio > 2.2:
                    continue
                cx, cy = centroids[idx]
                color_blobs.append({
                    "x": float(cx),
                    "y": float(cy),
                    "w": float(w),
                    "h": float(h),
                    "area": float(area),
                    "color": color,
                })
            blobs[color] = sorted(color_blobs, key=lambda b: (b["y"], b["x"]))[:80]
        return blobs

    def _build_light_triples(self, lights: Dict[str, List[Dict[str, float]]]) -> List[Dict[str, Any]]:
        triples: List[Dict[str, Any]] = []
        reds = lights.get("red", [])
        yellows = lights.get("yellow", [])
        greens = lights.get("green", [])
        if not reds or not yellows or not greens:
            return []

        for red in reds:
            for yellow in yellows:
                dx_ry = yellow["x"] - red["x"]
                dy_ry = abs(yellow["y"] - red["y"])
                if dx_ry <= 5 or dy_ry > max(red["h"], yellow["h"], 8) * 0.9:
                    continue
                for green in greens:
                    dx_yg = green["x"] - yellow["x"]
                    dy_rg = abs(green["y"] - red["y"])
                    if dx_yg <= 5 or dy_rg > max(red["h"], yellow["h"], green["h"], 8) * 0.9:
                        continue
                    spacing = (dx_ry + dx_yg) / 2.0
                    if spacing < 8 or spacing > 42:
                        continue
                    if abs(dx_ry - dx_yg) > spacing * 0.5:
                        continue

                    radius = (red["w"] + yellow["w"] + green["w"] + red["h"] + yellow["h"] + green["h"]) / 12.0
                    expected_spacing = max(1.0, radius * 2.4)
                    scale = spacing / max(1.0, self._template_light_spacing())
                    geometry_error = (
                        abs(dx_ry - dx_yg) / spacing
                        + dy_ry / max(1.0, radius)
                        + dy_rg / max(1.0, radius)
                        + abs(spacing - expected_spacing) / max(1.0, expected_spacing)
                    )
                    triples.append({
                        "red": red,
                        "yellow": yellow,
                        "green": green,
                        "scale": float(scale),
                        "spacing": float(spacing),
                        "geometry_error": float(geometry_error),
                    })
        return sorted(triples, key=lambda t: (t["geometry_error"], t["red"]["y"], t["red"]["x"]))

    def _candidate_from_triple(self, frame_bgr: np.ndarray, triple: Dict[str, Any]):
        scale = float(triple["scale"])
        tw = max(1, int(round(self._template_w * scale)))
        th = max(1, int(round(self._template_h * scale)))
        if tw > frame_bgr.shape[1] or th > frame_bgr.shape[0]:
            return None

        red = triple["red"]
        tpl_red = self._template_light_centers["red"]
        x = int(round(red["x"] - tpl_red[0] * scale))
        y = int(round(red["y"] - tpl_red[1] * scale))
        x = max(0, min(frame_bgr.shape[1] - tw, x))
        y = max(0, min(frame_bgr.shape[0] - th, y))

        crop = frame_bgr[y:y + th, x:x + tw]
        tmpl = cv2.resize(self._template, (tw, th), interpolation=cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR)
        score = self._template_similarity(crop, tmpl)
        # 几何关系越标准，给一点加权；最终仍保持 0~1 分数。
        score = max(0.0, min(1.0, score - min(0.25, triple["geometry_error"] * 0.03)))

        color_detail = {
            "triple": {
                "red": {"x": round(red["x"], 1), "y": round(red["y"], 1)},
                "yellow": {"x": round(triple["yellow"]["x"], 1), "y": round(triple["yellow"]["y"], 1)},
                "green": {"x": round(triple["green"]["x"], 1), "y": round(triple["green"]["y"], 1)},
            },
            "scale": round(scale, 3),
            "spacing": round(float(triple["spacing"]), 2),
            "geometry_error": round(float(triple["geometry_error"]), 4),
        }
        return score, x, y, tw, th, scale, color_detail

    @staticmethod
    def _template_similarity(crop: np.ndarray, tmpl: np.ndarray) -> float:
        if crop.shape != tmpl.shape:
            return 0.0
        crop_lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB).astype(np.float32)
        tmpl_lab = cv2.cvtColor(tmpl, cv2.COLOR_BGR2LAB).astype(np.float32)
        diff = cv2.absdiff(crop_lab, tmpl_lab)
        mean_diff = float(np.mean(diff))
        return 1.0 - min(1.0, mean_diff / 90.0)

    @staticmethod
    def _count_traffic_lights(image: np.ndarray) -> Dict[str, int]:
        """统计图像中红/黄/绿三色像素数量（用于交通灯圆点校验）。"""
        if image is None or image.size == 0 or image.ndim != 3:
            return {"red": 0, "yellow": 0, "green": 0}

        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)

        red1 = cv2.inRange(hsv, (0, 120, 120), (10, 255, 255))
        red2 = cv2.inRange(hsv, (170, 120, 120), (179, 255, 255))
        red = cv2.bitwise_or(red1, red2)
        yellow = cv2.inRange(hsv, (18, 120, 120), (34, 255, 255))
        green = cv2.inRange(hsv, (40, 80, 80), (85, 255, 255))

        return {
            "red": int(cv2.countNonZero(red)),
            "yellow": int(cv2.countNonZero(yellow)),
            "green": int(cv2.countNonZero(green)),
        }

    def _extract_template_light_centers(self) -> Dict[str, Tuple[float, float]]:
        hsv = cv2.cvtColor(self._template, cv2.COLOR_BGR2HSV)
        masks = {
            "red": cv2.bitwise_or(
                cv2.inRange(hsv, (0, 90, 90), (12, 255, 255)),
                cv2.inRange(hsv, (168, 90, 90), (179, 255, 255)),
            ),
            "yellow": cv2.inRange(hsv, (16, 80, 100), (38, 255, 255)),
            "green": cv2.inRange(hsv, (38, 60, 80), (90, 255, 255)),
        }
        centers: Dict[str, Tuple[float, float]] = {}
        for color, mask in masks.items():
            moments = cv2.moments(mask)
            if moments["m00"] <= 0:
                centers[color] = (0.0, 0.0)
            else:
                centers[color] = (moments["m10"] / moments["m00"], moments["m01"] / moments["m00"])
        return centers

    def _template_light_spacing(self) -> float:
        red = self._template_light_centers["red"]
        yellow = self._template_light_centers["yellow"]
        green = self._template_light_centers["green"]
        return max(1.0, ((yellow[0] - red[0]) + (green[0] - yellow[0])) / 2.0)

    # ---- 调试可视化 ----

    def _build_debug_payload(
        self,
        frame: np.ndarray,
        best_rect: Dict[str, int],
        confidence: float,
        matched: bool,
        color_detail: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        x = best_rect["x"]
        y = best_rect["y"]
        w = best_rect["w"]
        h = best_rect["h"]
        x2 = min(frame.shape[1], x + w)
        y2 = min(frame.shape[0], y + h)
        crop = frame[y:y2, x:x2].copy()

        annotated = frame.copy()
        color = (0, 255, 0) if matched else (0, 165, 255)
        cv2.rectangle(annotated, (x, y), (x2, y2), color, 2)
        label = f"mac_msworld {confidence:.4f}/{self._threshold:.2f}"
        if color_detail and isinstance(color_detail.get("candidate"), dict):
            cand = color_detail["candidate"]
            label += f" RGB({cand.get('red',0)},{cand.get('green',0)},{cand.get('yellow',0)})"
        elif color_detail and isinstance(color_detail.get("triple"), dict):
            label += f" scale={color_detail.get('scale', 1.0)}"
        cv2.putText(
            annotated,
            label,
            (x, max(20, y - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            color,
            2,
        )
        max_preview_w = 960
        if annotated.shape[1] > max_preview_w:
            scale = max_preview_w / annotated.shape[1]
            annotated = cv2.resize(
                annotated,
                None,
                fx=scale,
                fy=scale,
                interpolation=cv2.INTER_AREA,
            )

        return {
            "template": self._template.copy(),
            "candidate_crop": crop,
            "annotated": annotated,
        }

    @staticmethod
    def _load_template(path: Path) -> np.ndarray:
        img_bytes = np.fromfile(str(path), dtype=np.uint8)
        image = cv2.imdecode(img_bytes, cv2.IMREAD_UNCHANGED)
        if image is None:
            raise FileNotFoundError(f"游戏窗口导航栏模板加载失败: {path}")
        if image.ndim == 3 and image.shape[2] == 4:
            image = cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)
        elif image.ndim == 2:
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        return image
