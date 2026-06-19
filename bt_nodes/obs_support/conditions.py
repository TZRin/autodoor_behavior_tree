"""OBS-specific condition nodes."""

from bt_nodes.conditions.color import ColorConditionNode
from bt_nodes.conditions.image import ImageConditionNode
from bt_nodes.conditions.number import NumberConditionNode
from bt_nodes.conditions.ocr import OCRConditionNode
from bt_nodes.conditions.text_extract import TextExtractNode
from bt_utils.obs_camera_capture import (
    ObsCameraCapture,
    obs_config_from_node_config,
)


class OBSConditionMixin:
    """Capture screenshots from OBS camera while reusing normal condition logic."""

    def _get_region_image(self, context):
        try:
            region = self._get_effective_region(context)
            if hasattr(context, "has_obs_capture") and context.has_obs_capture():
                screenshot = context.get_screenshot(region)
                return screenshot

            config = obs_config_from_node_config(self.config)
            screenshot = ObsCameraCapture().capture(config, region)
            if getattr(context, "_screenshot", None) is None:
                context._screenshot = ObsCameraCapture().capture(config, None)
            return screenshot
        except Exception as e:
            from bt_utils.exception_handler import log_exception
            log_exception(e, f"{self.NODE_TYPE} '{self.name}' OBS截图失败")
            return None


class OBSImageConditionNode(OBSConditionMixin, ImageConditionNode):
    NODE_TYPE = "OBSImageConditionNode"


class OBSColorConditionNode(OBSConditionMixin, ColorConditionNode):
    NODE_TYPE = "OBSColorConditionNode"


class OBSOCRConditionNode(OBSConditionMixin, OCRConditionNode):
    NODE_TYPE = "OBSOCRConditionNode"


class OBSNumberConditionNode(OBSConditionMixin, NumberConditionNode):
    NODE_TYPE = "OBSNumberConditionNode"


class OBSTextExtractNode(OBSConditionMixin, TextExtractNode):
    NODE_TYPE = "OBSTextExtractNode"
