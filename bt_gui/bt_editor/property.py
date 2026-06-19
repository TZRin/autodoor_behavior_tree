from typing import Any, Callable, Dict, Optional, List
import os
import json
import threading

import customtkinter as ctk
import tkinter as tk
from tkinter import filedialog, messagebox

from ..theme import Theme
from .constants import CONDITION_NODES, ACTION_NODES, COMPOSITE_NODES, OBS_ACTION_NODES
from bt_utils.log_manager import LogManager


DEFAULT_CH9392_CONFIG_PATH = os.path.normpath(
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "config", "ch9392_default_commands.json")
)

OBS_CAPTURE_FIELDS = [
    {"key": "obs_camera_index", "label": "OBS摄像头索引", "type": "number", "min": 0, "default": 0},
    {"key": "obs_width", "label": "OBS宽度", "type": "number", "min": 1, "default": 1920},
    {"key": "obs_height", "label": "OBS高度", "type": "number", "min": 1, "default": 1080},
    {"key": "obs_fps", "label": "OBS帧率", "type": "number", "min": 1, "default": 30},
    {"key": "obs_crop", "label": "OBS裁剪(left,top,right,bottom)", "type": "text", "default": ""},
]

START_OBS_FIELDS = [
    {"key": "use_obs_work_region", "label": "设置OBS工作区域", "type": "bool", "default": False, "hide_if": {"field": "bind_window", "value": True}},
    *[
        {**field, "hide_if": {"field": "use_obs_work_region", "value": False}}
        for field in OBS_CAPTURE_FIELDS
    ],
    {"key": "obs_work_region", "label": "OBS工作区域(left,top,right,bottom)", "type": "obs_region", "hide_if": {"field": "use_obs_work_region", "value": False}},
]


NODE_CONFIG_SCHEMAS = {
    "OCRConditionNode": [
        {"key": "region_mode", "label": "区域选择方式", "type": "select", "options": ["fixed", "dynamic"], "display_names": {"fixed": "固定区域检测", "dynamic": "动态区域检测"}, "default": "fixed"},
        {"key": "region", "label": "检测区域", "type": "region", "hide_if": {"field": "region_mode", "value": "dynamic"}},
        {"key": "region_use_last_pos", "label": "锚点设置最近检测点", "type": "bool", "default": True, "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_anchor", "label": "位置变量名", "type": "text", "default": "", "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_offset", "label": "区域偏移量", "type": "region_offset", "default": [-50, -50, 50, 50], "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "keywords", "label": "关键词", "type": "text"},
        {"key": "language", "label": "语言", "type": "select", "options": ["简体中文", "English", "繁体中文"], "default": "简体中文"},
        {"key": "preprocess_mode", "label": "图像预处理", "type": "select", "options": ["默认", "复杂色彩", "自适应", "自动调优"], "default": "默认"},
        {"key": "search_direction", "label": "识别起点", "type": "select", "options": ["左上", "右上", "左下", "右下"], "default": "左上"},
        {"key": "position_key", "label": "位置变量名", "type": "text", "default": ""},
        {"key": "offset", "label": "坐标偏移", "type": "offset"},
    ],
    "ImageConditionNode": [
        {"key": "region_mode", "label": "区域选择方式", "type": "select", "options": ["fixed", "dynamic"], "display_names": {"fixed": "固定区域检测", "dynamic": "动态区域检测"}, "default": "fixed"},
        {"key": "region", "label": "检测区域", "type": "region", "hide_if": {"field": "region_mode", "value": "dynamic"}},
        {"key": "region_use_last_pos", "label": "锚点设置最近检测点", "type": "bool", "default": True, "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_anchor", "label": "位置变量名", "type": "text", "default": "", "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_offset", "label": "区域偏移量", "type": "region_offset", "default": [-50, -50, 50, 50], "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "template_path", "label": "模板路径", "type": "screenshot", "width": 120, "filetypes": [("图像文件", "*.png *.jpg *.jpeg *.bmp"), ("所有文件", "*.*")]},
        {"key": "threshold", "label": "匹配阈值(%)", "type": "number", "min": 0, "max": 100, "default": 80},
        {"key": "position_key", "label": "位置变量名", "type": "text", "default": ""},
        {"key": "offset", "label": "坐标偏移", "type": "offset"},
    ],
    "ColorConditionNode": [
        {"key": "region_mode", "label": "区域选择方式", "type": "select", "options": ["fixed", "dynamic"], "display_names": {"fixed": "固定区域检测", "dynamic": "动态区域检测"}, "default": "fixed"},
        {"key": "region", "label": "检测区域", "type": "region", "hide_if": {"field": "region_mode", "value": "dynamic"}},
        {"key": "region_use_last_pos", "label": "锚点设置最近检测点", "type": "bool", "default": True, "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_anchor", "label": "位置变量名", "type": "text", "default": "", "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_offset", "label": "区域偏移量", "type": "region_offset", "default": [-50, -50, 50, 50], "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "target_color", "label": "目标颜色", "type": "color"},
        {"key": "tolerance", "label": "容差", "type": "number", "min": 0, "max": 100, "default": 10},
        {"key": "min_pixels", "label": "最小像素数", "type": "number", "min": 1, "default": 1},
        {"key": "position_key", "label": "位置变量名", "type": "text", "default": ""},
        {"key": "offset", "label": "坐标偏移", "type": "offset"},
    ],
    "NumberConditionNode": [
        {"key": "region_mode", "label": "区域选择方式", "type": "select", "options": ["fixed", "dynamic"], "display_names": {"fixed": "固定区域检测", "dynamic": "动态区域检测"}, "default": "fixed"},
        {"key": "region", "label": "检测区域", "type": "region", "hide_if": {"field": "region_mode", "value": "dynamic"}},
        {"key": "region_use_last_pos", "label": "锚点设置最近检测点", "type": "bool", "default": True, "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_anchor", "label": "位置变量名", "type": "text", "default": "", "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_offset", "label": "区域偏移量", "type": "region_offset", "default": [-50, -50, 50, 50], "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "preprocess_mode", "label": "图像预处理", "type": "select", "options": ["默认", "复杂色彩", "自适应", "自动调优"], "default": "默认"},
        {"key": "extract_mode", "label": "提取模式", "type": "select", "options": ["无规则", "x/y", "自定义"], "default": "无规则"},
        {"key": "extract_pattern", "label": "自定义模式", "type": "text", "hide_if": {"field": "extract_mode", "value": ["无规则", "x/y"]}},
        {"key": "compare_mode", "label": "比较模式", "type": "select", "options": ["<", "<=", ">", ">=", "==", "!="], "default": "=="},
        {"key": "threshold", "label": "比较值", "type": "number", "default": 0},
        {"key": "min_confidence", "label": "置信度阈值(%)", "type": "number", "min": 0, "max": 100, "default": 50},
        {"key": "search_direction", "label": "识别起点", "type": "select", "options": ["左上", "右上", "左下", "右下"], "default": "左上"},
        {"key": "value_key", "label": "值变量名", "type": "text", "default": "last_number_value"},
        {"key": "position_key", "label": "位置变量名", "type": "text", "default": ""},
        {"key": "offset", "label": "坐标偏移", "type": "offset"},
    ],
    "VariableConditionNode": {
        "variable_name": {
            "type": "text",
            "label": "变量名",
            "default": ""
        },
        "operator": {
            "type": "select",
            "label": "运算符",
            "options": ["==", "!=", ">", ">=", "<", "<=", "exists", "not_exists"],
            "display_names": {
                "==": "等于",
                "!=": "不等于",
                ">": "大于",
                ">=": "大于等于",
                "<": "小于",
                "<=": "小于等于",
                "exists": "存在",
                "not_exists": "不存在"
            },
            "default": "=="
        },
        "compare_type": {
            "type": "select",
            "label": "比较值类型",
            "options": ["constant", "variable"],
            "display_names": {
                "constant": "常量值",
                "variable": "变量名"
            },
            "default": "constant",
            "hide_if": {"field": "operator", "value": ["exists", "not_exists"]}
        },
        "compare_value": {
            "type": "text",
            "label": "比较值",
            "default": "",
            "hide_if": [
                {"field": "operator", "value": ["exists", "not_exists"]},
                {"field": "compare_type", "value": "variable"}
            ]
        },
        "compare_variable": {
            "type": "variable_select",
            "label": "比较变量",
            "default": "",
            "hide_if": [
                {"field": "compare_type", "value": "constant"},
                {"field": "operator", "value": ["exists", "not_exists"]}
            ]
        }
    },
    "KeyPressNode": [
        {"key": "key", "label": "按键", "type": "key"},
        {"key": "action", "label": "动作", "type": "select", "options": ["press", "down", "up"], "default": "press"},
        {"key": "duration", "label": "按住时长(ms)", "type": "number", "default": 100, "hide_if": {"field": "action", "value": ["down", "up"]}},
        {"key": "duration_random", "label": "时长随机范围(±ms)", "type": "number", "min": 0, "default": 0, "hide_if": {"field": "action", "value": ["down", "up"]}},
    ],
    "MouseClickNode": [
        {"key": "button", "label": "按钮", "type": "select", "options": ["left", "right", "middle"], "default": "left"},
        {"key": "action", "label": "动作", "type": "select", "options": ["press", "down", "up"], "default": "press"},
        {"key": "duration", "label": "按住时长(ms)", "type": "number", "default": 100, "hide_if": {"field": "action", "value": ["down", "up"]}},
        {"key": "duration_random", "label": "时长随机范围(±ms)", "type": "number", "min": 0, "default": 0, "hide_if": {"field": "action", "value": ["down", "up"]}},
        {"key": "position", "label": "位置", "type": "position"},
        {"key": "use_blackboard", "label": "点击最近检测点", "type": "bool", "default": False},
        {"key": "position_key", "label": "位置变量名", "type": "text", "default": ""},
        {"key": "click_count", "label": "点击次数(-1无限)", "type": "number", "min": -1, "max": 10, "default": 1},
        {"key": "click_interval", "label": "点击间隔(ms)", "type": "number", "default": 100},
        {"key": "click_interval_random", "label": "间隔随机范围(±ms)", "type": "number", "min": 0, "default": 0},
        {"key": "x_float", "label": "X坐标随机范围(±px)", "type": "number", "min": 0, "default": 0},
        {"key": "y_float", "label": "Y坐标随机范围(±px)", "type": "number", "min": 0, "default": 0},
    ],
    "MouseMoveNode": [
        {"key": "position", "label": "起点位置", "type": "position"},
        {"key": "use_blackboard", "label": "起点使用最近检测点", "type": "bool", "default": False},
        {"key": "position_key", "label": "起点黑板变量名", "type": "text", "default": ""},
        {"key": "move_type", "label": "操作类型", "type": "select", "options": ["移动", "拖拽"], "default": "移动"},
        {"key": "drag_button", "label": "拖拽按键", "type": "select", "options": ["left", "right", "middle"], "default": "left", "hide_if": {"field": "move_type", "value": "移动"}},
        {"key": "relative", "label": "增量移动", "type": "bool", "default": False},
        {"key": "offset", "label": "增量值", "type": "offset", "hide_if": {"field": "relative", "value": False}},
        {"key": "end_position", "label": "终点", "type": "position", "hide_if": {"field": "relative", "value": True}},
        {"key": "use_blackboard_end", "label": "终点使用最近检测点", "type": "bool", "default": False, "hide_if": {"field": "relative", "value": True}},
        {"key": "position_key_end", "label": "终点黑板变量名", "type": "text", "default": "", "hide_if": {"field": "relative", "value": True}},
        {"key": "move_duration", "label": "移动时长(ms)", "type": "number", "default": 0},
        {"key": "move_duration_random", "label": "移动时长随机范围(±ms)", "type": "number", "min": 0, "default": 0},
        {"key": "x_float", "label": "X坐标随机范围(±px)", "type": "number", "min": 0, "default": 0},
        {"key": "y_float", "label": "Y坐标随机范围(±px)", "type": "number", "min": 0, "default": 0},
    ],
    "MouseScrollNode": [
        {"key": "distance", "label": "滚动距离", "type": "number", "default": 5},
        {"key": "clicks", "label": "滚动次数", "type": "number", "default": 1},
        {"key": "direction", "label": "滚动方向", "type": "select", "options": ["向上", "向下", "向左", "向右"], "default": "向上"},
    ],
    "DelayNode": [
        {"key": "duration_ms", "label": "延时时长(ms)", "type": "number", "default": 1000},
        {"key": "duration_ms_random", "label": "延时随机范围(±ms)", "type": "number", "min": 0, "default": 0},
    ],
    "SetVariableNode": {
        "variable_name": {
            "type": "text",
            "label": "变量名",
            "default": ""
        },
        "operation": {
            "type": "select",
            "label": "操作",
            "options": ["set", "increment", "delete"],
            "display_names": {
                "set": "赋值",
                "increment": "递增",
                "delete": "删除"
            },
            "default": "set"
        },
        "value_type": {
            "type": "select",
            "label": "赋值方式",
            "options": ["constant", "variable"],
            "display_names": {
                "constant": "常量值",
                "variable": "变量名"
            },
            "default": "constant",
            "hide_if": [
                {"field": "operation", "value": ["increment", "delete"]}
            ]
        },
        "value": {
            "type": "text",
            "label": "常量值",
            "default": "",
            "hide_if": [
                {"field": "operation", "value": "delete"},
                {"field": "value_type", "value": "variable"}
            ]
        },
        "source_variable": {
            "type": "variable_select",
            "label": "来源变量",
            "default": "",
            "hide_if": [
                {"field": "value_type", "value": "constant"},
                {"field": "operation", "value": ["increment", "delete"]}
            ]
        }
    },
    "ScriptNode": [
        {"key": "script_path", "label": "脚本路径", "type": "file", "width": 120, "filetypes": [("所有文件", "*.*")]},
        {"key": "convert_coords", "label": "", "type": "script_convert"},
        {"key": "loop", "label": "循环执行", "type": "bool", "default": False},
    ],
    "CodeNode": [
        {"key": "code_path", "label": "代码路径", "type": "file", "width": 120, "filetypes": [("所有文件", "*.*")]},
        {"key": "code_type", "label": "代码类型", "type": "select", "options": ["auto", "python", "batch", "powershell"], "default": "auto"},
        {"key": "args", "label": "命令行参数", "type": "text"},
        {"key": "wait_complete", "label": "等待执行完成", "type": "bool", "default": True},
    ],
    "AlarmNode": [
        {"key": "sound_path", "label": "音频文件", "type": "file", "width": 120, "filetypes": [("所有文件", "*.*")]},
        {"key": "volume", "label": "音量(0-100,空用全局)", "type": "number", "min": 0, "max": 100, "default": 70},
        {"key": "wait_complete", "label": "等待播放完成", "type": "bool", "default": True},
    ],
    "StartTreeNode": [
        {"key": "target_tree", "label": "目标行为树", "type": "tree_select", "default": ""},
        {"key": "sound_path", "label": "启动音效", "type": "file", "width": 120, "filetypes": [("音频文件", "*.mp3 *.wav *.ogg"), ("所有文件", "*.*")]},
        {"key": "volume", "label": "音量(0-100)", "type": "number", "min": 0, "max": 100, "default": 70},
    ],
    "StopTreeNode": [
        {"key": "target_tree", "label": "目标行为树", "type": "tree_select", "default": ""},
        {"key": "sound_path", "label": "停止音效", "type": "file", "width": 120, "filetypes": [("音频文件", "*.mp3 *.wav *.ogg"), ("所有文件", "*.*")]},
        {"key": "volume", "label": "音量(0-100)", "type": "number", "min": 0, "max": 100, "default": 70},
    ],
    "TextInputNode": [
        {"key": "input_mode", "label": "输入模式", "type": "select", "options": ["文本提取值", "预设文本", "文件"], "default": "文本提取值"},
        {"key": "preset_texts", "label": "预设文本(每行一条)", "type": "text_list", "hide_if": {"field": "input_mode", "value": ["文本提取值", "文件"]}},
        {"key": "execution_mode", "label": "执行模式", "type": "select", "options": ["顺序", "随机"], "default": "顺序", "hide_if": {"field": "input_mode", "value": ["文本提取值", "文件"]}},
        {"key": "blackboard_key", "label": "黑板变量名", "type": "text", "default": "last_extracted_text", "hide_if": {"field": "input_mode", "value": ["预设文本", "文件"]}},
        {"key": "file_path", "label": "文件路径", "type": "file", "width": 120, "filetypes": [("文本文件", "*.txt"), ("所有文件", "*.*")], "hide_if": {"field": "input_mode", "value": ["文本提取值", "预设文本"]}},
        {"key": "input_delay", "label": "输入间隔(ms)", "type": "number", "min": 0, "default": 0},
        {"key": "clear_before_input", "label": "输入前清空", "type": "bool", "default": False},
        {"key": "save_input_text", "label": "保存输入文本", "type": "bool", "default": False},
        {"key": "output_key", "label": "输出变量名", "type": "text", "default": "last_input_text", "hide_if": {"field": "save_input_text", "value": False}},
    ],
    "TextExtractNode": [
        {"key": "region_mode", "label": "区域选择方式", "type": "select", "options": ["fixed", "dynamic"], "display_names": {"fixed": "固定区域检测", "dynamic": "动态区域检测"}, "default": "fixed"},
        {"key": "region", "label": "检测区域", "type": "region", "hide_if": {"field": "region_mode", "value": "dynamic"}},
        {"key": "region_use_last_pos", "label": "锚点设置最近检测点", "type": "bool", "default": True, "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_anchor", "label": "位置变量名", "type": "text", "default": "", "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_offset", "label": "区域偏移量", "type": "region_offset", "default": [-50, -50, 50, 50], "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "extract_mode", "label": "提取模式", "type": "select", "options": ["all", "keywords"], "default": "all"},
        {"key": "keywords", "label": "关键词", "type": "text", "hide_if": {"field": "extract_mode", "value": "all"}},
        {"key": "language", "label": "语言", "type": "select", "options": ["简体中文", "English", "繁体中文"], "default": "简体中文"},
        {"key": "preprocess_mode", "label": "图像预处理", "type": "select", "options": ["默认", "复杂色彩", "自适应", "自动调优"], "default": "默认"},
        {"key": "output_key", "label": "输出变量名", "type": "text", "default": "last_extracted_text"},
        {"key": "save_all_text", "label": "保存全部文本", "type": "bool", "default": False},
        {"key": "all_text_key", "label": "全部文本变量名", "type": "text", "default": "all_ocr_text", "hide_if": {"field": "save_all_text", "value": False}},
        {"key": "save_position", "label": "保存位置", "type": "bool", "default": True},
        {"key": "position_key", "label": "位置变量名", "type": "text", "default": ""},
        {"key": "offset", "label": "坐标偏移", "type": "offset"},
    ],
    # OBS_NODE_EXTENSION: OBS nodes keep OBS camera settings on each node.
    "OBSImageConditionNode": OBS_CAPTURE_FIELDS + [
        {"key": "region_mode", "label": "OBS区域选择方式", "type": "select", "options": ["fixed", "dynamic"], "display_names": {"fixed": "固定OBS区域检测", "dynamic": "动态OBS区域检测"}, "default": "fixed"},
        {"key": "region", "label": "OBS检测区域(left,top,right,bottom)", "type": "obs_region", "hide_if": {"field": "region_mode", "value": "dynamic"}},
        {"key": "region_use_last_pos", "label": "锚点设置最近检测点", "type": "bool", "default": True, "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_anchor", "label": "位置变量名", "type": "text", "default": "", "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_offset", "label": "OBS区域偏移量(left,top,right,bottom)", "type": "coord4", "default": [-50, -50, 50, 50], "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "template_path", "label": "OBS模板路径", "type": "obs_screenshot", "width": 120, "filetypes": [("图像文件", "*.png *.jpg *.jpeg *.bmp"), ("所有文件", "*.*")]},
        {"key": "threshold", "label": "匹配阈值(%)", "type": "number", "min": 0, "max": 100, "default": 80},
        {"key": "position_key", "label": "位置变量名", "type": "text", "default": ""},
        {"key": "offset", "label": "坐标偏移", "type": "offset"},
    ],
    "OBSColorConditionNode": OBS_CAPTURE_FIELDS + [
        {"key": "region_mode", "label": "OBS区域选择方式", "type": "select", "options": ["fixed", "dynamic"], "display_names": {"fixed": "固定OBS区域检测", "dynamic": "动态OBS区域检测"}, "default": "fixed"},
        {"key": "region", "label": "OBS检测区域(left,top,right,bottom)", "type": "obs_region", "hide_if": {"field": "region_mode", "value": "dynamic"}},
        {"key": "region_use_last_pos", "label": "锚点设置最近检测点", "type": "bool", "default": True, "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_anchor", "label": "位置变量名", "type": "text", "default": "", "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_offset", "label": "OBS区域偏移量(left,top,right,bottom)", "type": "coord4", "default": [-50, -50, 50, 50], "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "target_color", "label": "目标颜色", "type": "color"},
        {"key": "tolerance", "label": "容差", "type": "number", "min": 0, "max": 100, "default": 10},
        {"key": "min_pixels", "label": "最小像素数", "type": "number", "min": 1, "default": 1},
        {"key": "position_key", "label": "位置变量名", "type": "text", "default": ""},
        {"key": "offset", "label": "坐标偏移", "type": "offset"},
    ],
    "OBSOCRConditionNode": OBS_CAPTURE_FIELDS + [
        {"key": "region_mode", "label": "OBS区域选择方式", "type": "select", "options": ["fixed", "dynamic"], "display_names": {"fixed": "固定OBS区域检测", "dynamic": "动态OBS区域检测"}, "default": "fixed"},
        {"key": "region", "label": "OBS检测区域(left,top,right,bottom)", "type": "obs_region", "hide_if": {"field": "region_mode", "value": "dynamic"}},
        {"key": "region_use_last_pos", "label": "锚点设置最近检测点", "type": "bool", "default": True, "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_anchor", "label": "位置变量名", "type": "text", "default": "", "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_offset", "label": "OBS区域偏移量(left,top,right,bottom)", "type": "coord4", "default": [-50, -50, 50, 50], "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "keywords", "label": "关键词", "type": "text"},
        {"key": "language", "label": "语言", "type": "select", "options": ["简体中文", "English", "繁体中文"], "default": "简体中文"},
        {"key": "preprocess_mode", "label": "图像预处理", "type": "select", "options": ["默认", "复杂色彩", "自适应", "自动调优"], "default": "默认"},
        {"key": "search_direction", "label": "识别起点", "type": "select", "options": ["左上", "右上", "左下", "右下"], "default": "左上"},
        {"key": "position_key", "label": "位置变量名", "type": "text", "default": ""},
        {"key": "offset", "label": "坐标偏移", "type": "offset"},
    ],
    "OBSNumberConditionNode": OBS_CAPTURE_FIELDS + [
        {"key": "region_mode", "label": "OBS区域选择方式", "type": "select", "options": ["fixed", "dynamic"], "display_names": {"fixed": "固定OBS区域检测", "dynamic": "动态OBS区域检测"}, "default": "fixed"},
        {"key": "region", "label": "OBS检测区域(left,top,right,bottom)", "type": "obs_region", "hide_if": {"field": "region_mode", "value": "dynamic"}},
        {"key": "region_use_last_pos", "label": "锚点设置最近检测点", "type": "bool", "default": True, "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_anchor", "label": "位置变量名", "type": "text", "default": "", "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_offset", "label": "OBS区域偏移量(left,top,right,bottom)", "type": "coord4", "default": [-50, -50, 50, 50], "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "preprocess_mode", "label": "图像预处理", "type": "select", "options": ["默认", "复杂色彩", "自适应", "自动调优"], "default": "默认"},
        {"key": "extract_mode", "label": "提取模式", "type": "select", "options": ["无规则", "x/y", "自定义"], "default": "无规则"},
        {"key": "extract_pattern", "label": "自定义模式", "type": "text", "hide_if": {"field": "extract_mode", "value": ["无规则", "x/y"]}},
        {"key": "compare_mode", "label": "比较模式", "type": "select", "options": ["<", "<=", ">", ">=", "==", "!="], "default": "=="},
        {"key": "threshold", "label": "比较值", "type": "number", "default": 0},
        {"key": "min_confidence", "label": "置信度阈值(%)", "type": "number", "min": 0, "max": 100, "default": 50},
        {"key": "search_direction", "label": "识别起点", "type": "select", "options": ["左上", "右上", "左下", "右下"], "default": "左上"},
        {"key": "value_key", "label": "值变量名", "type": "text", "default": "last_number_value"},
        {"key": "position_key", "label": "位置变量名", "type": "text", "default": ""},
        {"key": "offset", "label": "坐标偏移", "type": "offset"},
    ],
    "OBSTextExtractNode": OBS_CAPTURE_FIELDS + [
        {"key": "region_mode", "label": "OBS区域选择方式", "type": "select", "options": ["fixed", "dynamic"], "display_names": {"fixed": "固定OBS区域检测", "dynamic": "动态OBS区域检测"}, "default": "fixed"},
        {"key": "region", "label": "OBS检测区域(left,top,right,bottom)", "type": "obs_region", "hide_if": {"field": "region_mode", "value": "dynamic"}},
        {"key": "region_use_last_pos", "label": "锚点设置最近检测点", "type": "bool", "default": True, "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_anchor", "label": "位置变量名", "type": "text", "default": "", "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "region_offset", "label": "OBS区域偏移量(left,top,right,bottom)", "type": "coord4", "default": [-50, -50, 50, 50], "hide_if": {"field": "region_mode", "value": "fixed"}},
        {"key": "extract_mode", "label": "提取模式", "type": "select", "options": ["all", "keywords"], "default": "all"},
        {"key": "keywords", "label": "关键词", "type": "text", "hide_if": {"field": "extract_mode", "value": "all"}},
        {"key": "language", "label": "语言", "type": "select", "options": ["简体中文", "English", "繁体中文"], "default": "简体中文"},
        {"key": "preprocess_mode", "label": "图像预处理", "type": "select", "options": ["默认", "复杂色彩", "自适应", "自动调优"], "default": "默认"},
        {"key": "output_key", "label": "输出变量名", "type": "text", "default": "last_extracted_text"},
        {"key": "save_all_text", "label": "保存全部文本", "type": "bool", "default": False},
        {"key": "all_text_key", "label": "全部文本变量名", "type": "text", "default": "all_ocr_text", "hide_if": {"field": "save_all_text", "value": False}},
        {"key": "save_position", "label": "保存位置", "type": "bool", "default": True},
        {"key": "position_key", "label": "位置变量名", "type": "text", "default": ""},
        {"key": "offset", "label": "坐标偏移", "type": "offset"},
    ],
    "OBSKeyPressNode": [
        {"key": "serial_port", "label": "串口设备", "type": "serial_port", "default": ""},
        {"key": "serial_baudrate", "label": "串口波特率", "type": "number", "min": 1, "default": 9600},
        {"key": "ch9392_config_path", "label": "CH9392配置文件", "type": "ch9392_config", "default": DEFAULT_CH9392_CONFIG_PATH},
        {"key": "ch9392_command_table", "label": "指令发送表", "type": "command_table_button"},
        {"key": "test_key", "label": "测试按键", "type": "test_key_button"},
        {"key": "key", "label": "按键", "type": "key"},
        {"key": "action", "label": "动作", "type": "select", "options": ["press", "down", "up"], "default": "press"},
        {"key": "duration", "label": "按住时长(ms)", "type": "number", "default": 100, "hide_if": {"field": "action", "value": ["down", "up"]}},
        {"key": "duration_random", "label": "时长随机范围(±ms)", "type": "number", "min": 0, "default": 0, "hide_if": {"field": "action", "value": ["down", "up"]}},
    ],
    "OBSMouseClickNode": [
        {"key": "button", "label": "按钮", "type": "select", "options": ["left", "right", "middle"], "default": "left"},
        {"key": "action", "label": "动作", "type": "select", "options": ["press", "down", "up"], "default": "press"},
        {"key": "duration", "label": "按住时长(ms)", "type": "number", "default": 100, "hide_if": {"field": "action", "value": ["down", "up"]}},
        {"key": "duration_random", "label": "时长随机范围(±ms)", "type": "number", "min": 0, "default": 0, "hide_if": {"field": "action", "value": ["down", "up"]}},
        {"key": "position", "label": "OBS坐标位置(x,y)", "type": "coord2"},
        {"key": "use_blackboard", "label": "点击最近OBS检测点", "type": "bool", "default": False},
        {"key": "position_key", "label": "位置变量名", "type": "text", "default": ""},
        {"key": "click_count", "label": "点击次数(-1无限)", "type": "number", "min": -1, "max": 10, "default": 1},
        {"key": "click_interval", "label": "点击间隔(ms)", "type": "number", "default": 100},
        {"key": "click_interval_random", "label": "间隔随机范围(±ms)", "type": "number", "min": 0, "default": 0},
        {"key": "x_float", "label": "X坐标随机范围(±px)", "type": "number", "min": 0, "default": 0},
        {"key": "y_float", "label": "Y坐标随机范围(±px)", "type": "number", "min": 0, "default": 0},
    ],
    "OBSMouseMoveNode": [
        {"key": "position", "label": "OBS起点位置(x,y)", "type": "coord2"},
        {"key": "use_blackboard", "label": "起点使用最近OBS检测点", "type": "bool", "default": False},
        {"key": "position_key", "label": "起点黑板变量名", "type": "text", "default": ""},
        {"key": "move_type", "label": "操作类型", "type": "select", "options": ["移动", "拖拽"], "default": "移动"},
        {"key": "drag_button", "label": "拖拽按键", "type": "select", "options": ["left", "right", "middle"], "default": "left", "hide_if": {"field": "move_type", "value": "移动"}},
        {"key": "relative", "label": "增量移动", "type": "bool", "default": False},
        {"key": "offset", "label": "增量值(x,y)", "type": "coord2", "hide_if": {"field": "relative", "value": False}},
        {"key": "end_position", "label": "OBS终点(x,y)", "type": "coord2", "hide_if": {"field": "relative", "value": True}},
        {"key": "use_blackboard_end", "label": "终点使用最近OBS检测点", "type": "bool", "default": False, "hide_if": {"field": "relative", "value": True}},
        {"key": "position_key_end", "label": "终点黑板变量名", "type": "text", "default": "", "hide_if": {"field": "relative", "value": True}},
        {"key": "move_duration", "label": "移动时长(ms)", "type": "number", "default": 0},
        {"key": "move_duration_random", "label": "移动时长随机范围(±ms)", "type": "number", "min": 0, "default": 0},
        {"key": "x_float", "label": "X坐标随机范围(±px)", "type": "number", "min": 0, "default": 0},
        {"key": "y_float", "label": "Y坐标随机范围(±px)", "type": "number", "min": 0, "default": 0},
    ],
    "OBSMouseScrollNode": [
        {"key": "distance", "label": "滚动距离", "type": "number", "default": 5},
        {"key": "clicks", "label": "滚动次数", "type": "number", "default": 1},
        {"key": "direction", "label": "滚动方向", "type": "select", "options": ["向上", "向下", "向左", "向右"], "default": "向上"},
    ],
    "ParallelNode": [
        {"key": "success_policy", "label": "成功策略", "type": "select", "options": ["require_all", "require_one"], "default": "require_all"},
    ],
    "RandomNode": [
        {"key": "success_policy", "label": "成功策略", "type": "select", "options": ["require_all", "require_one"], "default": "require_all"},
        {"key": "continue_on_failure", "label": "失败后继续执行", "type": "bool", "default": False},
        {"key": "fully_random", "label": "完全随机", "type": "bool", "default": False},
    ],
    "SequenceNode": [
        {"key": "childinterval", "label": "子节点间隔(ms)", "type": "number", "min": 0, "default": 0},
        {"key": "childinterval_random", "label": "子节点间隔随机范围(±ms)", "type": "number", "min": 0, "default": 0},
        {"key": "continue_on_failure", "label": "失败后继续执行", "type": "bool", "default": False},
    ],
    "SelectorNode": [
        {"key": "childinterval", "label": "子节点间隔(ms)", "type": "number", "min": 0, "default": 0},
        {"key": "childinterval_random", "label": "子节点间隔随机范围(±ms)", "type": "number", "min": 0, "default": 0},
    ],
    "StartNode": [
        {"key": "bind_window", "label": "绑定窗口", "type": "bool", "default": False, "hide_if": {"field": "use_obs_work_region", "value": True}},
        {"key": "window_title", "label": "窗口标题", "type": "window_select", "default": "", "hide_if": {"field": "bind_window", "value": False}},
        {"key": "window_pid", "label": "窗口PID", "type": "number", "default": 0, "hidden": True},
        {"key": "window_hwnd", "label": "窗口句柄", "type": "number", "default": 0, "hidden": True},
        *START_OBS_FIELDS,
    ],
    "OBSStartNode": OBS_CAPTURE_FIELDS + [
        {"key": "obs_work_region", "label": "OBS工作区域(left,top,right,bottom)", "type": "obs_region"},
    ],
    "SubtreeNode": [
        {"key": "subtree_path", "label": "子树项目文件夹", "type": "folder", "width": 150},
        {"key": "blackboard_mode", "label": "黑板模式", "type": "select", "options": ["inherit", "isolated", "namespaced"], "default": "inherit"},
        {"key": "namespace", "label": "命名空间", "type": "text", "hide_if": {"field": "blackboard_mode", "value": ["inherit", "isolated"]}},
        {"key": "auto_reload", "label": "自动重载", "type": "bool", "default": False},
        {"key": "_aut_parameter_file", "label": "加密参数文件", "type": "file", "width": 150, "filetypes": [("参数文件", "*.json"), ("所有文件", "*.*")], "hidden": True},
    ],
}

CONDITION_DECORATOR_FIELDS = [
    {"key": "invert", "label": "结果取反", "type": "bool", "default": False},
    {"key": "retry_count", "label": "失败重试次数(-1无限)", "type": "number", "min": -1, "default": 0},
    {"key": "timeout_ms", "label": "超时时间(ms,0不限)", "type": "number", "min": 0, "default": 0},
    {"key": "check_interval_ms", "label": "检测间隔(ms)", "type": "number", "min": 30, "default": 300},
]

ACTION_DECORATOR_FIELDS = [
    {"key": "repeat_count", "label": "重复次数(0不重复,-1无限)", "type": "number", "min": -1, "default": 0},
    {"key": "repeat_interval_ms", "label": "重复间隔(ms)", "type": "number", "min": 0, "default": 100},
    {"key": "repeat_interval_ms_random", "label": "重复间隔随机范围(±ms)", "type": "number", "min": 0, "default": 0},
    {"key": "timeout_ms", "label": "超时时间(ms,0不限)", "type": "number", "min": 0, "default": 0},
]

COMPOSITE_DECORATOR_FIELDS = [
    {"key": "retry_count", "label": "失败重试次数(-1无限)", "type": "number", "min": -1, "default": 0},
    {"key": "repeat_count", "label": "重复次数(0不重复,-1无限)", "type": "number", "min": -1, "default": 0},
    {"key": "repeat_interval_ms", "label": "重复间隔(ms)", "type": "number", "min": 0, "default": 100},
    {"key": "repeat_interval_ms_random", "label": "重复间隔随机范围(±ms)", "type": "number", "min": 0, "default": 0},
    {"key": "timeout_ms", "label": "超时时间(ms,0不限)", "type": "number", "min": 0, "default": 0},
]


class FieldWidget(ctk.CTkFrame):
    def __init__(self, master, label: str, key: str, on_change: Callable, **kwargs):
        super().__init__(master, **kwargs)
        self.label = label
        self.key = key
        self.on_change = on_change
        
        self._dark_colors = Theme.get_dark_colors()
        self.configure(fg_color="transparent")
        
        self._create_label()
    
    def _create_label(self):
        self.label_widget = ctk.CTkLabel(
            self,
            text=self.label,
            font=Theme.get_font('sm'),
            text_color=self._dark_colors['text_secondary'],
            anchor="w"
        )
        self.label_widget.pack(fill="x", pady=(Theme.DIMENSIONS['spacing_sm'], Theme.DIMENSIONS['spacing_xs']))
    
    def set_value(self, value: Any):
        pass
    
    def get_value(self) -> Any:
        return ""
    
    def validate_and_save(self):
        """验证并保存当前值，子类可重写此方法实现自定义验证逻辑"""
        if hasattr(self, 'var'):
            self.on_change(self.key, self.var.get())


class TextField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, **kwargs):
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()
    
    def _create_widget(self):
        self.var = tk.StringVar()
        self.entry = ctk.CTkEntry(
            self,
            textvariable=self.var,
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['bg_tertiary'],
            border_color=self._dark_colors['border'],
            text_color=self._dark_colors['text_primary'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius']
        )
        self.entry.pack(fill="x")
        self.entry.bind("<FocusOut>", lambda e: self.on_change(self.key, self.var.get()))
        self.entry.bind("<Return>", self._on_return)
    
    def _on_return(self, event):
        self.on_change(self.key, self.var.get())
        self.entry.selection_clear()
        self.master.focus_set()
        return "break"
    
    def set_value(self, value: Any):
        if value is not None:
            self.var.set(str(value))
        else:
            self.var.set("")
    
    def get_value(self) -> Any:
        return self.var.get()


class NumberField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, 
                 min_val: float = None, max_val: float = None, step: float = 1, default: float = None, **kwargs):
        self.min_val = min_val
        self.max_val = max_val
        self.step = step
        self.default = default
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()
    
    def _create_widget(self):
        self.var = tk.StringVar()
        self.entry = ctk.CTkEntry(
            self,
            textvariable=self.var,
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['bg_tertiary'],
            border_color=self._dark_colors['border'],
            text_color=self._dark_colors['text_primary'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius']
        )
        self.entry.pack(fill="x")
        self.entry.bind("<FocusOut>", lambda e: self._on_change())
        self.entry.bind("<Return>", self._on_return)
    
    def _on_change(self):
        try:
            value = float(self.var.get()) if "." in self.var.get() else int(self.var.get())
            if self.min_val is not None:
                value = max(self.min_val, value)
            if self.max_val is not None:
                value = min(self.max_val, value)
            self.on_change(self.key, value)
        except ValueError:
            pass
    
    def _on_return(self, event):
        self._on_change()
        self.entry.selection_clear()
        self.master.focus_set()
        return "break"
    
    def set_value(self, value: Any):
        if value is not None:
            self.var.set(str(value))
        elif self.default is not None:
            self.var.set(str(self.default))
        elif self.min_val is not None:
            self.var.set(str(self.min_val))
        else:
            self.var.set("0")
    
    def get_value(self) -> Any:
        try:
            value = float(self.var.get()) if "." in self.var.get() else int(self.var.get())
            if self.min_val is not None:
                value = max(self.min_val, value)
            if self.max_val is not None:
                value = min(self.max_val, value)
            return value
        except ValueError:
            if self.default is not None:
                return self.default
            elif self.min_val is not None:
                return self.min_val
            else:
                return 0


class SelectField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, options: List[str] = None, display_names: Dict[str, str] = None, **kwargs):
        self.options = options or []
        self.display_names = display_names or {}
        self._reverse_names = {v: k for k, v in self.display_names.items()}
        self._display_options = [self.display_names.get(opt, opt) for opt in self.options]
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()
    
    def _create_widget(self):
        self.var = tk.StringVar(value=self._display_options[0] if self._display_options else "")
        self.menu = ctk.CTkOptionMenu(
            self,
            variable=self.var,
            values=self._display_options,
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['bg_tertiary'],
            button_color=self._dark_colors['border'],
            button_hover_color=self._dark_colors['node_selected'],
            text_color=self._dark_colors['text_primary'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
            command=lambda choice: self.on_change(self.key, self._reverse_names.get(choice, choice))
        )
        self.menu.pack(fill="x")
    
    def set_value(self, value: Any):
        display = self.display_names.get(str(value), str(value))
        if display in self._display_options:
            self.var.set(display)
    
    def get_value(self) -> Any:
        current = self.var.get()
        return self._reverse_names.get(current, current)


class TreeSelectField(FieldWidget):
    """行为树选择字段 — 动态获取已加载的 Tab 列表"""

    def __init__(self, master, label: str, key: str, on_change: Callable, default: str = "", **kwargs):
        self._default = default or ""
        self._tree_names = []
        self._display_options = []
        super().__init__(master, label, key, on_change, **kwargs)
        # super().__init__ 之后 self.master 才可用
        self._tree_names = self._get_available_trees()
        self._display_options = list(self._tree_names)
        self._create_widget()

    def _create_widget(self):
        input_frame = ctk.CTkFrame(self, fg_color="transparent")
        input_frame.pack(fill="x")

        self.var = tk.StringVar(value=self._default)

        # 清空按钮
        self.clear_btn = ctk.CTkButton(
            input_frame,
            text="清空",
            font=Theme.get_font('sm'),
            width=50,
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['info'],
            hover_color=self._dark_colors['info_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
            command=self._on_clear
        )
        self.clear_btn.pack(side="right", padx=(Theme.DIMENSIONS['spacing_xs'], 0))

        # 下拉框
        self.menu = ctk.CTkOptionMenu(
            input_frame,
            variable=self.var,
            values=self._display_options,
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['bg_tertiary'],
            button_color=self._dark_colors['border'],
            button_hover_color=self._dark_colors['node_selected'],
            text_color=self._dark_colors['text_primary'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
            command=lambda choice: self.on_change(self.key, choice)
        )
        self.menu.pack(side="left", fill="x", expand=True)

        # 通过内部 Menu 的 postcommand 在菜单弹出前刷新选项列表
        try:
            internal_menu = self.menu._dropdown_menu
            if internal_menu:
                internal_menu.configure(postcommand=lambda: self.refresh_options())
        except Exception:
            # 回退方案：绑定点击事件刷新
            self.menu.bind("<ButtonPress-1>", lambda e: self.refresh_options())

    def _on_clear(self):
        """点击清空按钮时清空当前选择"""
        self.var.set("")
        self.on_change(self.key, "")

    def _get_available_trees(self) -> list:
        """获取当前已加载的行为树名称列表"""
        try:
            # 向上遍历找到 PropertyPanel 实例，通过其 app 获取 editor
            widget = self.master
            while widget:
                if isinstance(widget, PropertyPanel):
                    app = getattr(widget, 'app', None)
                    if app and hasattr(app, 'behavior_tree'):
                        tab_manager = app.behavior_tree.tab_manager
                        if tab_manager:
                            return [inst.name for inst in tab_manager._trees.values()]
                    break
                widget = widget.master if hasattr(widget, 'master') else None
        except Exception:
            pass
        return []

    def refresh_options(self):
        """刷新下拉选项"""
        current_value = self.var.get() if hasattr(self, 'var') else ""
        self._tree_names = self._get_available_trees()
        self._display_options = list(self._tree_names)
        self.menu.configure(values=self._display_options)
        # 始终恢复之前选中的值（包括空值），防止 CTkOptionMenu 自动选择第一项
        self.var.set(current_value)

    def set_value(self, value: Any):
        val = str(value) if value else ""
        if val in self._display_options:
            self.var.set(val)

    def get_value(self) -> Any:
        return self.var.get()


class BoolField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, default: bool = False, **kwargs):
        if default is None or default == "" or (not isinstance(default, bool) and str(default).lower() not in ("true", "false", "1", "0")):
            self._default = False
        elif isinstance(default, bool):
            self._default = default
        else:
            self._default = str(default).lower() in ("true", "1")
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()
    
    def _create_widget(self):
        self.var = tk.BooleanVar(value=self._default)
        self.switch = ctk.CTkSwitch(
            self,
            text="",
            variable=self.var,
            width=44,
            progress_color=self._dark_colors['primary'],
            button_color=self._dark_colors['text_primary'],
            button_hover_color=self._dark_colors['text_secondary'],
            command=lambda: self.on_change(self.key, self.var.get())
        )
        self.switch.pack(anchor="w")
    
    def set_value(self, value: Any):
        if value is None:
            self.var.set(self._default)
        else:
            self.var.set(bool(value))
    
    def get_value(self) -> Any:
        return self.var.get()


class RegionField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, app, **kwargs):
        self.app = app
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()
    
    def _create_widget(self):
        input_frame = ctk.CTkFrame(self, fg_color="transparent")
        input_frame.pack(fill="x")
        
        self.var = tk.StringVar(value="未选择")
        
        self.entry = ctk.CTkEntry(
            input_frame,
            textvariable=self.var,
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            width=120,
            fg_color=self._dark_colors['bg_tertiary'],
            border_color=self._dark_colors['border'],
            text_color=self._dark_colors['text_primary'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
            state="disabled"
        )
        self.entry.pack(side="left", padx=(0, Theme.DIMENSIONS['spacing_xs']))
        
        self.btn = ctk.CTkButton(
            input_frame,
            text="选择",
            font=Theme.get_font('sm'),
            width=60,
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['primary'],
            hover_color=self._dark_colors['primary_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
        )
        self.btn.pack(side="right")
        self.btn.bind("<ButtonRelease-1>", lambda e: self._start_selection())
    
    def _start_selection(self):
        import time
        from bt_utils.magnifier import MagnifierWindow
        
        try:
            import screeninfo
            
            self.app.iconify()
            
            time.sleep(0.2)
            
            monitors = screeninfo.get_monitors()
            min_x = min(monitor.x for monitor in monitors)
            min_y = min(monitor.y for monitor in monitors)
            max_x = max(monitor.x + monitor.width for monitor in monitors)
            max_y = max(monitor.y + monitor.height for monitor in monitors)
            
            select_window = tk.Toplevel(self.app)
            select_window.geometry(f"{max_x - min_x}x{max_y - min_y}+{min_x}+{min_y}")
            select_window.overrideredirect(True)
            select_window.attributes("-alpha", 0.3)
            select_window.attributes("-topmost", True)
            select_window.configure(cursor="cross", bg=self._dark_colors['primary'])
            
            canvas = tk.Canvas(select_window, bg=self._dark_colors['primary'], highlightthickness=0)
            canvas.pack(fill=tk.BOTH, expand=True)
            
            start_x_abs = [0]
            start_y_abs = [0]
            start_x_rel = [0]
            start_y_rel = [0]
            rect = [None]
            
            magnifier = MagnifierWindow(zoom_factor=4, size=150)
            magnifier_shown = [False]
            
            def on_mouse_move(event):
                if not magnifier_shown[0]:
                    magnifier.show(event.x_root, event.y_root)
                    magnifier_shown[0] = True
                else:
                    magnifier.update(event.x_root, event.y_root)
            
            def on_mouse_down(event):
                magnifier.hide()
                magnifier_shown[0] = False
                start_x_abs[0] = event.x_root
                start_y_abs[0] = event.y_root
                start_x_rel[0] = event.x_root - min_x
                start_y_rel[0] = event.y_root - min_y
                rect[0] = None
            
            def on_mouse_drag(event):
                if not magnifier_shown[0]:
                    magnifier.show(event.x_root, event.y_root)
                    magnifier_shown[0] = True
                else:
                    magnifier.update(event.x_root, event.y_root)
                current_x_rel = event.x_root - min_x
                current_y_rel = event.y_root - min_y
                if rect[0]:
                    canvas.delete(rect[0])
                rect[0] = canvas.create_rectangle(
                    start_x_rel[0], start_y_rel[0], current_x_rel, current_y_rel,
                    outline="#000000", width=2, fill=""
                )
            
            def on_mouse_up(event):
                magnifier.hide()
                magnifier_shown[0] = False
                end_x_abs = event.x_root
                end_y_abs = event.y_root
                
                if abs(end_x_abs - start_x_abs[0]) < 3 or abs(end_y_abs - start_y_abs[0]) < 3:
                    messagebox.showwarning("警告", "选择的区域太小，请重新选择")
                    select_window.destroy()
                    self.app.deiconify()
                    return
                
                region = (
                    min(start_x_abs[0], end_x_abs),
                    min(start_y_abs[0], end_y_abs),
                    max(start_x_abs[0], end_x_abs),
                    max(start_y_abs[0], end_y_abs)
                )

                bound_window = self._get_bound_window()
                if bound_window:
                    from bt_utils.coordinate import CoordinateConverter
                    original_region = region
                    region = CoordinateConverter.screen_region_to_window(region, bound_window)
                    LogManager.debug_print(f"[DEBUG] RegionField: 坐标转换 屏幕绝对{original_region} -> 窗口相对{region}, hwnd={bound_window}")
                else:
                    LogManager.debug_print(f"[DEBUG] RegionField: 未绑定窗口, 使用屏幕绝对坐标{region}")

                self.var.set(f"{region[0]},{region[1]},{region[2]},{region[3]}")
                self.on_change(self.key, list(region))

                select_window.destroy()
                self.app.deiconify()

            def on_escape(e):
                magnifier.hide()
                magnifier_shown[0] = False
                select_window.destroy()
                self.app.deiconify()

            canvas.bind("<Motion>", on_mouse_move)
            canvas.bind("<Button-1>", on_mouse_down)
            canvas.bind("<B1-Motion>", on_mouse_drag)
            canvas.bind("<ButtonRelease-1>", on_mouse_up)
            select_window.bind("<Escape>", on_escape)
            select_window.focus_set()
            select_window.grab_set()

        except ImportError:
            self.app.deiconify()
            messagebox.showerror("错误", "screeninfo库未安装，无法支持区域选择。\n请运行 'pip install screeninfo' 安装该库。")
        except Exception as e:
            self.app.deiconify()
            messagebox.showerror("错误", f"区域选择失败: {str(e)}")

    def _get_bound_window(self):
        if self.app and hasattr(self.app, 'behavior_tree'):
            editor = self.app.behavior_tree
            if hasattr(editor, 'get_start_node'):
                start_node = editor.get_start_node()
                if start_node and hasattr(start_node, 'config'):
                    bind_window = start_node.config.get_bool("bind_window", False)
                    if bind_window:
                        window_title = start_node.config.get("window_title", "")
                        window_pid = start_node.config.get_int("window_pid", 0)
                        if window_title or window_pid:
                            from bt_utils.window_manager import WindowManager
                            hwnd, _ = WindowManager.find_window_smart(
                                window_pid if window_pid > 0 else None,
                                window_title
                            )
                            return hwnd
        return None
    
    def set_value(self, value: Any):
        if isinstance(value, (list, tuple)) and len(value) == 4:
            self.var.set(f"{value[0]},{value[1]},{value[2]},{value[3]}")
        else:
            self.var.set(str(value or "未选择"))
    
    def get_value(self) -> Any:
        return self.var.get()


class CoordTextField(TextField):
    def __init__(self, master, label: str, key: str, on_change: Callable,
                 parts_count: int = 2, **kwargs):
        self.parts_count = parts_count
        super().__init__(master, label, key, on_change, **kwargs)

    def _parse_and_save(self):
        value = self.get_value()
        self.on_change(self.key, value)

    def _on_return(self, event):
        self._parse_and_save()
        self.entry.selection_clear()
        self.master.focus_set()
        return "break"

    def _create_widget(self):
        super()._create_widget()
        self.entry.bind("<FocusOut>", lambda e: self._parse_and_save())

    def set_value(self, value: Any):
        if isinstance(value, (list, tuple)):
            self.var.set(",".join(str(item) for item in value))
        else:
            self.var.set(str(value or ""))

    def get_value(self) -> Any:
        text = self.var.get().strip()
        if not text:
            return None
        try:
            parts = [int(part.strip()) for part in text.split(",")]
            if len(parts) == self.parts_count:
                return parts
        except (TypeError, ValueError):
            pass
        return text


class FileField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, 
                 filetypes: List[tuple] = None, app=None, width: int = None, **kwargs):
        self.filetypes = filetypes or [("所有文件", "*.*")]
        self.full_path = ""
        self.app = app
        self._width = width
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()
    
    def _create_widget(self):
        input_frame = ctk.CTkFrame(self, fg_color="transparent")
        input_frame.pack(fill="x")
        
        self.var = tk.StringVar(value="")
        
        entry_kwargs = {
            "textvariable": self.var,
            "font": Theme.get_font('sm'),
            "height": Theme.DIMENSIONS['input_height'],
            "fg_color": self._dark_colors['bg_tertiary'],
            "border_color": self._dark_colors['border'],
            "text_color": self._dark_colors['text_primary'],
            "corner_radius": Theme.DIMENSIONS['button_corner_radius'],
            "state": "disabled"
        }
        if self._width:
            entry_kwargs["width"] = self._width
        
        self.entry = ctk.CTkEntry(input_frame, **entry_kwargs)
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, Theme.DIMENSIONS['spacing_xs']))
        
        self.btn = ctk.CTkButton(
            input_frame,
            text="浏览",
            font=Theme.get_font('sm'),
            width=60,
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['primary'],
            hover_color=self._dark_colors['primary_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
        )
        self.btn.pack(side="right")
        self.btn.bind("<ButtonRelease-1>", lambda e: self._browse())
    
    def _get_project_root(self):
        if self.app and hasattr(self.app, 'behavior_tree'):
            editor = self.app.behavior_tree
            if hasattr(editor, 'project_root') and editor.project_root:
                return editor.project_root
            
            if hasattr(editor, 'file_path') and editor.file_path:
                project_root = self._find_project_root(editor.file_path)
                if project_root:
                    return project_root
        
        return None
    
    def _find_project_root(self, file_path: str):
        """向上查找项目根目录"""
        current_dir = os.path.dirname(file_path)
        
        while current_dir:
            project_json_path = os.path.join(current_dir, "project.json")
            if os.path.exists(project_json_path):
                return current_dir
            
            parent_dir = os.path.dirname(current_dir)
            if parent_dir == current_dir:
                break
            current_dir = parent_dir
        
        return None
    
    def _get_editor(self):
        if self.app and hasattr(self.app, 'behavior_tree'):
            return self.app.behavior_tree
        return None
    
    def _prompt_create_project(self):
        from tkinter import messagebox
        result = messagebox.askyesno(
            "提示",
            "请先创建或打开项目，才能导入资源文件。\n\n是否现在创建新项目？"
        )
        if result:
            editor = self._get_editor()
            if editor and hasattr(editor, '_on_new_project_dialog'):
                editor._on_new_project_dialog()
        return result
    
    def _browse(self):
        project_root = self._get_project_root()
        
        if not project_root:
            self._prompt_create_project()
            return
        
        initial_dir = None
        if self.full_path:
            abs_full_path = self.full_path
            if self.full_path.startswith("./"):
                abs_full_path = os.path.normpath(os.path.join(project_root, self.full_path[2:]))
            if os.path.exists(abs_full_path):
                initial_dir = os.path.dirname(abs_full_path)
        else:
            if os.path.exists(project_root):
                initial_dir = project_root
        
        file_path = filedialog.askopenfilename(
            initialdir=initial_dir,
            title="选择文件",
            filetypes=self.filetypes
        )
        
        if not file_path:
            return
        
        from bt_utils.resource_service import ResourceService
        
        resource_type = ResourceService.RESOURCE_TYPE_MAP.get(self.key)
        
        # 不再传递 old_path：旧文件可能仍被其他复制节点引用
        # 资源清理统一在保存时由 cleanup_unreferenced_files 处理
        relative_path = ResourceService.import_single_file_to_project(
            file_path,
            project_root,
            resource_type=resource_type
        )
        
        if relative_path:
            self.full_path = relative_path
            filename = relative_path.split("/")[-1]
            self.var.set(filename)
            self.on_change(self.key, relative_path)
        else:
            from tkinter import messagebox
            messagebox.showwarning(
                "导入警告",
                "无法将文件复制到项目文件夹，将使用原始绝对路径。\n"
                "注意：使用绝对路径可能导致项目迁移后文件丢失。"
            )
            self.full_path = file_path
            filename = file_path.split("/")[-1].split("\\")[-1]
            self.var.set(filename)
            self.on_change(self.key, file_path)
    
    def set_value(self, value: Any):
        if value:
            self.full_path = str(value)
            filename = str(value).split("/")[-1].split("\\")[-1]
            self.var.set(filename)
        else:
            self.var.set("")
    
    def get_value(self) -> Any:
        return self.full_path


class FolderField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable,
                 app=None, width: int = None, **kwargs):
        self.full_path = ""
        self.app = app
        self._width = width
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()

    def _create_widget(self):
        input_frame = ctk.CTkFrame(self, fg_color="transparent")
        input_frame.pack(fill="x")

        self.var = tk.StringVar(value="")

        entry_kwargs = {
            "textvariable": self.var,
            "font": Theme.get_font('sm'),
            "height": Theme.DIMENSIONS['input_height'],
            "fg_color": self._dark_colors['bg_tertiary'],
            "border_color": self._dark_colors['border'],
            "text_color": self._dark_colors['text_primary'],
            "corner_radius": Theme.DIMENSIONS['button_corner_radius'],
            "state": "disabled"
        }
        if self._width:
            entry_kwargs["width"] = self._width

        self.entry = ctk.CTkEntry(input_frame, **entry_kwargs)
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, Theme.DIMENSIONS['spacing_xs']))

        self.btn = ctk.CTkButton(
            input_frame,
            text="浏览",
            font=Theme.get_font('sm'),
            width=60,
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['primary'],
            hover_color=self._dark_colors['primary_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
        )
        self.btn.pack(side="right")
        self.btn.bind("<ButtonRelease-1>", lambda e: self._browse())

    def _get_project_root(self):
        if self.app and hasattr(self.app, 'behavior_tree'):
            editor = self.app.behavior_tree
            if hasattr(editor, 'project_root') and editor.project_root:
                return editor.project_root
        return None

    def _browse(self):
        project_root = self._get_project_root()

        initial_dir = None
        if self.full_path:
            abs_full_path = self.full_path
            if self.full_path.startswith("./"):
                abs_full_path = os.path.normpath(os.path.join(project_root or ".", self.full_path[2:]))
            if os.path.isdir(abs_full_path):
                initial_dir = os.path.dirname(abs_full_path)
        else:
            if project_root and os.path.exists(project_root):
                initial_dir = os.path.dirname(project_root)

        folder_path = filedialog.askdirectory(
            initialdir=initial_dir,
            title="选择子树项目文件夹"
        )

        if not folder_path:
            return

        project_json = os.path.join(folder_path, "project.json")
        tree_json = os.path.join(folder_path, "tree.json")
        if not os.path.exists(project_json) and not os.path.exists(tree_json):
            from tkinter import messagebox
            result = messagebox.askyesno(
                "提示",
                f"所选文件夹中未找到 project.json 或 tree.json。\n\n是否仍要使用此文件夹作为子树项目？"
            )
            if not result:
                return

        if project_root:
            import shutil
            folder_name = os.path.basename(folder_path)
            subtrees_dir = os.path.join(project_root, "subtrees")
            os.makedirs(subtrees_dir, exist_ok=True)

            dest_dir = os.path.join(subtrees_dir, folder_name)

            if os.path.exists(dest_dir):
                from tkinter import messagebox
                result = messagebox.askyesno(
                    "文件夹已存在",
                    f"子树文件夹 '{folder_name}' 已存在于当前项目中。\n\n是否覆盖？"
                )
                if not result:
                    rel_path = "./subtrees/" + folder_name
                    self.full_path = rel_path
                    self.var.set(folder_name)
                    self.on_change(self.key, rel_path)
                    return
                # 将旧目录移到缓存而非直接删除，以便误操作时恢复
                from bt_utils.resource_service import ResourceService
                ResourceService.move_dir_to_cache(dest_dir, project_root)

            try:
                shutil.copytree(folder_path, dest_dir)
            except Exception as e:
                from tkinter import messagebox
                messagebox.showerror("复制失败", f"复制子树项目文件夹失败: {e}")
                return

            rel_path = "./subtrees/" + folder_name
            self.full_path = rel_path
            self.var.set(folder_name)
            self.on_change(self.key, rel_path)
            return

        self.full_path = folder_path
        folder_name = os.path.basename(folder_path)
        self.var.set(folder_name)
        self.on_change(self.key, folder_path)

    def set_value(self, value: Any):
        if value:
            self.full_path = str(value)
            display = str(value)
            if "/" in display or "\\" in display:
                display = display.replace("\\", "/").split("/")[-1]
            self.var.set(display)
        else:
            self.var.set("")

    def get_value(self) -> Any:
        return self.full_path


class ScreenshotField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, 
                 filetypes: List[tuple] = None, app=None, width: int = None, **kwargs):
        self.filetypes = filetypes or [("所有文件", "*.*")]
        self.full_path = ""
        self.app = app
        self._width = width
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()
    
    def _create_widget(self):
        input_frame = ctk.CTkFrame(self, fg_color="transparent")
        input_frame.pack(fill="x")
        
        self.var = tk.StringVar(value="")
        
        entry_kwargs = {
            "textvariable": self.var,
            "font": Theme.get_font('sm'),
            "height": Theme.DIMENSIONS['input_height'],
            "fg_color": self._dark_colors['bg_tertiary'],
            "border_color": self._dark_colors['border'],
            "text_color": self._dark_colors['text_primary'],
            "corner_radius": Theme.DIMENSIONS['button_corner_radius'],
            "state": "disabled"
        }
        if self._width:
            entry_kwargs["width"] = self._width
        
        self.entry = ctk.CTkEntry(input_frame, **entry_kwargs)
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, Theme.DIMENSIONS['spacing_xs']))
        
        self.browse_btn = ctk.CTkButton(
            input_frame,
            text="浏览",
            font=Theme.get_font('sm'),
            width=50,
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['primary'],
            hover_color=self._dark_colors['primary_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
        )
        self.browse_btn.pack(side="right")
        self.browse_btn.bind("<ButtonRelease-1>", lambda e: self._browse())
        
        screenshot_frame = ctk.CTkFrame(self, fg_color="transparent")
        screenshot_frame.pack(fill="x", pady=(Theme.DIMENSIONS['spacing_xs'], 0))
        
        self.screenshot_btn = ctk.CTkButton(
            screenshot_frame,
            text="截图",
            font=Theme.get_font('sm'),
            width=50,
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['info'],
            hover_color=self._dark_colors['info_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
        )
        self.screenshot_btn.pack(side="left")
        self.screenshot_btn.bind("<ButtonRelease-1>", lambda e: self._take_screenshot())
    
    def _browse(self):
        project_root = self._get_project_root()
        
        if not project_root:
            from tkinter import messagebox
            result = messagebox.askyesno(
                "提示",
                "请先创建或打开项目，才能导入资源文件。\n\n是否现在创建新项目？"
            )
            if result:
                if self.app and hasattr(self.app, 'behavior_tree'):
                    editor = self.app.behavior_tree
                    if hasattr(editor, '_on_new_project_dialog'):
                        editor._on_new_project_dialog()
            return
        
        initial_dir = None
        if self.full_path:
            abs_full_path = self.full_path
            if self.full_path.startswith("./"):
                abs_full_path = os.path.normpath(os.path.join(project_root, self.full_path[2:]))
            if os.path.exists(abs_full_path):
                initial_dir = os.path.dirname(abs_full_path)
        else:
            if os.path.exists(project_root):
                initial_dir = project_root
        
        file_path = filedialog.askopenfilename(
            initialdir=initial_dir,
            title="选择文件",
            filetypes=self.filetypes
        )
        
        if not file_path:
            return
        
        from bt_utils.resource_service import ResourceService
        
        resource_type = ResourceService.RESOURCE_TYPE_MAP.get(self.key)
        
        # 不再传递 old_path：旧文件可能仍被其他复制节点引用
        # 资源清理统一在保存时由 cleanup_unreferenced_files 处理
        relative_path = ResourceService.import_single_file_to_project(
            file_path,
            project_root,
            resource_type=resource_type
        )
        
        if relative_path:
            self.full_path = relative_path
            filename = relative_path.split("/")[-1]
            self.var.set(filename)
            self.on_change(self.key, relative_path)
        else:
            from tkinter import messagebox
            messagebox.showwarning(
                "导入警告",
                "无法将文件复制到项目文件夹，将使用原始绝对路径。\n"
                "注意：使用绝对路径可能导致项目迁移后文件丢失。"
            )
            self.full_path = file_path
            filename = file_path.split("/")[-1].split("\\")[-1]
            self.var.set(filename)
            self.on_change(self.key, file_path)
    
    def _take_screenshot(self):
        import os
        from tkinter import messagebox
        
        try:
            if not self.app:
                messagebox.showerror("错误", "应用实例未初始化")
                return
            
            app_dir = self._get_project_root()
            if not app_dir:
                self.app.deiconify()
                messagebox.showerror("错误", "请先保存项目，再进行截图操作")
                return
            
            image_dir = os.path.join(app_dir, "images", "templates")
            
            if not os.path.exists(image_dir):
                os.makedirs(image_dir)
            
            self.app._screenshot_callback = self._save_screenshot
            self._start_screenshot_selection()
            
        except Exception as e:
            if self.app:
                self.app.deiconify()
            messagebox.showerror("错误", f"截图失败: {str(e)}")
    
    def _start_screenshot_selection(self):
        import time
        from bt_utils.magnifier import MagnifierWindow
        
        try:
            import screeninfo
            
            self.app.iconify()
            
            time.sleep(0.2)
            
            monitors = screeninfo.get_monitors()
            min_x = min(monitor.x for monitor in monitors)
            min_y = min(monitor.y for monitor in monitors)
            max_x = max(monitor.x + monitor.width for monitor in monitors)
            max_y = max(monitor.y + monitor.height for monitor in monitors)
            
            select_window = tk.Toplevel(self.app)
            select_window.geometry(f"{max_x - min_x}x{max_y - min_y}+{min_x}+{min_y}")
            select_window.overrideredirect(True)
            select_window.attributes("-alpha", 0.3)
            select_window.attributes("-topmost", True)
            select_window.configure(cursor="cross", bg=self._dark_colors['primary'])
            
            canvas = tk.Canvas(select_window, bg=self._dark_colors['primary'], highlightthickness=0)
            canvas.pack(fill=tk.BOTH, expand=True)
            
            start_x_abs = [0]
            start_y_abs = [0]
            start_x_rel = [0]
            start_y_rel = [0]
            rect = [None]
            
            magnifier = MagnifierWindow(zoom_factor=4, size=150)
            magnifier_shown = [False]
            
            def on_mouse_move(event):
                if not magnifier_shown[0]:
                    magnifier.show(event.x_root, event.y_root)
                    magnifier_shown[0] = True
                else:
                    magnifier.update(event.x_root, event.y_root)
            
            def on_mouse_down(event):
                magnifier.hide()
                magnifier_shown[0] = False
                start_x_abs[0] = event.x_root
                start_y_abs[0] = event.y_root
                start_x_rel[0] = event.x_root - min_x
                start_y_rel[0] = event.y_root - min_y
                rect[0] = None
            
            def on_mouse_drag(event):
                if not magnifier_shown[0]:
                    magnifier.show(event.x_root, event.y_root)
                    magnifier_shown[0] = True
                else:
                    magnifier.update(event.x_root, event.y_root)
                current_x_rel = event.x_root - min_x
                current_y_rel = event.y_root - min_y
                if rect[0]:
                    canvas.delete(rect[0])
                rect[0] = canvas.create_rectangle(
                    start_x_rel[0], start_y_rel[0], current_x_rel, current_y_rel,
                    outline="#000000", width=2, fill=""
                )
            
            def on_mouse_up(event):
                magnifier.hide()
                magnifier_shown[0] = False
                end_x_abs = event.x_root
                end_y_abs = event.y_root
                
                select_window.destroy()
                
                if abs(end_x_abs - start_x_abs[0]) < 3 or abs(end_y_abs - start_y_abs[0]) < 3:
                    self.app.deiconify()
                    messagebox.showwarning("警告", "选择的区域太小，请重新选择")
                    return
                
                region = (
                    min(start_x_abs[0], end_x_abs),
                    min(start_y_abs[0], end_y_abs),
                    max(start_x_abs[0], end_x_abs),
                    max(start_y_abs[0], end_y_abs)
                )
                
                if hasattr(self.app, '_screenshot_callback') and callable(self.app._screenshot_callback):
                    self.app._screenshot_callback(region)
            
            def on_escape(e):
                magnifier.hide()
                magnifier_shown[0] = False
                select_window.destroy()
                self.app.deiconify()
            
            canvas.bind("<Motion>", on_mouse_move)
            canvas.bind("<Button-1>", on_mouse_down)
            canvas.bind("<B1-Motion>", on_mouse_drag)
            canvas.bind("<ButtonRelease-1>", on_mouse_up)
            select_window.bind("<Escape>", on_escape)
            select_window.focus_set()
            select_window.grab_set()
            
        except ImportError:
            self.app.deiconify()
            messagebox.showerror("错误", "screeninfo库未安装，无法支持多显示器选择。\n请运行 'pip install screeninfo' 安装该库。")
        except Exception as e:
            self.app.deiconify()
            messagebox.showerror("错误", f"区域选择失败: {str(e)}")
    
    def _save_screenshot(self, region):
        import os
        import time
        from tkinter import messagebox
        
        try:
            project_root = self._get_project_root()
            if not project_root:
                self.app.deiconify()
                messagebox.showerror("错误", "请先保存项目，再进行截图操作")
                return
            
            old_path = self.full_path if self.full_path else None
            
            image_dir = os.path.join(project_root, "images", "templates")
            
            if not os.path.exists(image_dir):
                os.makedirs(image_dir)
            
            time.sleep(0.2)
            
            from bt_utils.screenshot import ScreenshotManager
            screenshot = ScreenshotManager().get_region_screenshot(region)
            
            self.app.deiconify()
            
            if not screenshot:
                messagebox.showerror("错误", "无法获取截图区域")
                return
            
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            filename = f"template_{timestamp}.png"
            save_path = os.path.join(image_dir, filename)
            
            screenshot.save(save_path)
            
            from bt_utils.path_resolver import PathResolver
            resolver = PathResolver(project_root)
            relative_path = resolver.to_relative(save_path)
            
            self.full_path = relative_path
            self.var.set(filename)
            self.on_change(self.key, relative_path)
            
            # 不再移动旧截图到缓存：旧截图可能仍被其他复制节点引用
            # 资源清理统一在保存时由 cleanup_unreferenced_files 处理
            
            messagebox.showinfo("成功", f"截图已保存到:\n{relative_path}")
            
        except Exception as e:
            self.app.deiconify()
            messagebox.showerror("错误", f"保存截图失败: {str(e)}")
    
    def _get_project_root(self):
        if self.app and hasattr(self.app, 'behavior_tree'):
            editor = self.app.behavior_tree
            if hasattr(editor, 'project_root') and editor.project_root:
                return editor.project_root
            
            if hasattr(editor, 'file_path') and editor.file_path:
                project_root = self._find_project_root(editor.file_path)
                if project_root:
                    return project_root
        
        return None
    
    def _find_project_root(self, file_path: str):
        """向上查找项目根目录"""
        import os
        current_dir = os.path.dirname(file_path)
        
        while current_dir:
            project_json_path = os.path.join(current_dir, "project.json")
            if os.path.exists(project_json_path):
                return current_dir
            
            parent_dir = os.path.dirname(current_dir)
            if parent_dir == current_dir:
                break
            current_dir = parent_dir
        
        return None
    
    def set_value(self, value: Any):
        if value:
            self.full_path = str(value)
            filename = str(value).split("/")[-1].split("\\")[-1]
            self.var.set(filename)
        else:
            self.var.set("")
    
    def get_value(self) -> Any:
        return self.full_path


class OBSFrameMixin:
    def _get_panel(self):
        parent = self.master
        while parent is not None:
            if hasattr(parent, "_get_current_config"):
                return parent
            parent = getattr(parent, "master", None)
        return None

    def _get_panel_config(self):
        panel = self._get_panel()
        if panel:
            return panel._get_current_config()
        return {}

    def _get_panel_node_type(self):
        panel = self._get_panel()
        if panel:
            return getattr(panel, "current_node_type", None)
        return None

    def _get_start_config(self):
        if self.app and hasattr(self.app, 'behavior_tree'):
            editor = self.app.behavior_tree
            if hasattr(editor, 'get_start_node'):
                start_node = editor.get_start_node()
                if start_node and hasattr(start_node, 'config'):
                    config = start_node.config
                    if hasattr(config, "to_dict"):
                        return config.to_dict()
        return {}

    def _get_obs_source_config(self):
        panel_config = self._get_panel_config()
        if self._get_panel_node_type() == "StartNode":
            return panel_config

        start_config = self._get_start_config()
        if self._as_bool(start_config.get("use_obs_work_region", False)):
            return start_config
        return panel_config

    def _get_obs_base_region(self):
        if self._get_panel_node_type() == "StartNode" and self.key == "obs_work_region":
            return None

        start_config = self._get_start_config()
        if not self._as_bool(start_config.get("use_obs_work_region", False)):
            return None

        from bt_utils.obs_camera_capture import parse_region
        return parse_region(start_config.get("obs_work_region", None))

    def _resolve_capture_region(self, region):
        base_region = self._get_obs_base_region()
        if not base_region:
            return region

        base_left, base_top, base_right, base_bottom = base_region
        if not region:
            return base_region

        left, top, right, bottom = (int(value) for value in region)
        return (
            max(base_left, min(base_left + left, base_right)),
            max(base_top, min(base_top + top, base_bottom)),
            max(base_left, min(base_left + right, base_right)),
            max(base_top, min(base_top + bottom, base_bottom)),
        )

    def _capture_obs_frame(self, region):
        from bt_core.config import NodeConfig
        from bt_utils.obs_camera_capture import ObsCameraCapture, obs_config_from_node_config

        node_config = NodeConfig.from_dict(self._get_obs_source_config())
        return ObsCameraCapture().capture(
            obs_config_from_node_config(node_config),
            self._resolve_capture_region(region),
        )

    def _create_obs_magnifier(self, owner, canvas, state):
        from PIL import Image, ImageTk

        zoom_factor = 4
        size = 150
        capture_size = max(1, size // zoom_factor)
        half_capture = capture_size // 2
        mag = {"window": None, "canvas": None, "label": None, "photo": None}

        def clamp(value, min_value, max_value):
            return max(min_value, min(value, max_value))

        def hide():
            if mag["window"] is not None:
                try:
                    mag["window"].destroy()
                except Exception:
                    pass
                mag["window"] = None
                mag["canvas"] = None
                mag["label"] = None
                mag["photo"] = None

        def ensure_window():
            if mag["window"] is not None:
                return
            mag["window"] = tk.Toplevel(owner)
            mag["window"].overrideredirect(True)
            mag["window"].attributes("-topmost", True)
            mag["canvas"] = tk.Canvas(
                mag["window"],
                width=size,
                height=size,
                bg="#000000",
                highlightthickness=0
            )
            mag["canvas"].pack()
            mag["label"] = tk.Label(
                mag["window"],
                text="",
                font=("Consolas", 9),
                bg="#2b2b2b",
                fg="#ffffff",
                anchor="w",
                padx=5,
                pady=2,
                justify="left",
                highlightthickness=0
            )
            mag["label"].pack(fill="x", expand=False)

        def update(event):
            image = state.get("image")
            if image is None:
                return

            display_w, display_h = state.get("display_size", (image.width, image.height))
            scale = state.get("scale") or 1.0
            x = int(clamp(event.x, 0, display_w) / scale)
            y = int(clamp(event.y, 0, display_h) / scale)
            x = clamp(x, 0, max(0, image.width - 1))
            y = clamp(y, 0, max(0, image.height - 1))

            left = x - half_capture
            top = y - half_capture
            right = left + capture_size
            bottom = top + capture_size

            crop = Image.new("RGB", (capture_size, capture_size), "#000000")
            src_left = clamp(left, 0, image.width)
            src_top = clamp(top, 0, image.height)
            src_right = clamp(right, 0, image.width)
            src_bottom = clamp(bottom, 0, image.height)
            if src_right > src_left and src_bottom > src_top:
                crop.paste(
                    image.crop((src_left, src_top, src_right, src_bottom)),
                    (src_left - left, src_top - top)
                )

            ensure_window()
            resampling = getattr(Image, "Resampling", Image).NEAREST
            enlarged = crop.resize((size, size), resampling)
            mag["photo"] = ImageTk.PhotoImage(enlarged)
            mag["canvas"].delete("all")
            mag["canvas"].create_image(0, 0, anchor="nw", image=mag["photo"])
            center = size // 2
            mag["canvas"].create_line(center, 0, center, size, fill="#ff0000", width=1, dash=(2, 2))
            mag["canvas"].create_line(0, center, size, center, fill="#ff0000", width=1, dash=(2, 2))

            pixel = image.getpixel((x, y))
            if isinstance(pixel, int):
                r, g, b = pixel, pixel, pixel
            elif len(pixel) == 4:
                r, g, b, _ = pixel
            else:
                r, g, b = pixel[:3]
            mag["label"].config(text=f"OBS坐标: ({x}, {y})\nRGB({r}, {g}, {b})")

            screen_w = owner.winfo_screenwidth()
            screen_h = owner.winfo_screenheight()
            window_x = event.x_root + 20
            window_y = event.y_root + 20
            if window_x + size > screen_w:
                window_x = event.x_root - size - 20
            if window_y + size + 70 > screen_h:
                window_y = event.y_root - size - 90
            mag["window"].geometry(f"+{max(0, window_x)}+{max(0, window_y)}")

        return update, hide

    @staticmethod
    def _as_bool(value):
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.lower() in ("true", "1", "yes")
        return bool(value)


class OBSScreenshotField(OBSFrameMixin, ScreenshotField):
    _PREVIEW_REFRESH_MS = 200

    def _take_screenshot(self):
        from tkinter import messagebox

        try:
            if not self.app:
                messagebox.showerror("错误", "应用实例未初始化")
                return

            if not self._get_project_root():
                self.app.deiconify()
                messagebox.showerror("错误", "请先保存项目，再进行OBS截图操作")
                return

            screenshot = self._capture_obs_frame(None)
            if not screenshot:
                messagebox.showerror("错误", "无法从OBS摄像头获取截图")
                return

            self._open_obs_monitor(screenshot)
        except Exception as e:
            if self.app:
                self.app.deiconify()
            messagebox.showerror("错误", f"OBS截图失败: {str(e)}")

    def _save_screenshot(self, region):
        if region is None:
            self._take_screenshot()
            return

        try:
            screenshot = self._capture_obs_frame(region)
            if not screenshot:
                messagebox.showerror("错误", "无法从OBS摄像头获取截图")
                return

            self._save_obs_template(screenshot)
        except Exception as e:
            if self.app:
                self.app.deiconify()
            messagebox.showerror("错误", f"保存OBS截图失败: {str(e)}")

    def _capture_obs_frame(self, region):
        return super()._capture_obs_frame(region)

    def _open_obs_monitor(self, initial_image):
        from PIL import Image, ImageTk
        from tkinter import messagebox

        monitor = tk.Toplevel(self.app)
        monitor.title("OBS模板截图监视器")
        monitor.configure(bg="#1f1f1f")
        monitor.transient(self.app)
        monitor.attributes("-topmost", True)

        info_label = tk.Label(
            monitor,
            text="在OBS画面中按住鼠标左键拖拽选择模板区域，松开后保存。按Esc取消。",
            bg="#1f1f1f",
            fg="#ffffff",
            padx=10,
            pady=8,
            anchor="w"
        )
        info_label.pack(fill="x")

        canvas = tk.Canvas(monitor, bg="#000000", highlightthickness=0, cursor="cross")
        canvas.pack(padx=10, pady=(0, 10))

        state = {
            "image": initial_image,
            "photo": None,
            "scale": 1.0,
            "display_size": (initial_image.width, initial_image.height),
            "image_id": None,
            "rect_id": None,
            "start": None,
            "selecting": False,
            "confirming": False,
            "closed": False,
        }

        def get_preview_limit():
            try:
                screen_w = monitor.winfo_screenwidth()
                screen_h = monitor.winfo_screenheight()
            except Exception:
                screen_w, screen_h = 1280, 720
            return max(320, screen_w - 120), max(240, screen_h - 180)

        def clamp(value, min_value, max_value):
            return max(min_value, min(value, max_value))

        def update_canvas_image(image):
            max_w, max_h = get_preview_limit()
            scale = min(max_w / image.width, max_h / image.height, 1.0)
            display_w = max(1, int(image.width * scale))
            display_h = max(1, int(image.height * scale))

            if scale < 1.0:
                resampling = getattr(Image, "Resampling", Image).LANCZOS
                display_image = image.resize((display_w, display_h), resampling)
            else:
                display_image = image

            state["image"] = image
            state["scale"] = scale
            state["display_size"] = (display_w, display_h)
            state["photo"] = ImageTk.PhotoImage(display_image)

            canvas.config(width=display_w, height=display_h)
            canvas.delete("all")
            state["image_id"] = canvas.create_image(0, 0, anchor="nw", image=state["photo"])
            state["rect_id"] = None

        def refresh_preview():
            if state["closed"]:
                return
            if not state["selecting"] and not state["confirming"]:
                image = self._capture_obs_frame(None)
                if image:
                    update_canvas_image(image)
            monitor.after(self._PREVIEW_REFRESH_MS, refresh_preview)

        magnifier_update, magnifier_hide = self._create_obs_magnifier(monitor, canvas, state)

        def on_mouse_move(event):
            magnifier_update(event)

        def on_mouse_down(event):
            magnifier_update(event)
            width, height = state["display_size"]
            x = clamp(event.x, 0, width)
            y = clamp(event.y, 0, height)
            state["selecting"] = True
            state["start"] = (x, y)
            if state["rect_id"]:
                canvas.delete(state["rect_id"])
            state["rect_id"] = canvas.create_rectangle(x, y, x, y, outline="#00ff66", width=2)

        def on_mouse_drag(event):
            if not state["selecting"] or not state["start"]:
                return
            magnifier_update(event)
            width, height = state["display_size"]
            x = clamp(event.x, 0, width)
            y = clamp(event.y, 0, height)
            start_x, start_y = state["start"]
            canvas.coords(state["rect_id"], start_x, start_y, x, y)

        def on_mouse_up(event):
            if not state["selecting"] or not state["start"]:
                return

            width, height = state["display_size"]
            end_x = clamp(event.x, 0, width)
            end_y = clamp(event.y, 0, height)
            start_x, start_y = state["start"]
            state["selecting"] = False
            state["start"] = None
            magnifier_hide()

            left = min(start_x, end_x)
            top = min(start_y, end_y)
            right = max(start_x, end_x)
            bottom = max(start_y, end_y)
            if right - left < 3 or bottom - top < 3:
                messagebox.showwarning("警告", "选择的区域太小，请重新选择", parent=monitor)
                return

            scale = state["scale"] or 1.0
            image = state["image"]
            region = (
                clamp(int(left / scale), 0, image.width),
                clamp(int(top / scale), 0, image.height),
                clamp(int(right / scale), 0, image.width),
                clamp(int(bottom / scale), 0, image.height),
            )
            if region[2] <= region[0] or region[3] <= region[1]:
                messagebox.showwarning("警告", "选择的区域无效，请重新选择", parent=monitor)
                return

            cropped = image.crop(region)
            show_confirm_dialog(cropped)

        def show_confirm_dialog(cropped):
            state["confirming"] = True

            confirm = tk.Toplevel(monitor)
            confirm.title("确认OBS模板截图")
            confirm.configure(bg="#1f1f1f")
            confirm.transient(monitor)
            confirm.attributes("-topmost", True)

            tk.Label(
                confirm,
                text="请确认截取的模板图片，确认后会保存到当前模板路径。",
                bg="#1f1f1f",
                fg="#ffffff",
                padx=10,
                pady=8,
                anchor="w"
            ).pack(fill="x")

            preview_canvas = tk.Canvas(confirm, bg="#000000", highlightthickness=0)
            preview_canvas.pack(padx=10, pady=(0, 10))

            max_w, max_h = 720, 480
            scale = min(max_w / cropped.width, max_h / cropped.height, 1.0)
            preview_w = max(1, int(cropped.width * scale))
            preview_h = max(1, int(cropped.height * scale))
            if scale < 1.0:
                resampling = getattr(Image, "Resampling", Image).LANCZOS
                preview_image = cropped.resize((preview_w, preview_h), resampling)
            else:
                preview_image = cropped

            preview_photo = ImageTk.PhotoImage(preview_image)
            preview_canvas.config(width=preview_w, height=preview_h)
            preview_canvas.create_image(0, 0, anchor="nw", image=preview_photo)
            preview_canvas.image = preview_photo

            button_frame = tk.Frame(confirm, bg="#1f1f1f")
            button_frame.pack(fill="x", padx=10, pady=(0, 10))

            def close_confirm():
                state["confirming"] = False
                try:
                    confirm.grab_release()
                except Exception:
                    pass
                if confirm.winfo_exists():
                    confirm.destroy()
                if not state["closed"] and monitor.winfo_exists():
                    monitor.grab_set()

            def save_confirmed():
                close_confirm()
                close_monitor()
                self._save_obs_template(cropped)

            def reselect():
                close_confirm()
                if state["rect_id"]:
                    canvas.delete(state["rect_id"])
                    state["rect_id"] = None

            def cancel_all():
                close_confirm()
                close_monitor()

            tk.Button(button_frame, text="保存", width=10, command=save_confirmed).pack(side="right", padx=(8, 0))
            tk.Button(button_frame, text="重新选择", width=10, command=reselect).pack(side="right", padx=(8, 0))
            tk.Button(button_frame, text="取消", width=10, command=cancel_all).pack(side="right")

            confirm.protocol("WM_DELETE_WINDOW", reselect)
            confirm.bind("<Escape>", lambda event: reselect())
            confirm.update_idletasks()
            try:
                width = confirm.winfo_width()
                height = confirm.winfo_height()
                x = monitor.winfo_rootx() + max(0, (monitor.winfo_width() - width) // 2)
                y = monitor.winfo_rooty() + max(0, (monitor.winfo_height() - height) // 2)
                confirm.geometry(f"+{x}+{y}")
            except Exception:
                pass
            confirm.focus_set()
            confirm.grab_set()

        def close_monitor(event=None):
            state["closed"] = True
            magnifier_hide()
            try:
                monitor.grab_release()
            except Exception:
                pass
            if monitor.winfo_exists():
                monitor.destroy()

        canvas.bind("<Motion>", on_mouse_move)
        canvas.bind("<Button-1>", on_mouse_down)
        canvas.bind("<B1-Motion>", on_mouse_drag)
        canvas.bind("<ButtonRelease-1>", on_mouse_up)
        monitor.bind("<Escape>", close_monitor)
        monitor.protocol("WM_DELETE_WINDOW", close_monitor)

        update_canvas_image(initial_image)
        monitor.update_idletasks()
        try:
            width = monitor.winfo_width()
            height = monitor.winfo_height()
            screen_w = monitor.winfo_screenwidth()
            screen_h = monitor.winfo_screenheight()
            x = max(0, (screen_w - width) // 2)
            y = max(0, (screen_h - height) // 2)
            monitor.geometry(f"+{x}+{y}")
        except Exception:
            pass
        monitor.focus_set()
        monitor.grab_set()
        monitor.after(self._PREVIEW_REFRESH_MS, refresh_preview)

    def _save_obs_template(self, screenshot):
        import os
        import time
        from tkinter import messagebox

        try:
            project_root = self._get_project_root()
            if not project_root:
                self.app.deiconify()
                messagebox.showerror("错误", "请先保存项目，再进行OBS截图操作")
                return

            image_dir = os.path.join(project_root, "images", "templates")
            if not os.path.exists(image_dir):
                os.makedirs(image_dir)

            if not screenshot:
                messagebox.showerror("错误", "无法从OBS摄像头获取截图")
                return

            timestamp = time.strftime("%Y%m%d_%H%M%S")
            filename = f"obs_template_{timestamp}.png"
            save_path = os.path.join(image_dir, filename)
            screenshot.save(save_path)

            from bt_utils.path_resolver import PathResolver
            resolver = PathResolver(project_root)
            relative_path = resolver.to_relative(save_path)

            self.full_path = relative_path
            self.var.set(filename)
            self.on_change(self.key, relative_path)
            messagebox.showinfo("成功", f"OBS截图已保存到:\n{relative_path}")
        except Exception as e:
            if self.app:
                self.app.deiconify()
            messagebox.showerror("错误", f"保存OBS截图失败: {str(e)}")

    def _get_panel_config(self):
        parent = self.master
        while parent is not None:
            if hasattr(parent, "_get_current_config"):
                return parent._get_current_config()
            parent = getattr(parent, "master", None)
        return {}


class OBSRegionField(OBSFrameMixin, FieldWidget):
    _PREVIEW_REFRESH_MS = 200

    def __init__(self, master, label: str, key: str, on_change: Callable,
                 app=None, **kwargs):
        self.app = app
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()

    def _create_widget(self):
        input_frame = ctk.CTkFrame(self, fg_color="transparent")
        input_frame.pack(fill="x")

        self.var = tk.StringVar(value="")
        self.entry = ctk.CTkEntry(
            input_frame,
            textvariable=self.var,
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['bg_tertiary'],
            border_color=self._dark_colors['border'],
            text_color=self._dark_colors['text_primary'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius']
        )
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, Theme.DIMENSIONS['spacing_xs']))
        self.entry.bind("<FocusOut>", lambda e: self._parse_and_save())
        self.entry.bind("<Return>", self._on_return)

        self.select_btn = ctk.CTkButton(
            input_frame,
            text="框选",
            font=Theme.get_font('sm'),
            width=60,
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['primary'],
            hover_color=self._dark_colors['primary_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
        )
        self.select_btn.pack(side="right")
        self.select_btn.bind("<ButtonRelease-1>", lambda e: self._start_selection())

    def _on_return(self, event):
        self._parse_and_save()
        self.entry.selection_clear()
        self.master.focus_set()
        return "break"

    def _parse_and_save(self):
        self.on_change(self.key, self.get_value())

    def set_value(self, value: Any):
        if isinstance(value, (list, tuple)):
            self.var.set(",".join(str(item) for item in value))
        else:
            self.var.set(str(value or ""))

    def get_value(self) -> Any:
        text = self.var.get().strip()
        if not text:
            return None
        try:
            parts = [int(part.strip()) for part in text.split(",")]
            if len(parts) == 4:
                return parts
        except (TypeError, ValueError):
            pass
        return text

    def _start_selection(self):
        from tkinter import messagebox

        try:
            if not self.app:
                messagebox.showerror("错误", "应用实例未初始化")
                return

            screenshot = self._capture_obs_frame(None)
            if not screenshot:
                messagebox.showerror("错误", "无法从OBS摄像头获取画面")
                return

            self._open_obs_region_selector(screenshot)
        except Exception as e:
            messagebox.showerror("错误", f"OBS区域框选失败: {str(e)}")

    def _capture_obs_frame(self, region):
        return super()._capture_obs_frame(region)

    def _open_obs_region_selector(self, initial_image):
        from PIL import Image, ImageTk
        from tkinter import messagebox

        monitor = tk.Toplevel(self.app)
        monitor.title("OBS检测区域框选")
        monitor.configure(bg="#1f1f1f")
        monitor.transient(self.app)
        monitor.attributes("-topmost", True)

        info_label = tk.Label(
            monitor,
            text="在OBS画面中按住鼠标左键拖拽选择检测区域，松开后确认。按Esc取消。",
            bg="#1f1f1f",
            fg="#ffffff",
            padx=10,
            pady=8,
            anchor="w"
        )
        info_label.pack(fill="x")

        canvas = tk.Canvas(monitor, bg="#000000", highlightthickness=0, cursor="cross")
        canvas.pack(padx=10, pady=(0, 10))

        state = {
            "image": initial_image,
            "photo": None,
            "scale": 1.0,
            "display_size": (initial_image.width, initial_image.height),
            "image_id": None,
            "rect_id": None,
            "start": None,
            "selecting": False,
            "confirming": False,
            "closed": False,
        }

        def get_preview_limit():
            try:
                screen_w = monitor.winfo_screenwidth()
                screen_h = monitor.winfo_screenheight()
            except Exception:
                screen_w, screen_h = 1280, 720
            return max(320, screen_w - 120), max(240, screen_h - 180)

        def clamp(value, min_value, max_value):
            return max(min_value, min(value, max_value))

        def update_canvas_image(image):
            max_w, max_h = get_preview_limit()
            scale = min(max_w / image.width, max_h / image.height, 1.0)
            display_w = max(1, int(image.width * scale))
            display_h = max(1, int(image.height * scale))

            if scale < 1.0:
                resampling = getattr(Image, "Resampling", Image).LANCZOS
                display_image = image.resize((display_w, display_h), resampling)
            else:
                display_image = image

            state["image"] = image
            state["scale"] = scale
            state["display_size"] = (display_w, display_h)
            state["photo"] = ImageTk.PhotoImage(display_image)

            canvas.config(width=display_w, height=display_h)
            canvas.delete("all")
            state["image_id"] = canvas.create_image(0, 0, anchor="nw", image=state["photo"])
            state["rect_id"] = None

        def refresh_preview():
            if state["closed"]:
                return
            if not state["selecting"] and not state["confirming"]:
                image = self._capture_obs_frame(None)
                if image:
                    update_canvas_image(image)
            monitor.after(self._PREVIEW_REFRESH_MS, refresh_preview)

        magnifier_update, magnifier_hide = self._create_obs_magnifier(monitor, canvas, state)

        def on_mouse_move(event):
            magnifier_update(event)

        def on_mouse_down(event):
            magnifier_update(event)
            width, height = state["display_size"]
            x = clamp(event.x, 0, width)
            y = clamp(event.y, 0, height)
            state["selecting"] = True
            state["start"] = (x, y)
            if state["rect_id"]:
                canvas.delete(state["rect_id"])
            state["rect_id"] = canvas.create_rectangle(x, y, x, y, outline="#00ff66", width=2)

        def on_mouse_drag(event):
            if not state["selecting"] or not state["start"]:
                return
            magnifier_update(event)
            width, height = state["display_size"]
            x = clamp(event.x, 0, width)
            y = clamp(event.y, 0, height)
            start_x, start_y = state["start"]
            canvas.coords(state["rect_id"], start_x, start_y, x, y)

        def on_mouse_up(event):
            if not state["selecting"] or not state["start"]:
                return

            width, height = state["display_size"]
            end_x = clamp(event.x, 0, width)
            end_y = clamp(event.y, 0, height)
            start_x, start_y = state["start"]
            state["selecting"] = False
            state["start"] = None
            magnifier_hide()

            left = min(start_x, end_x)
            top = min(start_y, end_y)
            right = max(start_x, end_x)
            bottom = max(start_y, end_y)
            if right - left < 3 or bottom - top < 3:
                messagebox.showwarning("警告", "选择的区域太小，请重新选择", parent=monitor)
                return

            scale = state["scale"] or 1.0
            image = state["image"]
            region = (
                clamp(int(left / scale), 0, image.width),
                clamp(int(top / scale), 0, image.height),
                clamp(int(right / scale), 0, image.width),
                clamp(int(bottom / scale), 0, image.height),
            )
            if region[2] <= region[0] or region[3] <= region[1]:
                messagebox.showwarning("警告", "选择的区域无效，请重新选择", parent=monitor)
                return

            show_confirm_dialog(region, image.crop(region))

        def show_confirm_dialog(region, cropped):
            state["confirming"] = True

            confirm = tk.Toplevel(monitor)
            confirm.title("确认OBS检测区域")
            confirm.configure(bg="#1f1f1f")
            confirm.transient(monitor)
            confirm.attributes("-topmost", True)

            tk.Label(
                confirm,
                text=f"确认使用检测区域: {region[0]},{region[1]},{region[2]},{region[3]}",
                bg="#1f1f1f",
                fg="#ffffff",
                padx=10,
                pady=8,
                anchor="w"
            ).pack(fill="x")

            preview_canvas = tk.Canvas(confirm, bg="#000000", highlightthickness=0)
            preview_canvas.pack(padx=10, pady=(0, 10))

            max_w, max_h = 720, 480
            scale = min(max_w / cropped.width, max_h / cropped.height, 1.0)
            preview_w = max(1, int(cropped.width * scale))
            preview_h = max(1, int(cropped.height * scale))
            if scale < 1.0:
                resampling = getattr(Image, "Resampling", Image).LANCZOS
                preview_image = cropped.resize((preview_w, preview_h), resampling)
            else:
                preview_image = cropped

            preview_photo = ImageTk.PhotoImage(preview_image)
            preview_canvas.config(width=preview_w, height=preview_h)
            preview_canvas.create_image(0, 0, anchor="nw", image=preview_photo)
            preview_canvas.image = preview_photo

            button_frame = tk.Frame(confirm, bg="#1f1f1f")
            button_frame.pack(fill="x", padx=10, pady=(0, 10))

            def close_confirm():
                state["confirming"] = False
                try:
                    confirm.grab_release()
                except Exception:
                    pass
                if confirm.winfo_exists():
                    confirm.destroy()
                if not state["closed"] and monitor.winfo_exists():
                    monitor.grab_set()

            def use_region():
                self.var.set(f"{region[0]},{region[1]},{region[2]},{region[3]}")
                self.on_change(self.key, list(region))
                close_confirm()
                close_monitor()

            def reselect():
                close_confirm()
                if state["rect_id"]:
                    canvas.delete(state["rect_id"])
                    state["rect_id"] = None

            def cancel_all():
                close_confirm()
                close_monitor()

            tk.Button(button_frame, text="使用区域", width=10, command=use_region).pack(side="right", padx=(8, 0))
            tk.Button(button_frame, text="重新选择", width=10, command=reselect).pack(side="right", padx=(8, 0))
            tk.Button(button_frame, text="取消", width=10, command=cancel_all).pack(side="right")

            confirm.protocol("WM_DELETE_WINDOW", reselect)
            confirm.bind("<Escape>", lambda event: reselect())
            confirm.update_idletasks()
            try:
                width = confirm.winfo_width()
                height = confirm.winfo_height()
                x = monitor.winfo_rootx() + max(0, (monitor.winfo_width() - width) // 2)
                y = monitor.winfo_rooty() + max(0, (monitor.winfo_height() - height) // 2)
                confirm.geometry(f"+{x}+{y}")
            except Exception:
                pass
            confirm.focus_set()
            confirm.grab_set()

        def close_monitor(event=None):
            state["closed"] = True
            magnifier_hide()
            try:
                monitor.grab_release()
            except Exception:
                pass
            if monitor.winfo_exists():
                monitor.destroy()

        canvas.bind("<Motion>", on_mouse_move)
        canvas.bind("<Button-1>", on_mouse_down)
        canvas.bind("<B1-Motion>", on_mouse_drag)
        canvas.bind("<ButtonRelease-1>", on_mouse_up)
        monitor.bind("<Escape>", close_monitor)
        monitor.protocol("WM_DELETE_WINDOW", close_monitor)

        update_canvas_image(initial_image)
        monitor.update_idletasks()
        try:
            width = monitor.winfo_width()
            height = monitor.winfo_height()
            screen_w = monitor.winfo_screenwidth()
            screen_h = monitor.winfo_screenheight()
            x = max(0, (screen_w - width) // 2)
            y = max(0, (screen_h - height) // 2)
            monitor.geometry(f"+{x}+{y}")
        except Exception:
            pass
        monitor.focus_set()
        monitor.grab_set()
        monitor.after(self._PREVIEW_REFRESH_MS, refresh_preview)

    def _get_panel_config(self):
        parent = self.master
        while parent is not None:
            if hasattr(parent, "_get_current_config"):
                return parent._get_current_config()
            parent = getattr(parent, "master", None)
        return {}


class SerialPortField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, **kwargs):
        self._ports = []
        self._display_to_port = {}
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()

    def _create_widget(self):
        input_frame = ctk.CTkFrame(self, fg_color="transparent")
        input_frame.pack(fill="x")

        self.var = tk.StringVar(value="")

        self.refresh_btn = ctk.CTkButton(
            input_frame,
            text="刷新",
            font=Theme.get_font('sm'),
            width=50,
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['info'],
            hover_color=self._dark_colors['info_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
            command=self.refresh_options
        )
        self.refresh_btn.pack(side="right", padx=(Theme.DIMENSIONS['spacing_xs'], 0))

        self.menu = ctk.CTkOptionMenu(
            input_frame,
            variable=self.var,
            values=[],
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['bg_tertiary'],
            button_color=self._dark_colors['border'],
            button_hover_color=self._dark_colors['node_selected'],
            text_color=self._dark_colors['text_primary'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
            command=self._on_selected
        )
        self.menu.pack(side="left", fill="x", expand=True)
        self.refresh_options()

    def refresh_options(self):
        current_port = self.get_value()
        try:
            from bt_utils.ch9392_serial import list_serial_ports
            self._ports = list_serial_ports()
        except Exception:
            self._ports = []

        self._display_to_port = {}
        display_values = []
        for item in self._ports:
            port = item.get("port", "")
            if not port:
                continue
            name = item.get("name", "未知串口") or "未知串口"
            display = f"{port} {name}"
            self._display_to_port[display] = port
            display_values.append(display)

        if current_port and current_port not in self._display_to_port.values():
            display = f"{current_port} 未知串口"
            self._display_to_port[display] = current_port
            display_values.insert(0, display)

        if not display_values:
            display_values = ["未检测到串口"]

        self.menu.configure(values=display_values)
        if current_port:
            for display, port in self._display_to_port.items():
                if port == current_port:
                    self.var.set(display)
                    break
        else:
            self.var.set(display_values[0])

    def _on_selected(self, choice: str):
        port = self._display_to_port.get(choice, "")
        self.on_change(self.key, port)

    def set_value(self, value: Any):
        port = str(value or "")
        if port and port not in self._display_to_port.values():
            display = f"{port} 未知串口"
            self._display_to_port[display] = port
            current_values = list(self._display_to_port.keys())
            if "未检测到串口" in current_values:
                current_values.remove("未检测到串口")
            self.menu.configure(values=current_values)
        if port:
            for display, item_port in self._display_to_port.items():
                if item_port == port:
                    self.var.set(display)
                    return
        elif self.var.get() == "未检测到串口":
            return

    def get_value(self) -> Any:
        return self._display_to_port.get(self.var.get(), "")


class CH9392ConfigField(FileField):
    def _browse(self):
        initial_dir = os.path.dirname(self.full_path) if self.full_path else os.path.dirname(DEFAULT_CH9392_CONFIG_PATH)
        file_path = filedialog.askopenfilename(
            initialdir=initial_dir,
            title="选择CH9392配置文件",
            filetypes=[("JSON文件", "*.json"), ("所有文件", "*.*")]
        )
        if not file_path:
            return
        self.full_path = file_path
        self.var.set(os.path.basename(file_path))
        self.on_change(self.key, file_path)

    def set_value(self, value: Any):
        super().set_value(value or DEFAULT_CH9392_CONFIG_PATH)


class CommandTableButtonField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, app=None, **kwargs):
        self.app = app
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()

    def _create_widget(self):
        self.btn = ctk.CTkButton(
            self,
            text="查看指令发送表",
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['info'],
            hover_color=self._dark_colors['info_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
            command=self._open_table
        )
        self.btn.pack(anchor="w")

    def _open_table(self):
        from tkinter import messagebox

        path = self._get_config_path()
        if not path or not os.path.exists(path):
            messagebox.showerror("错误", f"指令发送表不存在:\n{path}")
            return

        try:
            import platform
            import subprocess
            if platform.system() == "Windows":
                os.startfile(path)
            elif platform.system() == "Darwin":
                subprocess.run(["open", path])
            else:
                subprocess.run(["xdg-open", path])
        except Exception as e:
            messagebox.showerror("错误", f"打开指令发送表失败: {e}")

    def _get_config_path(self):
        parent = self.master
        while parent is not None:
            if hasattr(parent, "_get_current_config"):
                config = parent._get_current_config()
                path = config.get("ch9392_config_path") or DEFAULT_CH9392_CONFIG_PATH
                if isinstance(path, str) and path.startswith("./"):
                    project_root = self._get_project_root()
                    if project_root:
                        return os.path.normpath(os.path.join(project_root, path[2:]))
                return path
            parent = getattr(parent, "master", None)
        return DEFAULT_CH9392_CONFIG_PATH

    def _get_project_root(self):
        if self.app and hasattr(self.app, 'behavior_tree'):
            editor = self.app.behavior_tree
            if hasattr(editor, 'project_root') and editor.project_root:
                return editor.project_root
        return None

    def set_value(self, value: Any):
        pass

    def get_value(self) -> Any:
        return None


class TestKeyButtonField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, **kwargs):
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()

    def _create_widget(self):
        self.btn = ctk.CTkButton(
            self,
            text="测试按键",
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['success'],
            hover_color=self._dark_colors['success_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
            command=self._on_test
        )
        self.btn.pack(anchor="w")

    def _on_test(self):
        config = self._get_current_config()
        serial_port = config.get("serial_port", "")
        key = config.get("key", "")
        action = config.get("action", "press")
        duration = config.get("duration", 100)
        duration_random = config.get("duration_random", 0)
        baudrate = config.get("serial_baudrate", 9600)
        command_config = config.get("ch9392_config_path", "")

        if not serial_port:
            messagebox.showwarning("警告", "未选择串口设备")
            return
        if not key:
            messagebox.showwarning("警告", "未配置按键")
            return

        self.btn.configure(state="disabled", text="测试中...")

        def run_test():
            try:
                from bt_utils.ch9392_serial import CH9392SerialManager
                from bt_utils.helpers import get_random_duration

                sent = CH9392SerialManager().send_key(
                    port=serial_port,
                    key=key,
                    action=action,
                    duration_ms=get_random_duration(int(duration or 0), int(duration_random or 0)),
                    config_path=command_config,
                    baudrate=int(baudrate or 0),
                )
                if sent:
                    self.after(0, lambda: messagebox.showinfo("成功", f"已通过 {serial_port} 发送 {key} {action}"))
                else:
                    self.after(0, lambda: messagebox.showerror("失败", f"打开串口失败，未发送指令: {serial_port}"))
            except Exception as e:
                self.after(0, lambda e=e: messagebox.showerror("错误", f"测试按键失败: {e}"))
            finally:
                self.after(0, lambda: self.btn.configure(state="normal", text="测试按键"))

        threading.Thread(target=run_test, daemon=True).start()

    def _get_current_config(self) -> Dict[str, Any]:
        parent = self.master
        while parent is not None:
            if hasattr(parent, "_get_current_config"):
                return parent._get_current_config()
            parent = getattr(parent, "master", None)
        return {}

    def set_value(self, value: Any):
        pass

    def get_value(self) -> Any:
        return None


class KeyField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, **kwargs):
        self._listening = False
        self._pynput_listener = None
        self._timeout_id = None
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()
    
    def _create_widget(self):
        input_frame = ctk.CTkFrame(self, fg_color="transparent")
        input_frame.pack(fill="x")
        
        self.var = tk.StringVar(value="")
        
        self.entry = ctk.CTkEntry(
            input_frame,
            textvariable=self.var,
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['bg_tertiary'],
            border_color=self._dark_colors['border'],
            text_color=self._dark_colors['text_primary'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
            state="disabled"
        )
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, Theme.DIMENSIONS['spacing_xs']))
        
        self.btn = ctk.CTkButton(
            input_frame,
            text="修改",
            font=Theme.get_font('sm'),
            width=60,
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['primary'],
            hover_color=self._dark_colors['primary_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
        )
        self.btn.pack(side="right")
        self.btn.bind("<ButtonRelease-1>", lambda e: self._start_listening())
    
    def _start_listening(self):
        if self._listening:
            self._stop_listening()
            return
        
        self._listening = True
        self.btn.configure(text="取消", fg_color=self._dark_colors['warning'])
        
        try:
            toplevel = self.winfo_toplevel()
            if hasattr(toplevel, 'set_keyfield_active'):
                toplevel.set_keyfield_active(True)
        except Exception:
            pass
        
        from pynput import keyboard
        from bt_utils.key_name_resolver import resolve_key_name
        
        def on_press(key):
            key_name = resolve_key_name(key)
            if key_name:
                try:
                    self.after(0, lambda: self._on_key_captured(key_name))
                except Exception:
                    pass
                return False
        
        self._pynput_listener = keyboard.Listener(on_press=on_press)
        self._pynput_listener.start()
        
        self._timeout_id = self.after(10000, self._stop_listening)
    
    def _on_key_captured(self, key_name: str):
        if not self._listening:
            return
        
        self.var.set(key_name)
        self.on_change(self.key, key_name)
        self._stop_listening()
    
    def _stop_listening(self):
        self._listening = False
        
        if self._pynput_listener:
            try:
                self._pynput_listener.stop()
            except Exception:
                pass
            self._pynput_listener = None
        
        if self._timeout_id:
            self.after_cancel(self._timeout_id)
            self._timeout_id = None
        
        try:
            toplevel = self.winfo_toplevel()
            if hasattr(toplevel, 'set_keyfield_active'):
                toplevel.set_keyfield_active(False)
        except Exception:
            pass
        
        try:
            if self.winfo_exists():
                self.btn.configure(text="修改", fg_color=self._dark_colors['primary'])
        except Exception:
            pass
    
    def set_value(self, value: Any):
        self.var.set(str(value or ""))
    
    def get_value(self) -> Any:
        return self.var.get()


class PositionField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, app, **kwargs):
        self.app = app
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()
    
    def _create_widget(self):
        input_frame = ctk.CTkFrame(self, fg_color="transparent")
        input_frame.pack(fill="x")
        
        self.var = tk.StringVar(value="未选择")
        
        self.entry = ctk.CTkEntry(
            input_frame,
            textvariable=self.var,
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['bg_tertiary'],
            border_color=self._dark_colors['border'],
            text_color=self._dark_colors['text_primary'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius']
        )
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, Theme.DIMENSIONS['spacing_xs']))
        self.entry.bind("<FocusOut>", lambda e: self._parse_and_change())
        
        self.btn = ctk.CTkButton(
            input_frame,
            text="获取",
            font=Theme.get_font('sm'),
            width=60,
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['primary'],
            hover_color=self._dark_colors['primary_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
        )
        self.btn.pack(side="right")
        self.btn.bind("<ButtonRelease-1>", lambda e: self._pick_position())
    
    def _parse_and_change(self):
        try:
            parts = self.var.get().replace(" ", "").split(",")
            if len(parts) >= 2:
                value = [int(parts[0]), int(parts[1])]
                self.on_change(self.key, value)
        except (ValueError, AttributeError):
            pass
    
    def _pick_position(self):
        import time
        from bt_utils.magnifier import MagnifierWindow
        
        try:
            import screeninfo
            
            self.app.iconify()
            
            time.sleep(0.2)
            
            monitors = screeninfo.get_monitors()
            min_x = min(monitor.x for monitor in monitors)
            min_y = min(monitor.y for monitor in monitors)
            max_x = max(monitor.x + monitor.width for monitor in monitors)
            max_y = max(monitor.y + monitor.height for monitor in monitors)
            
            select_window = tk.Toplevel(self.app)
            select_window.geometry(f"{max_x - min_x}x{max_y - min_y}+{min_x}+{min_y}")
            select_window.overrideredirect(True)
            select_window.attributes("-alpha", 0.2)
            select_window.attributes("-topmost", True)
            select_window.configure(cursor="crosshair", bg=self._dark_colors['primary'])
            
            label = tk.Label(
                select_window, 
                text="点击选择位置", 
                font=("Microsoft YaHei", 24), 
                bg=self._dark_colors['primary'], 
                fg="#FFFFFF"
            )
            label.place(relx=0.5, rely=0.5, anchor="center")
            
            magnifier = MagnifierWindow(zoom_factor=4, size=150)
            magnifier_shown = [False]
            
            def on_mouse_move(event):
                if not magnifier_shown[0]:
                    magnifier.show(event.x_root, event.y_root)
                    magnifier_shown[0] = True
                else:
                    magnifier.update(event.x_root, event.y_root)
            
            def on_click(event):
                magnifier.hide()
                magnifier_shown[0] = False
                x, y = event.x_root, event.y_root
                
                bound_window = self._get_bound_window()
                if bound_window:
                    from bt_utils.coordinate import CoordinateConverter
                    original_pos = (x, y)
                    converted = CoordinateConverter.absolute_to_client(x, y, bound_window)
                    if converted:
                        x, y = converted
                        LogManager.debug_print(f"[DEBUG] PositionField: 坐标转换 屏幕绝对{original_pos} -> 窗口相对{(x, y)}, hwnd={bound_window}")
                    else:
                        LogManager.debug_print(f"[DEBUG] PositionField: 坐标转换失败, 使用屏幕绝对坐标{(x, y)}")
                else:
                    LogManager.debug_print(f"[DEBUG] PositionField: 未绑定窗口, 使用屏幕绝对坐标{(x, y)}")
                
                self.var.set(f"{x}, {y}")
                self.on_change(self.key, [x, y])
                select_window.destroy()
                self.app.deiconify()
            
            def on_escape(e):
                magnifier.hide()
                magnifier_shown[0] = False
                select_window.destroy()
                self.app.deiconify()
            
            select_window.bind("<Motion>", on_mouse_move)
            select_window.bind("<Button-1>", on_click)
            select_window.bind("<Escape>", on_escape)
            select_window.focus_set()
            select_window.grab_set()
            
        except ImportError:
            self.app.deiconify()
            messagebox.showerror("错误", "screeninfo库未安装，无法支持位置选择。\n请运行 'pip install screeninfo' 安装该库。")
        except Exception as e:
            self.app.deiconify()
            messagebox.showerror("错误", f"位置选择失败: {str(e)}")
    
    def set_value(self, value: Any):
        if isinstance(value, (list, tuple)) and len(value) >= 2:
            self.var.set(f"{value[0]}, {value[1]}")
        else:
            self.var.set(str(value or "未选择"))
    
    def get_value(self) -> Any:
        try:
            parts = self.var.get().replace(" ", "").split(",")
            if len(parts) >= 2:
                return [int(parts[0]), int(parts[1])]
            return None
        except (ValueError, AttributeError):
            return None
    
    def _get_bound_window(self):
        if self.app and hasattr(self.app, 'behavior_tree'):
            editor = self.app.behavior_tree
            if hasattr(editor, 'get_start_node'):
                start_node = editor.get_start_node()
                if start_node and hasattr(start_node, 'config'):
                    bind_window = start_node.config.get_bool("bind_window", False)
                    if bind_window:
                        window_title = start_node.config.get("window_title", "")
                        window_pid = start_node.config.get_int("window_pid", 0)
                        if window_title or window_pid:
                            from bt_utils.window_manager import WindowManager
                            hwnd, _ = WindowManager.find_window_smart(
                                window_pid if window_pid > 0 else None,
                                window_title
                            )
                            return hwnd
        return None


class OffsetField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, app, **kwargs):
        self.app = app
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()
    
    def _create_widget(self):
        input_frame = ctk.CTkFrame(self, fg_color="transparent")
        input_frame.pack(fill="x")
        
        self.var = tk.StringVar(value="0, 0")
        
        self.entry = ctk.CTkEntry(
            input_frame,
            textvariable=self.var,
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['bg_tertiary'],
            border_color=self._dark_colors['border'],
            text_color=self._dark_colors['text_primary'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius']
        )
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, Theme.DIMENSIONS['spacing_xs']))
        self.entry.bind("<FocusOut>", lambda e: self._parse_and_change())
        
        self.btn = ctk.CTkButton(
            input_frame,
            text="测量",
            font=Theme.get_font('sm'),
            width=60,
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['primary'],
            hover_color=self._dark_colors['primary_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
        )
        self.btn.pack(side="right")
        self.btn.bind("<ButtonRelease-1>", lambda e: self._measure_offset())
    
    def _parse_and_change(self):
        try:
            parts = self.var.get().replace(" ", "").split(",")
            if len(parts) >= 2:
                value = [int(parts[0]), int(parts[1])]
                self.on_change(self.key, value)
        except (ValueError, AttributeError):
            pass
    
    def _measure_offset(self):
        import time
        from bt_utils.magnifier import MagnifierWindow
        
        try:
            import screeninfo
            
            self.app.iconify()
            time.sleep(0.2)
            
            monitors = screeninfo.get_monitors()
            min_x = min(monitor.x for monitor in monitors)
            min_y = min(monitor.y for monitor in monitors)
            max_x = max(monitor.x + monitor.width for monitor in monitors)
            max_y = max(monitor.y + monitor.height for monitor in monitors)
            
            select_window = tk.Toplevel(self.app)
            select_window.geometry(f"{max_x - min_x}x{max_y - min_y}+{min_x}+{min_y}")
            select_window.overrideredirect(True)
            select_window.attributes("-alpha", 0.2)
            select_window.attributes("-topmost", True)
            select_window.configure(cursor="crosshair", bg=self._dark_colors['primary'])
            
            label = tk.Label(
                select_window,
                text="第一步：点击参考点（检测目标位置）",
                font=("Microsoft YaHei", 24),
                bg=self._dark_colors['primary'],
                fg="#FFFFFF"
            )
            label.place(relx=0.5, rely=0.5, anchor="center")
            
            magnifier = MagnifierWindow(zoom_factor=4, size=150)
            magnifier_shown = [False]
            reference_point = [None]
            
            def on_mouse_move(event):
                if not magnifier_shown[0]:
                    magnifier.show(event.x_root, event.y_root)
                    magnifier_shown[0] = True
                else:
                    magnifier.update(event.x_root, event.y_root)
            
            def on_click(event):
                if reference_point[0] is None:
                    reference_point[0] = (event.x_root, event.y_root)
                    label.config(text="第二步：点击目标点（实际操作位置）")
                else:
                    magnifier.hide()
                    magnifier_shown[0] = False
                    target_point = (event.x_root, event.y_root)
                    offset_x = target_point[0] - reference_point[0][0]
                    offset_y = target_point[1] - reference_point[0][1]
                    self.var.set(f"{offset_x}, {offset_y}")
                    self.on_change(self.key, [offset_x, offset_y])
                    select_window.destroy()
                    self.app.deiconify()
            
            def on_escape(e):
                magnifier.hide()
                magnifier_shown[0] = False
                select_window.destroy()
                self.app.deiconify()
            
            select_window.bind("<Motion>", on_mouse_move)
            select_window.bind("<Button-1>", on_click)
            select_window.bind("<Escape>", on_escape)
            select_window.focus_set()
            select_window.grab_set()
            
        except ImportError:
            self.app.deiconify()
            messagebox.showerror("错误", "screeninfo库未安装，无法支持偏移测量。\n请运行 'pip install screeninfo' 安装该库。")
        except Exception as e:
            self.app.deiconify()
            messagebox.showerror("错误", f"偏移测量失败: {str(e)}")
    
    def set_value(self, value: Any):
        if value is not None:
            if isinstance(value, (list, tuple)) and len(value) >= 2:
                self.var.set(f"{value[0]}, {value[1]}")
            else:
                self.var.set("0, 0")
        else:
            self.var.set("0, 0")
    
    def get_value(self) -> Any:
        try:
            parts = self.var.get().replace(" ", "").split(",")
            if len(parts) >= 2:
                return [int(parts[0]), int(parts[1])]
            return [0, 0]
        except (ValueError, AttributeError):
            return [0, 0]


class RegionOffsetField(FieldWidget):
    def __init__(self, master, label, key, on_change, app, **kwargs):
        self.app = app
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()

    def _create_widget(self):
        input_frame = ctk.CTkFrame(self, fg_color="transparent")
        input_frame.pack(fill="x")

        self.var = tk.StringVar(value="-50, -50, 50, 50")

        self.entry = ctk.CTkEntry(
            input_frame,
            textvariable=self.var,
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['bg_tertiary'],
            border_color=self._dark_colors['border'],
            text_color=self._dark_colors['text_primary'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius']
        )
        self.entry.pack(side="left", fill="x", expand=True,
                        padx=(0, Theme.DIMENSIONS['spacing_xs']))
        self.entry.bind("<FocusOut>", lambda e: self._parse_and_change())

        self.btn = ctk.CTkButton(
            input_frame,
            text="测量",
            font=Theme.get_font('sm'),
            width=60,
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['primary'],
            hover_color=self._dark_colors['primary_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
        )
        self.btn.pack(side="right")
        self.btn.bind("<ButtonRelease-1>", lambda e: self._measure_region_offset())

    def _parse_and_change(self):
        try:
            parts = self.var.get().replace(" ", "").split(",")
            if len(parts) >= 4:
                value = [int(p) for p in parts[:4]]
                self.on_change(self.key, value)
        except (ValueError, AttributeError):
            pass

    def _measure_region_offset(self):
        import time
        try:
            from bt_utils.magnifier import MagnifierWindow
        except ImportError:
            MagnifierWindow = None

        try:
            import screeninfo

            self.app.iconify()
            time.sleep(0.2)

            monitors = screeninfo.get_monitors()
            min_x = min(m.x for m in monitors)
            min_y = min(m.y for m in monitors)
            max_x = max(m.x + m.width for m in monitors)
            max_y = max(m.y + m.height for m in monitors)

            select_window = tk.Toplevel(self.app)
            select_window.geometry(f"{max_x - min_x}x{max_y - min_y}+{min_x}+{min_y}")
            select_window.overrideredirect(True)
            select_window.attributes("-alpha", 0.3)
            select_window.attributes("-topmost", True)
            select_window.configure(cursor="crosshair")

            canvas = tk.Canvas(select_window, bg=self._dark_colors['primary'],
                               highlightthickness=0)
            canvas.pack(fill=tk.BOTH, expand=True)

            label = tk.Label(
                canvas,
                text="第一步：点击锚点（参考位置）",
                font=("Microsoft YaHei", 24),
                bg=self._dark_colors['primary'],
                fg="#FFFFFF"
            )
            canvas.create_window((max_x - min_x) // 2, (max_y - min_y) // 2, window=label)

            magnifier = MagnifierWindow(zoom_factor=4, size=150) if MagnifierWindow else None
            magnifier_shown = [False]
            reference_point = [None]
            drag_start_abs = [None]
            drag_start_rel = [None]
            rect_id = [None]

            def on_mouse_move(event):
                if magnifier:
                    if not magnifier_shown[0]:
                        magnifier.show(event.x_root, event.y_root)
                        magnifier_shown[0] = True
                    else:
                        magnifier.update(event.x_root, event.y_root)

            def on_click(event):
                if reference_point[0] is None:
                    reference_point[0] = (event.x_root, event.y_root)
                    label.config(text="第二步：按住并拖拽选择区域范围")
                    if magnifier:
                        magnifier.hide()
                        magnifier_shown[0] = False
                else:
                    drag_start_abs[0] = (event.x_root, event.y_root)
                    drag_start_rel[0] = (event.x_root - min_x, event.y_root - min_y)
                    rect_id[0] = None

            def on_drag(event):
                if magnifier:
                    if not magnifier_shown[0]:
                        magnifier.show(event.x_root, event.y_root)
                        magnifier_shown[0] = True
                    else:
                        magnifier.update(event.x_root, event.y_root)
                if reference_point[0] and drag_start_rel[0]:
                    current_x_rel = event.x_root - min_x
                    current_y_rel = event.y_root - min_y
                    if rect_id[0]:
                        canvas.delete(rect_id[0])
                    rect_id[0] = canvas.create_rectangle(
                        drag_start_rel[0][0], drag_start_rel[0][1],
                        current_x_rel, current_y_rel,
                        outline="#000000", width=2, fill=""
                    )

            def on_release(event):
                if reference_point[0] and drag_start_abs[0]:
                    if magnifier:
                        magnifier.hide()
                        magnifier_shown[0] = False

                    rx, ry = reference_point[0]
                    sx, sy = drag_start_abs[0]
                    ex, ey = event.x_root, event.y_root

                    if abs(ex - sx) < 3 or abs(ey - sy) < 3:
                        drag_start_abs[0] = None
                        drag_start_rel[0] = None
                        if rect_id[0]:
                            canvas.delete(rect_id[0])
                            rect_id[0] = None
                        return

                    offset_x1 = min(sx, ex) - rx
                    offset_y1 = min(sy, ey) - ry
                    offset_x2 = max(sx, ex) - rx
                    offset_y2 = max(sy, ey) - ry

                    self.var.set(f"{offset_x1}, {offset_y1}, {offset_x2}, {offset_y2}")
                    self.on_change(self.key, [offset_x1, offset_y1, offset_x2, offset_y2])
                    select_window.destroy()
                    self.app.deiconify()

            def on_escape(e):
                if magnifier:
                    magnifier.hide()
                    magnifier_shown[0] = False
                select_window.destroy()
                self.app.deiconify()

            canvas.bind("<Motion>", on_mouse_move)
            canvas.bind("<Button-1>", on_click)
            canvas.bind("<B1-Motion>", on_drag)
            canvas.bind("<ButtonRelease-1>", on_release)
            canvas.bind("<Escape>", on_escape)
            canvas.focus_set()
            canvas.grab_set()

        except ImportError:
            self.app.deiconify()
            messagebox.showerror("错误", "screeninfo库未安装，无法支持区域偏移测量。")
        except Exception as e:
            self.app.deiconify()
            messagebox.showerror("错误", f"区域偏移测量失败: {str(e)}")

    def set_value(self, value):
        if value is not None:
            if isinstance(value, (list, tuple)) and len(value) >= 4:
                self.var.set(f"{value[0]}, {value[1]}, {value[2]}, {value[3]}")
            else:
                self.var.set("-50, -50, 50, 50")
        else:
            self.var.set("-50, -50, 50, 50")

    def get_value(self):
        try:
            parts = self.var.get().replace(" ", "").split(",")
            if len(parts) >= 4:
                return [int(p) for p in parts[:4]]
            return [-50, -50, 50, 50]
        except (ValueError, AttributeError):
            return [-50, -50, 50, 50]


class WindowSelectField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, app, update_other_field: Callable = None, **kwargs):
        self.app = app
        self._window_titles = []
        self._window_hwnd_map = {}
        self._window_pids = {}
        self._update_other_field = update_other_field
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()

    def _create_widget(self):
        input_frame = ctk.CTkFrame(self, fg_color="transparent")
        input_frame.pack(fill="x")

        self.var = tk.StringVar(value="")
        LogManager.debug_print(f"[DEBUG] WindowSelectField._create_widget: 初始化 var=''")

        self._refresh_window_list()

        # 先放置清空按钮，确保其宽度不被挤压
        self.clear_btn = ctk.CTkButton(
            input_frame,
            text="清空",
            font=Theme.get_font('sm'),
            width=50,
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['info'],
            hover_color=self._dark_colors['info_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
        )
        self.clear_btn.pack(side="right", padx=(Theme.DIMENSIONS['spacing_xs'], 0))
        self.clear_btn.bind("<ButtonRelease-1>", lambda e: self._clear_selection())

        # 再放置下拉框，使用剩余空间
        self.combobox = ctk.CTkOptionMenu(
            input_frame,
            variable=self.var,
            values=self._window_titles,
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['bg_tertiary'],
            button_color=self._dark_colors['border'],
            button_hover_color=self._dark_colors['node_selected'],
            text_color=self._dark_colors['text_primary'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
            width=140,
            command=self._on_window_selected
        )
        self.combobox.pack(side="left", fill="x", expand=True)

    def _on_window_selected(self, choice: str):
        LogManager.debug_print(f"[DEBUG] WindowSelectField._on_window_selected: choice='{choice}'")
        LogManager.debug_print(f"[DEBUG] WindowSelectField._on_window_selected: 设置前 var='{self.var.get()}'")
        self.var.set(choice)
        LogManager.debug_print(f"[DEBUG] WindowSelectField._on_window_selected: 设置后 var='{self.var.get()}'")
        self.on_change(self.key, choice)
        if choice in self._window_hwnd_map:
            hwnd = self._window_hwnd_map[choice]
            if hwnd:
                self.on_change("window_hwnd", hwnd)
                self.on_change("bind_window", True)
                if self._update_other_field:
                    self._update_other_field("bind_window", True)
                LogManager.debug_print(f"[DEBUG] WindowSelectField: 选择窗口 '{choice}', HWND={hwnd}, 已设置 bind_window=True")
        if choice in self._window_pids:
            pid = self._window_pids[choice]
            if pid:
                self.on_change("window_pid", pid)
        else:
            LogManager.debug_print(f"[DEBUG] WindowSelectField: choice='{choice}' 不在映射中")

    def _clear_selection(self):
        LogManager.debug_print(f"[DEBUG] WindowSelectField._clear_selection: 清空前 var='{self.var.get()}'")
        self.var.set("")
        self.on_change(self.key, "")
        self.on_change("window_pid", 0)
        self.on_change("window_hwnd", 0)
        LogManager.debug_print(f"[DEBUG] WindowSelectField: 清空窗口选择")

    def _refresh_window_list(self):
        from bt_utils.window_manager import WindowManager
        
        current_value = self.var.get() if hasattr(self, 'var') else ""
        LogManager.debug_print(f"[DEBUG] WindowSelectField._refresh_window_list: 刷新前 var='{current_value}'")
        
        windows = WindowManager.enum_all_windows()
        
        title_count = {}
        self._window_titles = []
        self._window_hwnd_map = {}
        self._window_pids = {}
        
        for hwnd, title in windows:
            pid = WindowManager.get_window_pid(hwnd)
            if title in title_count:
                title_count[title] += 1
                display_title = f"{title} (PID:{pid})"
            else:
                title_count[title] = 1
                display_title = title
            self._window_titles.append(display_title)
            self._window_hwnd_map[display_title] = hwnd
            if pid:
                self._window_pids[display_title] = pid
        
        LogManager.debug_print(f"[DEBUG] WindowSelectField._refresh_window_list: 窗口数量={len(self._window_titles)}")
        
        if hasattr(self, 'combobox'):
            self.combobox.configure(values=self._window_titles)
            if current_value and current_value in self._window_titles:
                self.var.set(current_value)
                LogManager.debug_print(f"[DEBUG] WindowSelectField._refresh_window_list: 恢复 var='{current_value}'")

    def set_value(self, value: Any):
        LogManager.debug_print(f"[DEBUG] WindowSelectField.set_value: value='{value}'")
        if value and hasattr(self, 'combobox'):
            self.var.set(str(value))
            LogManager.debug_print(f"[DEBUG] WindowSelectField.set_value: 设置后 var='{self.var.get()}'")

    def get_value(self) -> Any:
        value = self.var.get()
        LogManager.debug_print(f"[DEBUG] WindowSelectField.get_value: 返回 '{value}'")
        return value


class ScriptConvertField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, app, **kwargs):
        self.app = app
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()

    def _create_widget(self):
        self.convert_btn = ctk.CTkButton(
            self,
            text="转换相对坐标",
            font=Theme.get_font('sm'),
            width=100,
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['info'],
            hover_color=self._dark_colors['info_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
        )
        self.convert_btn.pack(anchor="w")
        self.convert_btn.bind("<ButtonRelease-1>", lambda e: self._on_convert_click())

    def _get_project_root(self) -> str:
        if self.app and hasattr(self.app, 'behavior_tree'):
            editor = self.app.behavior_tree
            if hasattr(editor, 'project_root') and editor.project_root:
                return editor.project_root
        return None

    def _resolve_script_path(self, script_path: str) -> str:
        if not script_path:
            return script_path
        if script_path.startswith("./"):
            project_root = self._get_project_root()
            if project_root:
                return os.path.join(project_root, script_path[2:])
        if not os.path.isabs(script_path):
            return os.path.abspath(script_path)
        return script_path

    def _get_script_path(self) -> str:
        if self.app and hasattr(self.app, 'behavior_tree'):
            editor = self.app.behavior_tree
            if hasattr(editor, 'property_panel'):
                panel = editor.property_panel
                if "script_path" in panel.widgets:
                    widget = panel.widgets["script_path"]
                    val = widget.get_value()
                    if val:
                        return str(val)
        return ""

    def _get_start_node_config(self) -> dict:
        if self.app and hasattr(self.app, 'behavior_tree'):
            editor = self.app.behavior_tree
            if hasattr(editor, 'get_start_node'):
                start_node = editor.get_start_node()
                if start_node:
                    return {
                        "bind_window": getattr(start_node, 'bind_window', False),
                        "window_title": getattr(start_node, 'window_title', ""),
                        "window_pid": getattr(start_node, 'window_pid', 0),
                    }
        return {}

    def _check_window_marker(self, content: str) -> dict:
        for line in content.splitlines():
            line = line.strip()
            if line.startswith("# Window:"):
                return {
                    "has_marker": True,
                    "window_title": line[len("# Window:"):].strip()
                }
        return {"has_marker": False, "window_title": ""}

    def _backup_script(self, script_path: str) -> str:
        import shutil
        backup_path = script_path + ".bak"
        shutil.copy2(script_path, backup_path)
        return backup_path

    def _convert_coordinates(self, content: str, hwnd: int, window_title: str):
        import re
        from bt_utils.coordinate import CoordinateConverter

        converted_count = 0

        def replace_coord(match):
            nonlocal converted_count
            x, y = int(match.group(1)), int(match.group(2))
            result = CoordinateConverter.absolute_to_client(x, y, hwnd)
            if result:
                converted_count += 1
                return f"MoveTo {result[0]}, {result[1]}"
            return match.group(0)

        new_content = re.sub(r'MoveTo\s+(\d+)\s*,\s*(\d+)', replace_coord, content)

        rect = CoordinateConverter.get_window_rect(hwnd)
        header = f"# Window: {window_title}\n"
        if rect:
            header += f"# WindowRect: {rect[0]}, {rect[1]}, {rect[2]}, {rect[3]}\n"

        return header + new_content, converted_count

    def _on_convert_click(self):
        import tkinter.messagebox as messagebox
        from bt_utils.window_manager import WindowManager

        try:
            script_path = self._get_script_path()
            if not script_path:
                messagebox.showwarning("提示", "请先选择脚本文件")
                return

            absolute_script_path = self._resolve_script_path(script_path)

            if not os.path.exists(absolute_script_path):
                messagebox.showerror("错误", f"脚本文件不存在: {absolute_script_path}")
                return

            with open(absolute_script_path, 'r', encoding='utf-8') as f:
                content = f.read()

            marker = self._check_window_marker(content)
            if marker["has_marker"]:
                messagebox.showwarning("提示",
                    f"该脚本已完成相对坐标转换（窗口：{marker['window_title']}），不要重复执行")
                return

            start_config = self._get_start_node_config()
            if not start_config.get("bind_window"):
                messagebox.showinfo("提示", "当前项目未进行窗口绑定，无需转换相对坐标")
                return

            hwnd, _ = WindowManager.find_window_smart(
                start_config.get("window_pid") if start_config.get("window_pid", 0) > 0 else None,
                start_config.get("window_title", "")
            )
            if not hwnd:
                messagebox.showerror("错误", "未找到绑定窗口，请确保窗口已打开")
                return

            backup_path = self._backup_script(absolute_script_path)

            new_content, count = self._convert_coordinates(
                content, hwnd, start_config.get("window_title", "")
            )

            with open(absolute_script_path, 'w', encoding='utf-8') as f:
                f.write(new_content)

            messagebox.showinfo("成功",
                f"转换完成，已将 {count} 个坐标转换为窗口相对坐标\n原脚本已备份至 {backup_path}")

        except Exception as e:
            messagebox.showerror("错误", f"转换失败: {str(e)}")

    def set_value(self, value: Any):
        pass

    def get_value(self) -> Any:
        return None


class ColorField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, app, **kwargs):
        self.app = app
        self._current_color = "#808080"
        self._last_validate_time = 0
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()
    
    def _create_widget(self):
        input_frame = ctk.CTkFrame(self, fg_color="transparent")
        input_frame.pack(fill="x")
        
        self.var = tk.StringVar(value="未选择")
        self._rgb_value = None
        
        self.preview = ctk.CTkFrame(
            input_frame,
            width=32,
            height=32,
            fg_color=self._current_color,
            corner_radius=Theme.DIMENSIONS['button_corner_radius']
        )
        self.preview.pack(side="left", padx=(0, Theme.DIMENSIONS['spacing_xs']))
        
        self.entry = ctk.CTkEntry(
            input_frame,
            textvariable=self.var,
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            width=100,
            fg_color=self._dark_colors['bg_tertiary'],
            border_color=self._dark_colors['border'],
            text_color=self._dark_colors['text_primary'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius']
        )
        self.entry.pack(side="left", padx=(0, Theme.DIMENSIONS['spacing_xs']))
        self.entry.bind("<FocusOut>", lambda e: self._parse_and_change())
        
        self.btn = ctk.CTkButton(
            input_frame,
            text="选择",
            font=Theme.get_font('sm'),
            width=60,
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['primary'],
            hover_color=self._dark_colors['primary_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
        )
        self.btn.pack(side="right")
        self.btn.bind("<ButtonRelease-1>", lambda e: self._pick_color())
    
    def _parse_and_change(self):
        import time
        from tkinter import messagebox
        
        current_time = time.time()
        if current_time - self._last_validate_time < 0.5:
            return
        self._last_validate_time = current_time
        
        text = self.var.get().strip()
        if text == "未选择" or not text:
            return
        
        parts = text.replace(" ", "").split(",")
        
        if len(parts) != 3:
            messagebox.showwarning("格式错误", "请输入正确的颜色格式: R, G, B\n例如: 255, 0, 0")
            if self._rgb_value:
                self.var.set(f"{self._rgb_value[0]}, {self._rgb_value[1]}, {self._rgb_value[2]}")
            else:
                self.var.set("未选择")
            return
        
        try:
            r = int(parts[0])
            g = int(parts[1])
            b = int(parts[2])
        except ValueError:
            messagebox.showwarning("数值错误", "颜色值必须是整数\n例如: 255, 128, 0")
            if self._rgb_value:
                self.var.set(f"{self._rgb_value[0]}, {self._rgb_value[1]}, {self._rgb_value[2]}")
            else:
                self.var.set("未选择")
            return
        
        if not (0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255):
            r = max(0, min(255, r))
            g = max(0, min(255, g))
            b = max(0, min(255, b))
            messagebox.showwarning("数值范围", f"颜色值已自动修正到 0-255 范围\n修正后: {r}, {g}, {b}")
        
        self.var.set(f"{r}, {g}, {b}")
        self._current_color = f"#{r:02x}{g:02x}{b:02x}"
        self._rgb_value = [r, g, b]
        self.preview.configure(fg_color=self._current_color)
        self.on_change(self.key, self._rgb_value)
    
    def validate_and_save(self):
        """验证并保存当前值（重写父类方法）"""
        self._parse_and_change()
    
    def _pick_color(self):
        from bt_gui.widgets import create_color_picker
        
        def on_color_picked(rgb):
            r, g, b = rgb
            self.var.set(f"{r}, {g}, {b}")
            self._current_color = f"#{r:02x}{g:02x}{b:02x}"
            self._rgb_value = [r, g, b]
            self.preview.configure(fg_color=self._current_color)
            self.on_change(self.key, self._rgb_value)
        
        create_color_picker(self.app, on_color_picked)
    
    def set_value(self, value: Any):
        if isinstance(value, (list, tuple)) and len(value) >= 3:
            r, g, b = int(value[0]), int(value[1]), int(value[2])
            r = max(0, min(255, r))
            g = max(0, min(255, g))
            b = max(0, min(255, b))
            self.var.set(f"{r}, {g}, {b}")
            self._current_color = f"#{r:02x}{g:02x}{b:02x}"
            self._rgb_value = [r, g, b]
            self.preview.configure(fg_color=self._current_color)
        else:
            self.var.set(str(value or "未选择"))
            self._rgb_value = None
    
    def get_value(self) -> Any:
        try:
            text = self.var.get().strip()
            if text == "未选择" or not text:
                return self._rgb_value
            
            parts = text.replace(" ", "").split(",")
            if len(parts) >= 3:
                r = max(0, min(255, int(parts[0])))
                g = max(0, min(255, int(parts[1])))
                b = max(0, min(255, int(parts[2])))
                return [r, g, b]
            return self._rgb_value
        except (ValueError, AttributeError):
            return self._rgb_value


class TextListField(FieldWidget):
    def __init__(self, master, label: str, key: str, on_change: Callable, **kwargs):
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()

    def _create_widget(self):
        self.textbox = ctk.CTkTextbox(
            self,
            height=80,
            font=Theme.get_font('sm'),
            fg_color=self._dark_colors['bg_tertiary'],
            border_color=self._dark_colors['border'],
            text_color=self._dark_colors['text_primary'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius']
        )
        self.textbox.pack(fill="x")
        self.textbox.bind("<FocusOut>", lambda e: self._on_change())

    def _on_change(self):
        self.on_change(self.key, self.get_value())

    def validate_and_save(self):
        self._on_change()

    def set_value(self, value: Any):
        self.textbox.delete("1.0", tk.END)
        if isinstance(value, list) and value:
            self.textbox.insert("1.0", '\n'.join(str(v) for v in value))
        elif isinstance(value, str) and value:
            self.textbox.insert("1.0", value)

    def get_value(self) -> Any:
        text = self.textbox.get("1.0", tk.END).strip()
        if not text:
            return []
        return [line.strip() for line in text.split('\n') if line.strip()]


class VariableSelectField(FieldWidget):
    @classmethod
    def _get_builtin_vars(cls) -> Dict[str, str]:
        from bt_core.blackboard import Blackboard
        return Blackboard.get_builtin_vars_info()

    def __init__(self, master, label: str, key: str, on_change: Callable, **kwargs):
        builtin_vars = self._get_builtin_vars()
        self._REVERSE_NAMES = {v: k for k, v in builtin_vars.items()}
        self._display_options = list(builtin_vars.values())
        super().__init__(master, label, key, on_change, **kwargs)
        self._create_widget()

    def _create_widget(self):
        self.var = tk.StringVar(value="")
        self.combobox = ctk.CTkComboBox(
            self,
            variable=self.var,
            values=self._display_options,
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['bg_tertiary'],
            border_color=self._dark_colors['border'],
            button_color=self._dark_colors['border'],
            button_hover_color=self._dark_colors['node_selected'],
            text_color=self._dark_colors['text_primary'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
            command=self._on_dropdown_select
        )
        self.combobox.pack(fill="x")
        self.combobox.bind("<FocusOut>", lambda e: self._on_value_change())
        self.combobox.bind("<Return>", lambda e: self._on_value_change())

    def _on_dropdown_select(self, choice: str):
        internal_value = self._REVERSE_NAMES.get(choice, choice)
        self.on_change(self.key, internal_value)

    def _on_value_change(self):
        current = self.var.get()
        internal_value = self._REVERSE_NAMES.get(current, current)
        self.on_change(self.key, internal_value)

    def set_value(self, value: Any):
        if value is None:
            self.var.set("")
            return
        builtin_vars = self._get_builtin_vars()
        display = builtin_vars.get(str(value), str(value))
        self.var.set(display)

    def get_value(self) -> Any:
        current = self.var.get()
        return self._REVERSE_NAMES.get(current, current)


class PropertyPanel(ctk.CTkFrame):
    def __init__(self, master, app, on_change: Optional[Callable[[str, str, Any], None]] = None, **kwargs):
        super().__init__(master, **kwargs)
        self.app = app
        self.on_change = on_change
        
        self.current_node_id: Optional[str] = None
        self.current_node_type: Optional[str] = None
        self.widgets: Dict[str, FieldWidget] = {}
        self.field_schemas: Dict[str, Dict[str, Any]] = {}
        self.field_containers: Dict[str, Any] = {}
        self._hidden_values: Dict[str, Any] = {}
        self._is_loading: bool = False
        # 异步加载队列
        self._async_load_queue: list = []
        self._async_load_config: dict = {}
        # Widget复用：同类型节点切换时仅更新值
        self._last_node_type: Optional[str] = None
        
        self._dark_colors = Theme.get_dark_colors()
        self.configure(
            fg_color=self._dark_colors['sidebar_bg'],
            corner_radius=0,
            width=Theme.DIMENSIONS['property_width']
        )
        
        self._create_ui()
        self._bind_click_event()
    
    def is_loading(self) -> bool:
        return self._is_loading
    
    def _bind_click_event(self):
        def on_click(event):
            focused = self.focus_get()
            if focused:
                widget_type = str(type(focused).__name__)
                if widget_type in ("CTkEntry", "Entry"):
                    self.focus_set()
        
        self.bind("<Button-1>", on_click)
        self.header_frame.bind("<Button-1>", on_click)
        self.title_label.bind("<Button-1>", on_click)
        self.node_type_label.bind("<Button-1>", on_click)
        self.separator.bind("<Button-1>", on_click)
        self.content_frame.bind("<Button-1>", on_click)
    
    def force_save_current_field(self):
        """强制保存当前焦点控件的值"""
        focused = self.focus_get()
        if not focused:
            return
        
        for key, widget in self.widgets.items():
            try:
                if hasattr(widget, 'entry'):
                    entry_widget = widget.entry
                    
                    if entry_widget == focused:
                        self._save_widget_value(widget)
                        return
                    
                    if hasattr(entry_widget, '_entry'):
                        if entry_widget._entry == focused:
                            self._save_widget_value(widget)
                            return
                    
                    if hasattr(entry_widget, 'winfo_children'):
                        for child in entry_widget.winfo_children():
                            if child == focused:
                                self._save_widget_value(widget)
                                return
                
                if hasattr(widget, 'textbox'):
                    if widget.textbox == focused:
                        self._save_widget_value(widget)
                        return
                    if hasattr(widget.textbox, '_textbox'):
                        if widget.textbox._textbox == focused:
                            self._save_widget_value(widget)
                            return
            except Exception:
                pass
    
    def _save_widget_value(self, widget):
        """保存控件的值"""
        try:
            widget.validate_and_save()
        except Exception:
            pass
    
    def _create_ui(self):
        self.header_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.header_frame.pack(fill="x", padx=Theme.DIMENSIONS['spacing_md'], pady=Theme.DIMENSIONS['spacing_md'])
        
        self.title_label = ctk.CTkLabel(
            self.header_frame,
            text="属性面板",
            font=Theme.get_font('lg'),
            text_color=self._dark_colors['text_primary']
        )
        self.title_label.pack(side="left")
        
        self.node_type_label = ctk.CTkLabel(
            self.header_frame,
            text="",
            font=Theme.get_font('sm'),
            text_color=self._dark_colors['text_muted']
        )
        self.node_type_label.pack(side="right")
        
        self.separator = ctk.CTkFrame(
            self,
            height=1,
            fg_color=self._dark_colors['border']
        )
        self.separator.pack(fill="x", padx=Theme.DIMENSIONS['spacing_md'])
        
        self.content_frame = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            scrollbar_button_color=self._dark_colors['bg_tertiary'],
            scrollbar_button_hover_color=self._dark_colors['border']
        )
        self.content_frame.pack(fill="both", expand=True, padx=Theme.DIMENSIONS['spacing_md'], pady=Theme.DIMENSIONS['spacing_sm'])
        
        self._show_empty()
    
    def _show_empty(self):
        self._clear_content()
        self.title_label.configure(text="属性面板")
        self.node_type_label.configure(text="")
        
        empty_frame = ctk.CTkFrame(self.content_frame, fg_color="transparent")
        empty_frame.pack(expand=True)
        
        empty_icon = ctk.CTkLabel(
            empty_frame,
            text="◇",
            font=("Arial", 32),
            text_color=self._dark_colors['border']
        )
        empty_icon.pack(pady=(Theme.DIMENSIONS['spacing_xl'], Theme.DIMENSIONS['spacing_md']))
        
        empty_text = ctk.CTkLabel(
            empty_frame,
            text="请选择一个节点\n查看和编辑属性",
            font=Theme.get_font('sm'),
            text_color=self._dark_colors['text_muted'],
            justify="center"
        )
        empty_text.pack()
    
    def _update_values_only(self, node_data: Dict[str, Any]):
        """同类型节点切换时仅更新字段值，不重建控件

        当连续选择同类型节点时（如两个OCR节点），字段结构完全相同，
        只需更新各字段的值即可，避免销毁+重建控件的开销。

        Args:
            node_data: 新节点的数据
        """
        config_data = node_data.get("config", {})

        # 更新基本信息字段
        name_widget = self.widgets.get("name")
        if name_widget:
            name_widget.set_value(node_data.get("name", ""))
        enabled_widget = self.widgets.get("enabled")
        if enabled_widget:
            enabled_widget.set_value(node_data.get("enabled", True))

        # 更新配置字段值
        for key, widget in self.widgets.items():
            if key in ("name", "enabled"):
                continue  # 基本信息已单独处理

            # TreeSelectField 需要刷新选项列表
            if isinstance(widget, TreeSelectField):
                widget.refresh_options()

            value = config_data.get(key)
            if key in self._hidden_values:
                self._hidden_values[key] = value
            elif key in self.field_schemas:
                field = self.field_schemas[key]
                display_value = value if value is not None else field.get("default")
                widget.set_value(display_value)
                self._update_single_field_visibility(key, field)

        self._is_loading = False

    def _clear_content(self):
        for widget in self.content_frame.winfo_children():
            widget.destroy()
        self.widgets.clear()
        self.field_schemas.clear()
        self.field_containers.clear()
        self._hidden_values.clear()
        self._async_load_queue.clear()
        self._last_node_type = None
    
    def save_and_clear(self):
        self.current_node_id = None
        self.current_node_type = None
        self._show_empty()
    
    # 异步加载每批字段数
    _ASYNC_FIELDS_PER_BATCH = 3

    def load_node(self, node_id: str, node_type: str, node_data: Dict[str, Any]):
        self._is_loading = True

        try:
            self.current_node_id = node_id
            self.current_node_type = node_type

            # Widget复用优化：同类型节点切换时仅更新值，不重建控件
            if self._last_node_type == node_type and self.widgets:
                self._update_values_only(node_data)
                return

            self._last_node_type = node_type

            self._clear_content()

            display_name = node_type.replace("Node", "").replace("Condition", "").replace("Action", "")
            self.title_label.configure(text="节点属性")
            self.node_type_label.configure(text=display_name)

            # 基本信息（少量字段，同步创建）
            self._create_base_fields(node_data)

            # 收集后续需要异步创建的字段列表
            async_steps = []

            schema = NODE_CONFIG_SCHEMAS.get(node_type, [])
            if schema:
                config_data = node_data.get("config", {})
                if node_type == "SetVariableNode" and config_data.get("operation") == "clear":
                    config_data["operation"] = "delete"
                    config_data.pop("value", None)
                    config_data.pop("value_type", None)
                    config_data.pop("source_variable", None)

                self._create_section_title("配置参数")
                self.config_fields_frame = ctk.CTkFrame(self.content_frame, fg_color="transparent")
                self.config_fields_frame.pack(fill="x")

                if isinstance(schema, dict):
                    field_list = [{"key": k, **v} for k, v in schema.items()]
                else:
                    field_list = schema

                for field in field_list:
                    value = config_data.get(field["key"]) if isinstance(field, dict) and "key" in field else config_data.get(field.get("key"))
                    async_steps.append(("config_field", field, value))

            config = node_data.get("config", {})
            if node_type == "SubtreeNode" and isinstance(config, dict) and "_aut_parameter_file" in config:
                async_steps.append(("aut_param", config, None))

            if node_type in CONDITION_NODES:
                async_steps.append(("preview_section", node_type, node_data.get("config", {})))

            decorator_fields = []
            if node_type in CONDITION_NODES:
                decorator_fields = CONDITION_DECORATOR_FIELDS
            elif node_type in ACTION_NODES or node_type in OBS_ACTION_NODES:
                decorator_fields = ACTION_DECORATOR_FIELDS
            elif node_type in COMPOSITE_NODES or node_type == "StartNode":
                decorator_fields = COMPOSITE_DECORATOR_FIELDS

            if decorator_fields:
                async_steps.append(("decorator_section", decorator_fields, node_data.get("config", {})))

            # 分帧异步加载
            if async_steps:
                self._async_load_queue = list(async_steps)
                self._async_load_config = node_data.get("config", {})
                self._schedule_async_load()
            else:
                self._is_loading = False
        except Exception:
            self._is_loading = False

    def _schedule_async_load(self):
        """调度下一批异步字段加载"""
        if not self._async_load_queue:
            self._is_loading = False
            return
        self.after(1, self._do_async_load_batch)

    def _do_async_load_batch(self):
        """执行一批异步字段创建"""
        batch_count = 0
        while self._async_load_queue and batch_count < self._ASYNC_FIELDS_PER_BATCH:
            step_type, data, extra = self._async_load_queue.pop(0)

            try:
                if step_type == "config_field":
                    self._create_field(data, extra, self.config_fields_frame)
                elif step_type == "aut_param":
                    self._create_aut_param_section(data)
                elif step_type == "preview_section":
                    self._create_preview_section(data, extra)
                elif step_type == "decorator_section":
                    self._create_section_title("装饰参数")
                    self.decorator_fields_frame = ctk.CTkFrame(self.content_frame, fg_color="transparent")
                    self.decorator_fields_frame.pack(fill="x")
                    for field in data:
                        self._create_field(field, extra.get(field["key"]), self.decorator_fields_frame)
            except Exception as e:
                LogManager.debug_print(f"[WARN] 异步加载字段失败: {e}")

            batch_count += 1

        self._schedule_async_load()
    
    def _create_preview_section(self, node_type: str, config: Dict[str, Any]):
        self._create_section_title("预览检测")
        
        preview_frame = ctk.CTkFrame(self.content_frame, fg_color="transparent")
        preview_frame.pack(fill="x", pady=Theme.DIMENSIONS['spacing_xs'])
        
        self.preview_btn = ctk.CTkButton(
            preview_frame,
            text="🔍 预览检测",
            width=100,
            command=lambda: self._on_preview_click(node_type)
        )
        self.preview_btn.pack(side="left", padx=(0, Theme.DIMENSIONS['spacing_sm']))
        
        self.view_image_btn = ctk.CTkButton(
            preview_frame,
            text="查看识别图片",
            width=100,
            font=Theme.get_font('sm'),
            height=Theme.DIMENSIONS['input_height'],
            fg_color=self._dark_colors['info'],
            hover_color=self._dark_colors['info_hover'],
            corner_radius=Theme.DIMENSIONS['button_corner_radius'],
            command=self._open_preview_image
        )
        self._preview_image_path = None
        self.view_image_btn.pack(side="left", padx=(0, Theme.DIMENSIONS['spacing_sm']))
        self.view_image_btn.pack_forget()
    
    def _on_preview_click(self, node_type: str):
        from bt_utils.log_manager import LogManager

        # 预览检测前，确保运行日志面板已展开
        self._ensure_log_panel_expanded()

        self.view_image_btn.pack_forget()
        self.update_idletasks()

        try:
            config = self._get_current_config()
            result = self._run_condition_node_preview(node_type, config)

            if result.get("image_path"):
                self._preview_image_path = result["image_path"]
                self.view_image_btn.pack(side="left", padx=(0, Theme.DIMENSIONS['spacing_sm']))

        except Exception as e:
            LogManager.instance().log_failure(
                node_type="预览检测",
                node_name=node_type.replace("Node", ""),
                reason=f"检测异常: {str(e)}"
            )

    def _ensure_log_panel_expanded(self):
        """确保运行日志面板已展开，未展开时自动展开"""
        try:
            if self.app and hasattr(self.app, 'behavior_tree'):
                editor = self.app.behavior_tree
                if hasattr(editor, 'log_panel') and editor.log_panel:
                    if not editor.log_panel.is_expanded():
                        editor.log_panel.expand()
        except Exception:
            pass
    
    def _open_preview_image(self):
        if self._preview_image_path and os.path.exists(self._preview_image_path):
            import subprocess
            import platform
            if platform.system() == 'Windows':
                os.startfile(self._preview_image_path)
            elif platform.system() == 'Darwin':
                subprocess.run(['open', self._preview_image_path])
            else:
                subprocess.run(['xdg-open', self._preview_image_path])
    
    def _get_preview_images_dir(self) -> str:
        if self.app and hasattr(self.app, 'behavior_tree'):
            editor = self.app.behavior_tree
            if hasattr(editor, 'project_root') and editor.project_root:
                images_dir = os.path.join(editor.project_root, "images")
                if not os.path.exists(images_dir):
                    os.makedirs(images_dir)
                return images_dir
        return None
    
    def _cleanup_old_preview_images(self):
        images_dir = self._get_preview_images_dir()
        if images_dir and os.path.exists(images_dir):
            for filename in os.listdir(images_dir):
                if filename.startswith("preview_") and filename.endswith(".png"):
                    try:
                        os.remove(os.path.join(images_dir, filename))
                    except Exception:
                        pass
    
    def cleanup_preview_images(self):
        self._cleanup_old_preview_images()
    
    def _get_current_config(self) -> Dict[str, Any]:
        config = {}
        for key, widget in self.widgets.items():
            if hasattr(widget, 'get_value'):
                config[key] = widget.get_value()
        for key, value in self._hidden_values.items():
            config[key] = value
        return config
    
    def _run_condition_node_preview(self, node_type: str, config: Dict[str, Any]):
        from bt_core.config import NodeConfig
        from bt_core.blackboard import Blackboard
        from PIL import ImageGrab, ImageDraw
        import importlib
        import time
        
        self._cleanup_old_preview_images()
        
        node_config = NodeConfig(name="预览检测")
        for key, value in config.items():
            node_config.set(key, value)
        
        class PreviewContext:
            def __init__(ctx, app):
                ctx._app = app
                ctx._screenshot = None
                ctx._is_running = True
                ctx.blackboard = Blackboard()
                ctx._bound_window = None
                ctx._obs_capture_config = None
                ctx._obs_work_region = None
                
                if app and hasattr(app, 'behavior_tree'):
                    editor = app.behavior_tree
                    if hasattr(editor, 'project_root') and editor.project_root:
                        ctx._project_root = editor.project_root
                    else:
                        ctx._project_root = None
                    
                    if hasattr(editor, 'get_start_node'):
                        start_node = editor.get_start_node()
                        if start_node:
                            use_obs_work_region = getattr(start_node, 'use_obs_work_region', False)
                            if use_obs_work_region:
                                from bt_utils.obs_camera_capture import (
                                    obs_config_from_node_config,
                                    parse_region,
                                )
                                ctx._obs_capture_config = obs_config_from_node_config(start_node.config)
                                ctx._obs_work_region = parse_region(start_node.config.get("obs_work_region", None))
                            else:
                                bind_window = getattr(start_node, 'bind_window', False)
                                if bind_window:
                                    window_title = getattr(start_node, 'window_title', '')
                                    window_pid = getattr(start_node, 'window_pid', 0)
                                    from bt_utils.window_manager import WindowManager
                                    hwnd, _ = WindowManager.find_window_smart(
                                        window_pid if window_pid > 0 else None,
                                        window_title
                                    )
                                    if hwnd:
                                        ctx._bound_window = hwnd
                else:
                    ctx._project_root = None
            
            def get_screenshot(ctx, region=None):
                if ctx._obs_capture_config:
                    from bt_utils.obs_camera_capture import ObsCameraCapture
                    screenshot = ObsCameraCapture().capture(
                        ctx._obs_capture_config,
                        ctx._resolve_obs_capture_region(region)
                    )
                    ctx._screenshot = screenshot
                    return screenshot
                elif ctx._bound_window:
                    from bt_utils.window_capture import WindowCapture
                    if ctx._screenshot is None:
                        ctx._screenshot = WindowCapture.capture_window(ctx._bound_window)
                    if region and ctx._screenshot:
                        return ctx._screenshot.crop(region)
                    return ctx._screenshot
                else:
                    if ctx._screenshot is None:
                        ctx._screenshot = ImageGrab.grab(all_screens=True)
                    if region:
                        return ImageGrab.grab(bbox=region, all_screens=True)
                    return ctx._screenshot
            
            def get_full_screenshot(ctx):
                if ctx._screenshot is None:
                    if ctx._bound_window:
                        from bt_utils.window_capture import WindowCapture
                        ctx._screenshot = WindowCapture.capture_window(ctx._bound_window)
                    else:
                        ctx._screenshot = ImageGrab.grab(all_screens=True)
                return ctx._screenshot
            
            def get_bound_window(ctx):
                return ctx._bound_window

            def configure_obs_capture(ctx, config, work_region=None):
                ctx._obs_capture_config = dict(config) if config else None
                ctx._obs_work_region = tuple(work_region) if work_region else None
                ctx._screenshot = None

            def has_obs_capture(ctx):
                return ctx._obs_capture_config is not None

            def get_obs_work_region(ctx):
                return ctx._obs_work_region

            def get_screenshot_default_region(ctx):
                if not ctx._obs_work_region:
                    return None
                left, top, right, bottom = ctx._obs_work_region
                return 0, 0, max(0, right - left), max(0, bottom - top)

            def obs_to_frame_position(ctx, position):
                if not position or not ctx._obs_work_region:
                    return position
                left, top, _, _ = ctx._obs_work_region
                return position[0] + left, position[1] + top

            def _resolve_obs_capture_region(ctx, region=None):
                if not ctx._obs_work_region:
                    return tuple(region) if region else None

                work_left, work_top, work_right, work_bottom = ctx._obs_work_region
                if not region:
                    return ctx._obs_work_region

                left, top, right, bottom = (int(value) for value in region)
                resolved = (
                    work_left + left,
                    work_top + top,
                    work_left + right,
                    work_top + bottom,
                )
                return (
                    max(work_left, min(resolved[0], work_right)),
                    max(work_top, min(resolved[1], work_bottom)),
                    max(work_left, min(resolved[2], work_right)),
                    max(work_top, min(resolved[3], work_bottom)),
                )
            
            def resolve_path(ctx, relative_path):
                if relative_path.startswith("./") and ctx._project_root:
                    import os
                    return os.path.normpath(os.path.join(ctx._project_root, relative_path[2:]))
                return relative_path
            
            @property
            def project_root(ctx):
                return ctx._project_root
            
            def check_running(ctx):
                return True
        
        context = PreviewContext(self.app)
        
        node_map = {
            "OCRConditionNode": "bt_nodes.conditions.ocr:OCRConditionNode",
            "ImageConditionNode": "bt_nodes.conditions.image:ImageConditionNode",
            "ColorConditionNode": "bt_nodes.conditions.color:ColorConditionNode",
            "NumberConditionNode": "bt_nodes.conditions.number:NumberConditionNode",
            "VariableConditionNode": "bt_nodes.conditions.variable:VariableConditionNode",
            "TextExtractNode": "bt_nodes.conditions.text_extract:TextExtractNode",
            "OBSImageConditionNode": "bt_nodes.obs_support.conditions:OBSImageConditionNode",
            "OBSColorConditionNode": "bt_nodes.obs_support.conditions:OBSColorConditionNode",
            "OBSOCRConditionNode": "bt_nodes.obs_support.conditions:OBSOCRConditionNode",
            "OBSNumberConditionNode": "bt_nodes.obs_support.conditions:OBSNumberConditionNode",
            "OBSTextExtractNode": "bt_nodes.obs_support.conditions:OBSTextExtractNode",
        }
        
        if node_type not in node_map:
            return {"success": False, "image_path": None}
        
        module_path, class_name = node_map[node_type].split(":")
        module = importlib.import_module(module_path)
        node_class = getattr(module, class_name)
        node = node_class(config=node_config)
        success = node._check_condition(context)
        
        image_path = None
        images_dir = self._get_preview_images_dir()
        if images_dir and context._screenshot:
            screenshot = context._screenshot.copy()
            
            if node_type.startswith("OBS") or context._obs_capture_config:
                offset_x, offset_y = 0, 0
            elif context._bound_window:
                offset_x, offset_y = 0, 0
            else:
                try:
                    import screeninfo
                    monitors = screeninfo.get_monitors()
                    offset_x = -min(monitor.x for monitor in monitors)
                    offset_y = -min(monitor.y for monitor in monitors)
                except Exception:
                    offset_x, offset_y = 0, 0
            
            draw = ImageDraw.Draw(screenshot)
            
            region = config.get("region")
            if region:
                if isinstance(region, str):
                    try:
                        parts = [int(x.strip()) for x in region.split(",")]
                        if len(parts) == 4:
                            region = tuple(parts)
                        else:
                            region = None
                    except (ValueError, AttributeError):
                        region = None
                elif isinstance(region, (list, tuple)) and len(region) == 4:
                    region = tuple(region)
                else:
                    region = None
            
            if region and len(region) == 4:
                draw.rectangle(
                    [region[0] + offset_x, region[1] + offset_y,
                     region[2] + offset_x, region[3] + offset_y],
                    outline="red", width=2
                )
            
            timestamp = int(time.time() * 1000)
            image_path = os.path.join(images_dir, f"preview_{timestamp}.png")
            screenshot.save(image_path)
        
        return {"success": success, "image_path": image_path}
    
    def _create_section_title(self, title: str):
        section_frame = ctk.CTkFrame(self.content_frame, fg_color="transparent")
        section_frame.pack(fill="x", pady=(Theme.DIMENSIONS['spacing_lg'], Theme.DIMENSIONS['spacing_sm']))
        
        section_label = ctk.CTkLabel(
            section_frame,
            text=title,
            font=Theme.get_font('sm'),
            text_color=self._dark_colors['text_primary']
        )
        section_label.pack(side="left")
        
        section_line = ctk.CTkFrame(
            section_frame,
            height=1,
            fg_color=self._dark_colors['border']
        )
        section_line.pack(side="left", fill="x", expand=True, padx=(Theme.DIMENSIONS['spacing_sm'], 0))
    
    def _create_base_fields(self, node_data: Dict[str, Any]):
        self._create_section_title("基本信息")
        
        name_field = TextField(
            self.content_frame,
            label="名称",
            key="name",
            on_change=self._on_field_change
        )
        name_field.set_value(node_data.get("name", ""))
        name_field.pack(fill="x", pady=Theme.DIMENSIONS['spacing_xs'])
        self.widgets["name"] = name_field
        
        enabled_field = BoolField(
            self.content_frame,
            label="启用",
            key="enabled",
            on_change=self._on_field_change
        )
        enabled_field.set_value(node_data.get("enabled", True))
        enabled_field.pack(fill="x", pady=Theme.DIMENSIONS['spacing_xs'])
        self.widgets["enabled"] = enabled_field
    
    def _create_field(self, field: Dict[str, Any], value: Any, parent_frame=None):
        field_type = field.get("type", "text")
        key = field["key"]
        label = field["label"]
        
        self.field_schemas[key] = field
        
        if field.get("hidden", False):
            self._hidden_values[key] = value
            return
        
        container = parent_frame if parent_frame else self.content_frame
        
        field_widget = None
        
        if field_type == "text":
            field_widget = TextField(container, label, key, self._on_field_change)
        elif field_type == "number":
            field_widget = NumberField(
                container, label, key, self._on_field_change,
                min_val=field.get("min"), max_val=field.get("max"), step=field.get("step", 1),
                default=field.get("default")
            )
        elif field_type == "select":
            field_widget = SelectField(
                container, label, key, self._on_field_change,
                options=field.get("options", []),
                display_names=field.get("display_names")
            )
        elif field_type == "bool":
            field_widget = BoolField(container, label, key, self._on_field_change, default=field.get("default", False))
        elif field_type == "region":
            field_widget = RegionField(container, label, key, self._on_field_change, self.app)
        elif field_type == "coord2":
            field_widget = CoordTextField(container, label, key, self._on_field_change, parts_count=2)
        elif field_type == "coord4":
            field_widget = CoordTextField(container, label, key, self._on_field_change, parts_count=4)
        elif field_type == "file":
            field_widget = FileField(
                container, label, key, self._on_field_change,
                filetypes=field.get("filetypes", [("所有文件", "*.*")]),
                app=self.app,
                width=field.get("width")
            )
        elif field_type == "folder":
            field_widget = FolderField(
                container, label, key, self._on_field_change,
                app=self.app,
                width=field.get("width")
            )
        elif field_type == "screenshot":
            field_widget = ScreenshotField(
                container, label, key, self._on_field_change,
                filetypes=field.get("filetypes", [("所有文件", "*.*")]),
                app=self.app,
                width=field.get("width")
            )
        elif field_type == "obs_screenshot":
            field_widget = OBSScreenshotField(
                container, label, key, self._on_field_change,
                filetypes=field.get("filetypes", [("所有文件", "*.*")]),
                app=self.app,
                width=field.get("width")
            )
        elif field_type == "obs_region":
            field_widget = OBSRegionField(container, label, key, self._on_field_change, app=self.app)
        elif field_type == "serial_port":
            field_widget = SerialPortField(container, label, key, self._on_field_change)
        elif field_type == "ch9392_config":
            field_widget = CH9392ConfigField(
                container, label, key, self._on_field_change,
                filetypes=field.get("filetypes", [("JSON文件", "*.json"), ("所有文件", "*.*")]),
                app=self.app,
                width=field.get("width")
            )
        elif field_type == "command_table_button":
            field_widget = CommandTableButtonField(container, label, key, self._on_field_change, app=self.app)
        elif field_type == "test_key_button":
            field_widget = TestKeyButtonField(container, label, key, self._on_field_change)
        elif field_type == "key":
            field_widget = KeyField(container, label, key, self._on_field_change)
        elif field_type == "position":
            field_widget = PositionField(container, label, key, self._on_field_change, self.app)
        elif field_type == "color":
            field_widget = ColorField(container, label, key, self._on_field_change, self.app)
        elif field_type == "offset":
            field_widget = OffsetField(container, label, key, self._on_field_change, self.app)
        elif field_type == "region_offset":
            field_widget = RegionOffsetField(container, label, key, self._on_field_change, self.app)
        elif field_type == "window_select":
            field_widget = WindowSelectField(container, label, key, self._on_field_change, self.app, self._update_widget_value)
        elif field_type == "script_convert":
            field_widget = ScriptConvertField(container, label, key, self._on_field_change, self.app)
        elif field_type == "text_list":
            field_widget = TextListField(container, label, key, self._on_field_change)
        elif field_type == "variable_select":
            field_widget = VariableSelectField(container, label, key, self._on_field_change)
        elif field_type == "tree_select":
            field_widget = TreeSelectField(container, label, key, self._on_field_change, default=field.get("default", ""))
            # 创建后刷新选项，确保获取最新的 Tab 列表
            if isinstance(field_widget, TreeSelectField):
                field_widget.refresh_options()
        
        if field_widget:
            display_value = value if value is not None else field.get("default")
            field_widget.set_value(display_value)
            field_widget.pack(fill="x", pady=Theme.DIMENSIONS['spacing_xs'])
            self.widgets[key] = field_widget
            self.field_containers[key] = container
            
            self._update_single_field_visibility(key, field)

    def _create_aut_param_section(self, config):
        param_file = config.get("_aut_parameter_file", "")
        if not param_file:
            return

        project_root = self._get_project_root()
        if project_root and not os.path.isabs(param_file):
            param_file = os.path.join(project_root, param_file)

        if not os.path.exists(param_file):
            return

        try:
            with open(param_file, "r", encoding="utf-8") as f:
                aut_params = json.load(f)
        except Exception:
            return

        if not isinstance(aut_params, dict) or not aut_params:
            return

        self._create_section_title("加密参数")
        aut_fields_frame = ctk.CTkFrame(self.content_frame, fg_color="transparent")
        aut_fields_frame.pack(fill="x")

        for node_id, node_data in aut_params.items():
            if not isinstance(node_data, dict):
                continue

            node_name = node_data.get("nodeName", node_id)
            params = node_data.get("params", {})

            if not params:
                continue

            group_label = node_name

            group_frame = ctk.CTkFrame(aut_fields_frame, fg_color="transparent")
            group_frame.pack(fill="x", pady=(Theme.DIMENSIONS['spacing_xs'], 0))

            group_title = ctk.CTkLabel(
                group_frame,
                text=group_label,
                font=Theme.get_font('sm'),
                text_color=Theme.COLORS['text_secondary'],
                anchor="w"
            )
            group_title.pack(fill="x", padx=Theme.DIMENSIONS['spacing_sm'])

            for param_key, param_def in params.items():
                if not isinstance(param_def, dict):
                    continue

                field_key = f"_aut_param_{node_id}__{param_key}"
                field_def = {
                    "key": field_key,
                    "label": param_def.get("label", param_key),
                    "type": param_def.get("type", "text"),
                    "default": param_def.get("default"),
                }
                if param_def.get("options"):
                    field_def["options"] = param_def["options"]
                if param_def.get("min") is not None:
                    field_def["min"] = param_def["min"]
                if param_def.get("max") is not None:
                    field_def["max"] = param_def["max"]
                if param_def.get("required"):
                    field_def["label"] = field_def["label"] + " *"

                param_default = param_def.get("default")
                if isinstance(param_default, str) and param_default.startswith('['):
                    try:
                        param_default = json.loads(param_default)
                    except (json.JSONDecodeError, ValueError):
                        pass

                set_marker = f"_aut_param_set_{node_id}__{param_key}"
                if set_marker in config:
                    value = config.get(field_key, param_default)
                else:
                    value = param_default

                if isinstance(value, str) and value.startswith('['):
                    try:
                        value = json.loads(value)
                    except (json.JSONDecodeError, ValueError):
                        pass

                self._create_field(field_def, value, group_frame)

    def _on_field_change(self, key: str, value: Any):
        if self._is_loading:
            return

        if key in self._hidden_values:
            self._hidden_values[key] = value

        if self.current_node_type == "StartNode":
            self._apply_start_node_exclusive_options(key, value)

        if self.on_change and self.current_node_id:
            self.on_change(self.current_node_id, key, value)

            if key.startswith("_aut_param_"):
                param_name = key[len("_aut_param_"):]
                set_marker = f"_aut_param_set_{param_name}"
                self.on_change(self.current_node_id, set_marker, True)

        self._update_dependent_fields_visibility(key)

    def _apply_start_node_exclusive_options(self, key: str, value: Any):
        if key == "bind_window" and bool(value):
            self._set_related_field_value("use_obs_work_region", False)
        elif key == "use_obs_work_region" and bool(value):
            self._set_related_field_value("bind_window", False)

    def _set_related_field_value(self, key: str, value: Any):
        if key in self._hidden_values:
            self._hidden_values[key] = value

        widget = self.widgets.get(key)
        if widget and hasattr(widget, 'set_value'):
            widget.set_value(value)

        if self.on_change and self.current_node_id:
            self.on_change(self.current_node_id, key, value)

        self._update_dependent_fields_visibility(key)
    
    def _update_widget_value(self, key: str, value: Any):
        if key in self.widgets:
            widget = self.widgets[key]
            if hasattr(widget, 'set_value'):
                widget.set_value(value)
    
    def _check_hide_condition(self, condition: Dict[str, Any]) -> bool:
        depend_field = condition.get("field")
        hide_value = condition.get("value")
        if not depend_field or depend_field not in self.widgets:
            return False
        depend_widget = self.widgets.get(depend_field)
        if not depend_widget:
            return False
        current_value = depend_widget.get_value()
        if isinstance(hide_value, list):
            return current_value in hide_value
        else:
            return current_value == hide_value

    def _update_single_field_visibility(self, key: str, field: Dict[str, Any]):
        hide_if = field.get("hide_if")
        if not hide_if:
            return

        if isinstance(hide_if, list):
            should_hide = any(self._check_hide_condition(cond) for cond in hide_if)
        else:
            should_hide = self._check_hide_condition(hide_if)

        widget = self.widgets.get(key)
        container = self.field_containers.get(key)

        if widget and container:
            if should_hide:
                widget.pack_forget()
            else:
                next_widget = self._find_next_visible_widget(key, container)
                if next_widget:
                    widget.pack(fill="x", pady=Theme.DIMENSIONS['spacing_xs'], before=next_widget)
                else:
                    widget.pack(fill="x", pady=Theme.DIMENSIONS['spacing_xs'])
    
    def _find_next_visible_widget(self, current_key: str, container):
        schema_keys = list(self.field_schemas.keys())
        try:
            current_index = schema_keys.index(current_key)
        except ValueError:
            return None
        
        for i in range(current_index + 1, len(schema_keys)):
            next_key = schema_keys[i]
            next_container = self.field_containers.get(next_key)
            if next_container != container:
                continue
            next_widget = self.widgets.get(next_key)
            if next_widget and next_widget.winfo_ismapped():
                return next_widget
        
        return None
    
    def _update_dependent_fields_visibility(self, changed_key: str):
        for key, field in self.field_schemas.items():
            hide_if = field.get("hide_if")
            if not hide_if:
                continue

            if isinstance(hide_if, list):
                depend_fields = [cond.get("field") for cond in hide_if]
            else:
                depend_fields = [hide_if.get("field")]
            if changed_key not in depend_fields:
                continue

            self._update_single_field_visibility(key, field)
        
        for key, field in self.field_schemas.items():
            hide_if = field.get("hide_if")
            if not hide_if:
                continue
            
            self._update_single_field_visibility(key, field)
