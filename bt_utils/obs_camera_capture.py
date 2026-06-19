"""OBS virtual camera capture used by OBS-specific nodes."""

from typing import Any, Dict, List, Optional, Tuple
import threading

from PIL import Image

from bt_utils.log_manager import LogManager


Region = Tuple[int, int, int, int]


def _to_int(value: Any, default: int, min_value: Optional[int] = None) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError):
        result = default

    if min_value is not None and result < min_value:
        return default
    return result


def parse_region(value: Any) -> Optional[Region]:
    if value in (None, "", []):
        return None

    if isinstance(value, str):
        parts = [part.strip() for part in value.split(",")]
    elif isinstance(value, (list, tuple)):
        parts = list(value)
    else:
        return None

    if len(parts) != 4:
        return None

    try:
        left, top, right, bottom = (int(part) for part in parts)
    except (TypeError, ValueError):
        return None

    if right <= left or bottom <= top:
        return None
    return left, top, right, bottom


def obs_config_from_node_config(node_config) -> Dict[str, Any]:
    return {
        "camera_index": _to_int(node_config.get("obs_camera_index", 0), 0, min_value=0),
        "width": _to_int(node_config.get("obs_width", 1920), 1920, min_value=1),
        "height": _to_int(node_config.get("obs_height", 1080), 1080, min_value=1),
        "fps": _to_int(node_config.get("obs_fps", 30), 30, min_value=1),
        "crop": parse_region(node_config.get("obs_crop", None)),
    }


class ObsCameraCapture:
    """Reusable OpenCV capture for OBS virtual camera frames."""

    _instance = None
    _instance_lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._instance_lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._cap = None
        self._config_key = None
        self._lock = threading.Lock()
        self._failure_count = 0
        self._last_error = ""

    def capture(self, config: Dict[str, Any], region: Optional[Region] = None) -> Optional[Image.Image]:
        with self._lock:
            if not self._ensure_capture(config):
                return None

            ok, frame = self._cap.read()
            if not ok or frame is None:
                self._record_failure("failed to read frame")
                return None

        image = self._frame_to_image(frame)
        image = self._crop_image(image, config.get("crop"))
        if image is None:
            return None
        return self._crop_image(image, region)

    def close(self) -> None:
        with self._lock:
            self._release_locked()

    release = close

    def _ensure_capture(self, config: Dict[str, Any]) -> bool:
        key = (
            config["camera_index"],
            config["width"],
            config["height"],
            config["fps"],
        )
        if self._cap is not None and self._config_key == key and self._cap.isOpened():
            return True

        self._release_locked()

        try:
            import cv2
        except ImportError as exc:
            self._record_failure(f"opencv unavailable: {exc}")
            return False

        cap = cv2.VideoCapture(config["camera_index"])
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, config["width"])
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config["height"])
        cap.set(cv2.CAP_PROP_FPS, config["fps"])
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        if not cap.isOpened():
            cap.release()
            self._record_failure(f"camera {config['camera_index']} not opened")
            return False

        self._cap = cap
        self._config_key = key
        self._failure_count = 0
        self._last_error = ""
        return True

    def _release_locked(self) -> None:
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
        self._cap = None
        self._config_key = None

    def _record_failure(self, message: str) -> None:
        self._failure_count += 1
        self._last_error = message
        if self._failure_count == 1 or self._failure_count % 30 == 0:
            LogManager.debug_print(f"[OBS_NODE_EXTENSION] OBS capture failed: {message}")

    @staticmethod
    def _frame_to_image(frame) -> Image.Image:
        import cv2

        if frame.ndim == 3 and frame.shape[2] == 4:
            frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2RGBA)
        elif frame.ndim == 3:
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        return Image.fromarray(frame)

    @staticmethod
    def _crop_image(image: Image.Image, region: Optional[Region]) -> Optional[Image.Image]:
        if not region:
            return image

        left, top, right, bottom = (int(value) for value in region)
        left = max(0, min(left, image.width))
        top = max(0, min(top, image.height))
        right = max(0, min(right, image.width))
        bottom = max(0, min(bottom, image.height))

        if right <= left or bottom <= top:
            LogManager.debug_print(f"[OBS_NODE_EXTENSION] invalid capture region: {region}")
            return None

        return image.crop((left, top, right, bottom))

    @staticmethod
    def probe_devices(max_index: int = 10) -> List[Dict[str, Any]]:
        devices = []
        try:
            import cv2
        except ImportError as exc:
            LogManager.debug_print(f"[OBS_NODE_EXTENSION] opencv unavailable: {exc}")
            return devices

        for index in range(max(0, int(max_index))):
            cap = cv2.VideoCapture(index)
            opened = cap.isOpened()
            first_frame = False
            width = 0
            height = 0
            if opened:
                ok, frame = cap.read()
                first_frame = bool(ok and frame is not None)
                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            cap.release()
            if opened:
                devices.append({
                    "index": index,
                    "width": width,
                    "height": height,
                    "first_frame": first_frame,
                })
        return devices
