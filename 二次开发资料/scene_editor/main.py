"""
scene_editor — 场景编辑器 GUI。

用于维护 scene_editor/scene_list.json，将场景名称、ROI 区域、
匹配阈值、灵敏度、独立窗口、模板列表和触发间隔组合成
screen_monitor4 后续可消费的场景对象。
"""

from __future__ import annotations

import json
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any, Dict, List, Optional

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = None
    ImageTk = None


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}
PREVIEW_WIDTH = 260
PREVIEW_HEIGHT = 180


def _compute_effective_threshold(threshold: float, sensitivity: int) -> float:
    """根据灵敏度计算最终生效阈值。"""
    return max(0.05, min(0.99, threshold * (1 - (sensitivity - 50) / 200)))


class SceneStore:
    """场景 JSON 文件读写。"""

    def __init__(self, scene_file: Path):
        self.scene_file = scene_file

    def load(self) -> List[Dict[str, Any]]:
        if not self.scene_file.exists():
            return []

        try:
            with self.scene_file.open("r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return []

        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]

        scenes = data.get("scenes") if isinstance(data, dict) else None
        if isinstance(scenes, list):
            return [item for item in scenes if isinstance(item, dict)]
        return []

    def save(self, scenes: List[Dict[str, Any]]):
        self.scene_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {"scenes": scenes}
        with self.scene_file.open("w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)


class SceneDialog(tk.Toplevel):
    """添加/编辑场景弹窗。"""

    def __init__(
        self,
        master: tk.Tk,
        title: str,
        templates: List[str],
        scene: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(master)
        self.title(title)
        self.geometry("900x680")
        self.resizable(True, True)
        self.transient(master)
        self.grab_set()

        self._templates = templates
        self._base_dir = Path(__file__).resolve().parent.parent
        self._result: Optional[Dict[str, Any]] = None
        self._scene = scene or {}
        # 兼容旧格式: templates 可能是字符串列表或 dict 列表
        raw_templates = self._scene.get("templates") or []
        self._selected_templates: List[str] = []
        for t in raw_templates:
            if isinstance(t, dict):
                self._selected_templates.append(t.get("path", ""))
            elif isinstance(t, str):
                self._selected_templates.append(t)

        # 基础字段
        self._scene_name_var = tk.StringVar(value=str(self._scene.get("scene_name") or ""))
        self._interval_var = tk.StringVar(value=str(self._scene.get("trigger_interval") or "1.0"))

        # ROI
        roi = self._scene.get("roi") or {}
        self._roi_x_var = tk.StringVar(value=str(roi.get("x", 0)))
        self._roi_y_var = tk.StringVar(value=str(roi.get("y", 0)))
        self._roi_w_var = tk.StringVar(value=str(roi.get("w", 0)))
        self._roi_h_var = tk.StringVar(value=str(roi.get("h", 0)))

        # 全屏
        self._fullscreen_var = tk.BooleanVar(value=bool(self._scene.get("fullscreen", False)))

        # 阈值与灵敏度
        self._threshold_var = tk.StringVar(value=str(self._scene.get("threshold", 0.75)))
        self._sensitivity_var = tk.IntVar(value=int(self._scene.get("sensitivity", 50)))
        self._effective_var = tk.StringVar()

        # 是否开启
        self._enabled_var = tk.BooleanVar(value=bool(self._scene.get("enabled", False)))

        # 独立窗口
        self._standalone_var = tk.BooleanVar(value=bool(self._scene.get("standalone_window", False)))

        self._available_list: Optional[tk.Listbox] = None
        self._selected_list: Optional[tk.Listbox] = None
        self._preview_canvas: Optional[tk.Canvas] = None
        self._preview_image: Optional[Any] = None

        self._build()
        self._refresh_selected_list()
        self._update_effective()
        self._show_preview(self._selected_templates[0] if self._selected_templates else None)
        self.protocol("WM_DELETE_WINDOW", self._cancel)

    @property
    def result(self) -> Optional[Dict[str, Any]]:
        return self._result

    def _build(self):
        form_frame = ttk.Frame(self, padding=10)
        form_frame.pack(fill=tk.X)
        form_frame.columnconfigure(1, weight=1)

        row = 0
        ttk.Label(form_frame, text="场景名称:").grid(row=row, column=0, sticky=tk.W, padx=(0, 8), pady=4)
        ttk.Entry(form_frame, textvariable=self._scene_name_var).grid(row=row, column=1, sticky=tk.EW, pady=4)

        row += 1
        ttk.Label(form_frame, text="触发间隔:").grid(row=row, column=0, sticky=tk.W, padx=(0, 8), pady=4)
        ttk.Entry(form_frame, textvariable=self._interval_var, width=16).grid(row=row, column=1, sticky=tk.W, pady=4)
        ttk.Label(form_frame, text="秒").grid(row=row, column=1, sticky=tk.W, padx=(130, 0), pady=4)

        # ROI 区域
        row += 1
        roi_frame = ttk.LabelFrame(form_frame, text="场景区域 (ROI)", padding=8)
        roi_frame.grid(row=row, column=0, columnspan=2, sticky=tk.EW, pady=(8, 4))
        roi_frame.columnconfigure((1, 3, 5, 7), weight=1)

        self._fullscreen_check = ttk.Checkbutton(
            roi_frame,
            text="全屏检测",
            variable=self._fullscreen_var,
            command=self._on_fullscreen_toggle,
        )
        self._fullscreen_check.grid(row=0, column=0, columnspan=8, sticky=tk.W, pady=(0, 6))

        ttk.Label(roi_frame, text="起始 X:").grid(row=1, column=0, sticky=tk.W, padx=(0, 4))
        self._roi_x_entry = ttk.Entry(roi_frame, textvariable=self._roi_x_var, width=10)
        self._roi_x_entry.grid(row=1, column=1, sticky=tk.W, padx=(0, 12))
        ttk.Label(roi_frame, text="起始 Y:").grid(row=1, column=2, sticky=tk.W, padx=(0, 4))
        self._roi_y_entry = ttk.Entry(roi_frame, textvariable=self._roi_y_var, width=10)
        self._roi_y_entry.grid(row=1, column=3, sticky=tk.W, padx=(0, 12))
        ttk.Label(roi_frame, text="宽度:").grid(row=1, column=4, sticky=tk.W, padx=(0, 4))
        self._roi_w_entry = ttk.Entry(roi_frame, textvariable=self._roi_w_var, width=10)
        self._roi_w_entry.grid(row=1, column=5, sticky=tk.W, padx=(0, 12))
        ttk.Label(roi_frame, text="高度:").grid(row=1, column=6, sticky=tk.W, padx=(0, 4))
        self._roi_h_entry = ttk.Entry(roi_frame, textvariable=self._roi_h_var, width=10)
        self._roi_h_entry.grid(row=1, column=7, sticky=tk.W)

        # 初始化全屏状态
        if self._fullscreen_var.get():
            self._on_fullscreen_toggle()

        # 阈值与灵敏度
        row += 1
        thresh_frame = ttk.LabelFrame(form_frame, text="匹配参数", padding=8)
        thresh_frame.grid(row=row, column=0, columnspan=2, sticky=tk.EW, pady=(8, 4))
        thresh_frame.columnconfigure(1, weight=1)

        ttk.Label(thresh_frame, text="匹配阈值:").grid(row=0, column=0, sticky=tk.W, padx=(0, 8))
        ttk.Entry(thresh_frame, textvariable=self._threshold_var, width=12).grid(row=0, column=1, sticky=tk.W)
        ttk.Label(thresh_frame, text="(0.0 ~ 1.0，越大越严格)").grid(row=0, column=2, sticky=tk.W, padx=(8, 0))

        ttk.Label(thresh_frame, text="灵敏度:").grid(row=1, column=0, sticky=tk.W, padx=(0, 8), pady=(8, 0))
        scale = ttk.Scale(
            thresh_frame,
            from_=0,
            to=100,
            orient=tk.HORIZONTAL,
            variable=self._sensitivity_var,
            command=lambda _: self._update_effective(),
        )
        scale.grid(row=1, column=1, sticky=tk.EW, pady=(8, 0))
        self._sensitivity_label = ttk.Label(thresh_frame, text="50")
        self._sensitivity_label.grid(row=1, column=2, sticky=tk.W, padx=(8, 0), pady=(8, 0))

        ttk.Label(thresh_frame, text="有效阈值:").grid(row=2, column=0, sticky=tk.W, padx=(0, 8), pady=(8, 0))
        self._effective_label = ttk.Label(thresh_frame, textvariable=self._effective_var)
        self._effective_label.grid(row=2, column=1, sticky=tk.W, pady=(8, 0))

        # 是否开启
        row += 1
        ttk.Checkbutton(
            form_frame,
            text="场景是否开启",
            variable=self._enabled_var,
        ).grid(row=row, column=0, columnspan=2, sticky=tk.W, pady=(8, 0))

        # 独立窗口
        row += 1
        ttk.Checkbutton(
            form_frame,
            text="使用独立窗口显示该场景",
            variable=self._standalone_var,
        ).grid(row=row, column=0, columnspan=2, sticky=tk.W, pady=(8, 0))

        # 模板选择器
        picker_frame = ttk.Frame(self, padding=(10, 10, 10, 10))
        picker_frame.pack(fill=tk.BOTH, expand=True)
        picker_frame.columnconfigure(0, weight=1)
        picker_frame.columnconfigure(2, weight=1)
        picker_frame.columnconfigure(4, weight=0)
        picker_frame.rowconfigure(1, weight=1)

        ttk.Label(picker_frame, text="可选图片模板").grid(row=0, column=0, sticky=tk.W)
        ttk.Label(picker_frame, text="已选择模板").grid(row=0, column=2, sticky=tk.W)
        ttk.Label(picker_frame, text="图片预览").grid(row=0, column=4, sticky=tk.W)

        self._available_list = tk.Listbox(picker_frame, selectmode=tk.EXTENDED, exportselection=False)
        available_scrollbar = ttk.Scrollbar(picker_frame, orient=tk.VERTICAL, command=self._available_list.yview)
        self._available_list.configure(yscrollcommand=available_scrollbar.set)
        self._available_list.grid(row=1, column=0, sticky=tk.NSEW)
        available_scrollbar.grid(row=1, column=1, sticky=tk.NS, padx=(0, 8))

        for template in self._templates:
            self._available_list.insert(tk.END, template)
        self._available_list.bind("<<ListboxSelect>>", self._on_available_select)

        button_frame = ttk.Frame(picker_frame)
        button_frame.grid(row=1, column=1, sticky=tk.N, padx=(8, 8))
        ttk.Button(button_frame, text="添加 >>", command=self._add_selected_templates).pack(fill=tk.X, pady=(0, 8))
        ttk.Button(button_frame, text="移除", command=self._remove_selected_templates).pack(fill=tk.X)

        self._selected_list = tk.Listbox(picker_frame, selectmode=tk.EXTENDED, exportselection=False)
        selected_scrollbar = ttk.Scrollbar(picker_frame, orient=tk.VERTICAL, command=self._selected_list.yview)
        self._selected_list.configure(yscrollcommand=selected_scrollbar.set)
        self._selected_list.grid(row=1, column=2, sticky=tk.NSEW)
        selected_scrollbar.grid(row=1, column=3, sticky=tk.NS)
        self._selected_list.bind("<<ListboxSelect>>", self._on_selected_select)

        preview_frame = ttk.Frame(picker_frame, width=PREVIEW_WIDTH, height=PREVIEW_HEIGHT)
        preview_frame.grid(row=1, column=4, sticky=tk.N, padx=(10, 0))
        preview_frame.grid_propagate(False)
        self._preview_canvas = tk.Canvas(
            preview_frame,
            width=PREVIEW_WIDTH,
            height=PREVIEW_HEIGHT,
            bg="#f4f4f4",
            highlightthickness=1,
            highlightbackground="#999999",
        )
        self._preview_canvas.pack(fill=tk.BOTH, expand=True)

        action_frame = ttk.Frame(self, padding=(10, 0, 10, 10))
        action_frame.pack(fill=tk.X)
        ttk.Button(action_frame, text="确定", command=self._confirm).pack(side=tk.RIGHT, padx=(8, 0))
        ttk.Button(action_frame, text="取消", command=self._cancel).pack(side=tk.RIGHT)

    def _get_screen_resolution(self) -> tuple:
        """读取 screen_monitor.yaml 获取屏幕分辨率。"""
        config_path = Path(__file__).resolve().parent.parent / "config" / "screen_monitor.yaml"
        default_w, default_h = 1920, 1080
        if not config_path.exists():
            return default_w, default_h
        try:
            import yaml
            with config_path.open("r", encoding="utf-8") as f:
                cfg = yaml.safe_load(f) or {}
            return (
                int(cfg.get("cap_prop_frame_width", default_w)),
                int(cfg.get("cap_prop_frame_height", default_h)),
            )
        except Exception:
            return default_w, default_h

    def _on_fullscreen_toggle(self):
        """全屏勾选框切换事件。"""
        if self._fullscreen_var.get():
            w, h = self._get_screen_resolution()
            self._roi_x_var.set("0")
            self._roi_y_var.set("0")
            self._roi_w_var.set(str(w))
            self._roi_h_var.set(str(h))
            # 禁用 ROI 输入框
            self._roi_x_entry.config(state="disabled")
            self._roi_y_entry.config(state="disabled")
            self._roi_w_entry.config(state="disabled")
            self._roi_h_entry.config(state="disabled")
        else:
            # 启用 ROI 输入框
            self._roi_x_entry.config(state="normal")
            self._roi_y_entry.config(state="normal")
            self._roi_w_entry.config(state="normal")
            self._roi_h_entry.config(state="normal")

    def _update_effective(self):
        try:
            threshold = float(self._threshold_var.get().strip())
        except ValueError:
            threshold = 0.75
        sensitivity = self._sensitivity_var.get()
        effective = _compute_effective_threshold(threshold, sensitivity)
        self._effective_var.set(f"{effective:.4f}")
        self._sensitivity_label.config(text=f"{sensitivity}")

    def _add_selected_templates(self):
        if not self._available_list:
            return

        for idx in self._available_list.curselection():
            template = self._templates[idx]
            if template not in self._selected_templates:
                self._selected_templates.append(template)
        self._refresh_selected_list()
        if self._selected_templates:
            self._show_preview(self._selected_templates[-1])

    def _remove_selected_templates(self):
        if not self._selected_list:
            return

        selected_indexes = set(self._selected_list.curselection())
        self._selected_templates = [
            template
            for idx, template in enumerate(self._selected_templates)
            if idx not in selected_indexes
        ]
        self._refresh_selected_list()
        self._show_preview(self._selected_templates[0] if self._selected_templates else None)

    def _refresh_selected_list(self):
        if not self._selected_list:
            return

        self._selected_list.delete(0, tk.END)
        for template in self._selected_templates:
            self._selected_list.insert(tk.END, template)

    def _on_available_select(self, event: tk.Event):
        if not self._available_list:
            return

        selected = self._available_list.curselection()
        if not selected:
            return
        self._show_preview(self._templates[selected[0]])

    def _on_selected_select(self, event: tk.Event):
        if not self._selected_list:
            return

        selected = self._selected_list.curselection()
        if not selected:
            return
        self._show_preview(self._selected_templates[selected[0]])

    def _show_preview(self, template: Optional[Any]):
        if not self._preview_canvas:
            return

        self._preview_canvas.delete("all")
        self._preview_image = None

        if not template:
            self._draw_preview_text("未选择图片")
            return

        # 防御: template 可能是 dict
        if isinstance(template, dict):
            template = template.get("path", "")
        if not template:
            self._draw_preview_text("未选择图片")
            return

        image_path = self._base_dir / template
        if not image_path.exists():
            self._draw_preview_text("图片不存在")
            return

        if Image is None or ImageTk is None:
            self._draw_preview_text("未安装 Pillow")
            return

        try:
            image = Image.open(image_path)
            image.thumbnail((PREVIEW_WIDTH, PREVIEW_HEIGHT))
            self._preview_image = ImageTk.PhotoImage(image)
        except Exception:
            self._draw_preview_text("图片加载失败")
            return

        self._preview_canvas.create_image(
            PREVIEW_WIDTH // 2,
            PREVIEW_HEIGHT // 2,
            image=self._preview_image,
            anchor=tk.CENTER,
        )

    def _draw_preview_text(self, text: str):
        if not self._preview_canvas:
            return
        self._preview_canvas.create_text(
            PREVIEW_WIDTH // 2,
            PREVIEW_HEIGHT // 2,
            text=text,
            fill="#666666",
            anchor=tk.CENTER,
        )

    def _confirm(self):
        scene_name = self._scene_name_var.get().strip()
        if not scene_name:
            messagebox.showerror("校验失败", "场景名称不能为空", parent=self)
            return

        if not self._selected_templates:
            messagebox.showerror("校验失败", "请至少选择一个图片模板", parent=self)
            return

        try:
            trigger_interval = float(self._interval_var.get().strip())
        except ValueError:
            messagebox.showerror("校验失败", "触发间隔必须是数字", parent=self)
            return

        if trigger_interval <= 0:
            messagebox.showerror("校验失败", "触发间隔必须大于 0", parent=self)
            return

        try:
            roi_x = int(self._roi_x_var.get().strip())
            roi_y = int(self._roi_y_var.get().strip())
            roi_w = int(self._roi_w_var.get().strip())
            roi_h = int(self._roi_h_var.get().strip())
        except ValueError:
            messagebox.showerror("校验失败", "ROI 区域必须是整数", parent=self)
            return

        if roi_w <= 0 or roi_h <= 0:
            messagebox.showerror("校验失败", "ROI 宽度和高度必须大于 0", parent=self)
            return

        try:
            threshold = float(self._threshold_var.get().strip())
        except ValueError:
            messagebox.showerror("校验失败", "匹配阈值必须是数字", parent=self)
            return

        if not 0.0 <= threshold <= 1.0:
            messagebox.showerror("校验失败", "匹配阈值必须在 0.0 ~ 1.0 之间", parent=self)
            return

        sensitivity = self._sensitivity_var.get()

        scene_id = str(self._scene.get("scene_id") or time.time_ns())
        self._result = {
            "scene_id": scene_id,
            "scene_name": scene_name,
            "roi": {"x": roi_x, "y": roi_y, "w": roi_w, "h": roi_h},
            "threshold": threshold,
            "sensitivity": sensitivity,
            "enabled": self._enabled_var.get(),
            "fullscreen": self._fullscreen_var.get(),
            "standalone_window": self._standalone_var.get(),
            "trigger_interval": trigger_interval,
            "templates": [{"path": p} for p in self._selected_templates],
        }
        self.destroy()

    def _cancel(self):
        self._result = None
        self.destroy()


class SceneEditorApp:
    """场景编辑器主窗口。"""

    def __init__(self):
        self.base_dir = Path(__file__).resolve().parent.parent
        self.template_dir = self.base_dir / "template"
        self.scene_file = Path(__file__).resolve().parent / "scene_list.json"
        self.store = SceneStore(self.scene_file)
        self.templates = self._load_templates()
        self.scenes = self.store.load()

        self.root = tk.Tk()
        self.root.title("场景编辑器")
        self.root.geometry("1100x620")
        self.root.protocol("WM_DELETE_WINDOW", self.root.destroy)

        self._scene_tree: Optional[ttk.Treeview] = None
        self._build()
        self._refresh_scene_tree()

    def run(self):
        self.root.mainloop()

    def _build(self):
        top_frame = ttk.Frame(self.root, padding=10)
        top_frame.pack(fill=tk.X)

        ttk.Label(top_frame, text=f"模板目录: {self.template_dir}").pack(side=tk.LEFT)
        ttk.Label(top_frame, text=f"已加载 {len(self.templates)} 个图片模板").pack(side=tk.RIGHT)

        list_frame = ttk.Frame(self.root, padding=(10, 0, 10, 10))
        list_frame.pack(fill=tk.BOTH, expand=True)

        columns = (
            "enabled",
            "scene_name",
            "templates",
            "roi",
            "effective",
            "sensitivity",
            "standalone",
            "trigger_interval",
        )
        self._scene_tree = ttk.Treeview(list_frame, columns=columns, show="headings", selectmode="browse")
        self._scene_tree.heading("enabled", text="是否开启")
        self._scene_tree.heading("scene_name", text="场景名称")
        self._scene_tree.heading("templates", text="模板数")
        self._scene_tree.heading("roi", text="ROI 坐标")
        self._scene_tree.heading("effective", text="有效阈值")
        self._scene_tree.heading("sensitivity", text="灵敏度")
        self._scene_tree.heading("standalone", text="独立窗口")
        self._scene_tree.heading("trigger_interval", text="触发间隔")

        self._scene_tree.column("enabled", width=70, minwidth=55, stretch=False)
        self._scene_tree.column("scene_name", width=140, minwidth=90, stretch=False)
        self._scene_tree.column("templates", width=55, minwidth=45, stretch=False)
        self._scene_tree.column("roi", width=150, minwidth=110, stretch=False)
        self._scene_tree.column("effective", width=75, minwidth=55, stretch=False)
        self._scene_tree.column("sensitivity", width=60, minwidth=45, stretch=False)
        self._scene_tree.column("standalone", width=65, minwidth=45, stretch=False)
        self._scene_tree.column("trigger_interval", width=85, minwidth=65, stretch=False)

        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self._scene_tree.yview)
        self._scene_tree.configure(yscrollcommand=scrollbar.set)
        self._scene_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        action_frame = ttk.Frame(self.root, padding=(10, 0, 10, 10))
        action_frame.pack(fill=tk.X)
        ttk.Button(action_frame, text="添加场景", command=self._add_scene).pack(side=tk.LEFT)
        ttk.Button(action_frame, text="删除场景", command=self._delete_scene).pack(side=tk.LEFT, padx=8)
        ttk.Button(action_frame, text="编辑场景", command=self._edit_scene).pack(side=tk.LEFT)

    def _load_templates(self) -> List[str]:
        if not self.template_dir.exists():
            return []

        templates: List[str] = []
        for path in self.template_dir.rglob("*"):
            if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS:
                templates.append(path.relative_to(self.base_dir).as_posix())
        return sorted(templates)

    def _format_roi(self, scene: Dict[str, Any]) -> str:
        if scene.get("fullscreen"):
            return "全屏"
        roi = scene.get("roi") or {}
        if not isinstance(roi, dict):
            return "未设置"
        return f"({roi.get('x',0)},{roi.get('y',0)}) {roi.get('w',0)}x{roi.get('h',0)}"

    def _format_effective(self, scene: Dict[str, Any]) -> str:
        threshold = scene.get("threshold", 0.75)
        sensitivity = scene.get("sensitivity", 50)
        effective = _compute_effective_threshold(threshold, sensitivity)
        return f"{effective:.3f}"

    def _refresh_scene_tree(self):
        if not self._scene_tree:
            return

        self._scene_tree.delete(*self._scene_tree.get_children())
        for scene in self.scenes:
            scene_id = str(scene.get("scene_id") or "")
            template_count = len(scene.get("templates") or [])
            roi_text = self._format_roi(scene)
            effective = self._format_effective(scene)
            sensitivity = scene.get("sensitivity", 50)
            enabled = "已启用" if scene.get("enabled") else "未启用"
            standalone = "是" if scene.get("standalone_window") else "否"
            interval = scene.get("trigger_interval", "")
            self._scene_tree.insert(
                "",
                tk.END,
                iid=scene_id,
                values=(
                    enabled,
                    scene.get("scene_name") or "未命名场景",
                    template_count,
                    roi_text,
                    effective,
                    sensitivity,
                    standalone,
                    interval,
                ),
            )

    def _get_selected_scene(self) -> Optional[Dict[str, Any]]:
        if not self._scene_tree:
            return None

        selected = self._scene_tree.selection()
        if not selected:
            messagebox.showinfo("提示", "请先选择一个场景", parent=self.root)
            return None

        scene_id = selected[0]
        for scene in self.scenes:
            if str(scene.get("scene_id")) == scene_id:
                return scene
        return None

    def _add_scene(self):
        dialog = SceneDialog(self.root, "添加场景", self.templates)
        self.root.wait_window(dialog)
        if not dialog.result:
            return

        self.scenes.append(dialog.result)
        self._save_and_refresh()

    def _delete_scene(self):
        scene = self._get_selected_scene()
        if not scene:
            return

        scene_name = scene.get("scene_name") or "未命名场景"
        confirmed = messagebox.askyesno("确认删除", f"确定删除场景“{scene_name}”吗？", parent=self.root)
        if not confirmed:
            return

        scene_id = str(scene.get("scene_id"))
        self.scenes = [item for item in self.scenes if str(item.get("scene_id")) != scene_id]
        self._save_and_refresh()

    def _edit_scene(self):
        scene = self._get_selected_scene()
        if not scene:
            return

        dialog = SceneDialog(self.root, "编辑场景", self.templates, scene=scene)
        self.root.wait_window(dialog)
        if not dialog.result:
            return

        scene_id = str(scene.get("scene_id"))
        self.scenes = [
            dialog.result if str(item.get("scene_id")) == scene_id else item
            for item in self.scenes
        ]
        self._save_and_refresh()

    def _save_and_refresh(self):
        self.store.save(self.scenes)
        self._refresh_scene_tree()


def main():
    app = SceneEditorApp()
    app.run()


if __name__ == "__main__":
    main()
