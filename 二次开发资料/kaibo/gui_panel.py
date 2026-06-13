"""
gui_panel.py — tkinter 开波主控面板

按复刻路线整理为：系统状态、控制面板、场景监控、共享内存、运行日志。
"""

import datetime
import json
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk
from typing import Any, Callable, Dict, List, Optional, Tuple

from state_machine import StateMachine


class GuiPanel:
    """开波主控中心 GUI。"""

    def __init__(self, state_machine: StateMachine, title: str = "Kaibo Control Panel"):
        self.state = state_machine
        self.title = title
        self.root: Optional[tk.Tk] = None
        self._callbacks: Dict[str, List[Callable]] = {}
        self._status_labels: Dict[str, tk.Label] = {}
        self._log_text: Optional[scrolledtext.ScrolledText] = None
        self._scene_list: Optional[ttk.Treeview] = None
        self._shared_memory_tree: Optional[ttk.Treeview] = None
        self._sm_button: Optional[tk.Button] = None
        self._game_area_var: Optional[tk.StringVar] = None
        self._game_area_combo: Optional[ttk.Combobox] = None
        self._pending_logs: List[str] = []

        self._serial_port_text = "未连接"
        self._serial_tree: Optional[ttk.Treeview] = None
        self._serial_connect_button: Optional[tk.Button] = None
        self._available_ports: List[Dict[str, str]] = []
        self._connected_port: Optional[str] = None
        self._monitor_running = False
        self._monitor_session_id: Optional[str] = None
        self._scene_items: List[str] = []
        self._shared_memory_rows: List[Tuple[str, str]] = []
        self._shared_memory_refresh_interval = 5000

    def build(self):
        """构建 GUI 界面。"""
        self.root = tk.Tk()
        self.root.title("开波主控面板")
        self.root.geometry("760x760")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self._build_status_section()
        self._build_serial_section()
        self._build_control_section()
        self._build_scene_section()
        self._build_shared_memory_section()
        self._build_log_section()

        self.set_serial_port(self._serial_port_text if self._serial_port_text != "未连接" else None)
        self.set_screen_monitor_status(self._monitor_running, self._monitor_session_id)
        self.set_scene_list(self._scene_items)
        self.set_shared_memory_data(dict(self._shared_memory_rows))
        self._schedule_shared_memory_refresh()

    def _build_status_section(self):
        status_frame = ttk.LabelFrame(self.root, text="系统状态", padding=10)
        status_frame.pack(fill=tk.X, padx=10, pady=5)
        status_frame.columnconfigure(1, weight=1)

        ttk.Label(status_frame, text="已连接串口名称:").grid(row=0, column=0, sticky=tk.W, padx=(0, 8), pady=3)
        self._status_labels["serial_port"] = tk.Label(
            status_frame, text="未连接", anchor=tk.W, fg="red", font=("Consolas", 9)
        )
        self._status_labels["serial_port"].grid(row=0, column=1, sticky=tk.EW, pady=3)

        ttk.Label(status_frame, text="被控机监视器:").grid(row=1, column=0, sticky=tk.W, padx=(0, 8), pady=3)
        self._status_labels["screen_monitor"] = tk.Label(
            status_frame, text="未启动", anchor=tk.W, fg="red", font=("Consolas", 9)
        )
        self._status_labels["screen_monitor"].grid(row=1, column=1, sticky=tk.EW, pady=3)

    def _build_serial_section(self):
        serial_frame = ttk.LabelFrame(self.root, text="串口列表", padding=10)
        serial_frame.pack(fill=tk.X, padx=10, pady=5)
        serial_frame.columnconfigure(0, weight=1)

        columns = ("port", "status")
        self._serial_tree = ttk.Treeview(
            serial_frame,
            columns=columns,
            show="headings",
            height=4,
            selectmode="browse",
        )
        self._serial_tree.heading("port", text="串口名称")
        self._serial_tree.heading("status", text="连接状态")
        self._serial_tree.column("port", width=280, minwidth=120, stretch=True)
        self._serial_tree.column("status", width=120, minwidth=80, stretch=False)
        self._serial_tree.grid(row=0, column=0, sticky=tk.EW, pady=(0, 6))

        scrollbar = ttk.Scrollbar(serial_frame, orient=tk.VERTICAL, command=self._serial_tree.yview)
        self._serial_tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.grid(row=0, column=1, sticky=tk.NS, pady=(0, 6))

        self._serial_connect_button = tk.Button(
            serial_frame,
            text="连接键鼠线",
            command=self._on_connect_serial_clicked,
            bg="#2196F3",
            fg="white",
            font=("Arial", 10, "bold"),
            width=16,
        )
        self._serial_connect_button.grid(row=1, column=0, columnspan=2, sticky=tk.E, pady=(2, 0))

    def _on_connect_serial_clicked(self):
        port = self.get_selected_serial_port()
        if not port:
            self.show_error_dialog("未选择串口", "请先在串口列表中选择一个串口。")
            return
        self._trigger("connect_serial", port)

    def _build_control_section(self):
        control_frame = ttk.LabelFrame(self.root, text="控制面板", padding=10)
        control_frame.pack(fill=tk.X, padx=10, pady=5)

        ttk.Label(control_frame, text="游戏区域:").pack(side=tk.LEFT, padx=(0, 6))
        self._game_area_var = tk.StringVar(value="")
        self._game_area_combo = ttk.Combobox(
            control_frame,
            textvariable=self._game_area_var,
            values=("1920x1080", "1280x720"),
            state="readonly",
            width=12,
        )
        self._game_area_combo.pack(side=tk.LEFT, padx=(0, 10))

        self._sm_button = tk.Button(
            control_frame,
            text="启动被控机监视器",
            command=lambda: self._trigger("start_screen_monitor"),
            bg="#4CAF50",
            fg="white",
            font=("Arial", 10, "bold"),
            width=20,
        )
        self._sm_button.pack(side=tk.LEFT, padx=(0, 10))

        tk.Button(
            control_frame,
            text="重新定位游戏窗口",
            command=lambda: self._trigger("relocate_game_window"),
            width=18,
        ).pack(side=tk.LEFT, padx=(0, 10))

        tk.Button(
            control_frame,
            text="识别小地图",
            command=lambda: self._trigger("detect_minimap"),
            width=14,
        ).pack(side=tk.LEFT, padx=(0, 10))

        tk.Button(
            control_frame,
            text="打开场景编辑器",
            command=lambda: self._trigger("open_scene_editor"),
            width=18,
        ).pack(side=tk.LEFT)

    def get_selected_game_area(self) -> Optional[Dict[str, int]]:
        """返回控制面板选择的游戏区域。"""
        if not self._game_area_var:
            return None
        value = self._game_area_var.get().strip()
        if not value:
            return None
        try:
            width_text, height_text = value.lower().split("x", 1)
            width = int(width_text)
            height = int(height_text)
        except (ValueError, TypeError):
            return None
        return {"x": 0, "y": 0, "w": width, "h": height}

    def _build_scene_section(self):
        scene_frame = ttk.LabelFrame(self.root, padding=10)
        scene_frame.pack(fill=tk.BOTH, expand=False, padx=10, pady=5)

        header_frame = ttk.Frame(scene_frame)
        header_frame.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(header_frame, text="场景监控", font=("Arial", 10, "bold")).pack(side=tk.LEFT)
        tk.Button(
            header_frame,
            text="重新加载场景",
            command=lambda: self._trigger("reload_scenes"),
            width=14,
        ).pack(side=tk.RIGHT)

        list_frame = ttk.Frame(scene_frame)
        list_frame.pack(fill=tk.BOTH, expand=True)

        columns = (
            "enabled",
            "scene_name",
            "template_count",
            "roi",
            "effective",
            "sensitivity",
            "standalone",
            "trigger_interval",
        )
        self._scene_list = ttk.Treeview(
            list_frame,
            columns=columns,
            show="headings",
            height=6,
            selectmode="browse",
        )
        self._scene_list.heading("enabled", text="开启")
        self._scene_list.heading("scene_name", text="场景名称")
        self._scene_list.heading("template_count", text="模板数")
        self._scene_list.heading("roi", text="ROI 坐标")
        self._scene_list.heading("effective", text="有效阈值")
        self._scene_list.heading("sensitivity", text="灵敏度")
        self._scene_list.heading("standalone", text="独立窗口")
        self._scene_list.heading("trigger_interval", text="触发间隔")

        self._scene_list.column("enabled", width=50, minwidth=40, stretch=False, anchor=tk.CENTER)
        self._scene_list.column("scene_name", width=120, minwidth=80, stretch=True)
        self._scene_list.column("template_count", width=50, minwidth=40, stretch=False)
        self._scene_list.column("roi", width=130, minwidth=90, stretch=False)
        self._scene_list.column("effective", width=65, minwidth=50, stretch=False)
        self._scene_list.column("sensitivity", width=50, minwidth=40, stretch=False)
        self._scene_list.column("standalone", width=60, minwidth=45, stretch=False)
        self._scene_list.column("trigger_interval", width=70, minwidth=55, stretch=False)

        scene_scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self._scene_list.yview)
        self._scene_list.configure(yscrollcommand=scene_scrollbar.set)
        self._scene_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scene_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def _build_shared_memory_section(self):
        shm_frame = ttk.LabelFrame(self.root, text="共享内存", padding=10)
        shm_frame.pack(fill=tk.BOTH, expand=False, padx=10, pady=5)

        columns = ("field", "value")
        self._shared_memory_tree = ttk.Treeview(
            shm_frame,
            columns=columns,
            show="headings",
            height=7,
        )
        self._shared_memory_tree.heading("field", text="字段名")
        self._shared_memory_tree.heading("value", text="值")
        self._shared_memory_tree.column("field", width=180, minwidth=120, stretch=False)
        self._shared_memory_tree.column("value", width=440, minwidth=240, stretch=True)

        shm_scrollbar = ttk.Scrollbar(shm_frame, orient=tk.VERTICAL, command=self._shared_memory_tree.yview)
        self._shared_memory_tree.configure(yscrollcommand=shm_scrollbar.set)
        self._shared_memory_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        shm_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def _build_log_section(self):
        log_frame = ttk.LabelFrame(self.root, text="运行日志", padding=10)
        log_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        self._log_text = scrolledtext.ScrolledText(
            log_frame, height=12, state=tk.NORMAL, font=("Consolas", 9), wrap=tk.WORD
        )
        self._log_text.pack(fill=tk.BOTH, expand=True)

        # 禁止编辑，但保留鼠标选择和 Ctrl+C 复制。
        self._log_text.bind("<Key>", lambda e: "break")
        self._log_text.bind("<Control-c>", lambda e: None)
        self._log_text.bind("<Control-C>", lambda e: None)
        for message in self._pending_logs:
            self._append_log(message)
        self._pending_logs.clear()

    def set_serial_port(self, port: Optional[str]):
        """设置已连接串口名称。"""
        self._serial_port_text = port or "未连接"
        self._connected_port = port
        label = self._status_labels.get("serial_port")
        if label:
            if port:
                label.config(text=port, fg="green")
            else:
                label.config(text="未连接", fg="red")
        self._refresh_serial_tree_status()

    def set_serial_ports(self, ports: List[Dict[str, str]], connected_port: Optional[str] = None):
        """刷新串口列表。"""
        self._available_ports = list(ports)
        self._connected_port = connected_port
        if not self._serial_tree:
            return
        for item_id in self._serial_tree.get_children():
            self._serial_tree.delete(item_id)
        for p in ports:
            port_name = p.get("port", "")
            desc = p.get("description", "")
            display = f"{port_name}  ({desc})" if desc else port_name
            status = "已连接" if port_name == connected_port else "未连接"
            self._serial_tree.insert("", tk.END, iid=port_name, values=(display, status))

    def _refresh_serial_tree_status(self):
        if not self._serial_tree:
            return
        for item_id in self._serial_tree.get_children():
            values = self._serial_tree.item(item_id, "values")
            display = values[0] if values else ""
            status = "已连接" if item_id == self._connected_port else "未连接"
            self._serial_tree.item(item_id, values=(display, status))

    def get_selected_serial_port(self) -> Optional[str]:
        """返回当前选中的串口名称。"""
        if not self._serial_tree:
            return None
        selection = self._serial_tree.selection()
        if not selection:
            return None
        return selection[0]

    def show_error_dialog(self, title: str, message: str):
        """显示错误弹窗。"""
        if self.root:
            try:
                messagebox.showerror(title, message, parent=self.root)
            except tk.TclError:
                pass

    def set_connect_button_state(self, enabled: bool):
        """设置连接按钮状态（仅失败恢复时使用）。"""
        if self._serial_connect_button:
            if enabled:
                self._serial_connect_button.config(
                    state=tk.NORMAL,
                    text="连接键鼠线",
                    bg="#2196F3"
                )
            else:
                self._serial_connect_button.config(
                    state=tk.DISABLED,
                    text="连接中...",
                    bg="#9E9E9E"
                )

    def set_serial_connected(self, connected: bool):
        """设置串口已连接状态，成功后永久禁用连接按钮。"""
        if self._serial_connect_button:
            if connected:
                self._serial_connect_button.config(
                    state=tk.DISABLED,
                    text="已连接",
                    bg="#9E9E9E"
                )
            else:
                self._serial_connect_button.config(
                    state=tk.NORMAL,
                    text="连接键鼠线",
                    bg="#2196F3"
                )

    def set_screen_monitor_status(self, running: bool, session_id: Optional[str] = None):
        """设置被控机监视器状态。"""
        self._monitor_running = running
        self._monitor_session_id = session_id

        label = self._status_labels.get("screen_monitor")
        if label:
            if running and session_id:
                label.config(text=f"已启动（session_id: {session_id}）", fg="green")
            elif running:
                label.config(text="已启动", fg="green")
            else:
                label.config(text="未启动", fg="red")

        if self._sm_button:
            if running:
                self._sm_button.config(text="拉起被控机监视器", bg="#FF9800", state=tk.NORMAL)
            else:
                self._sm_button.config(text="启动被控机监视器", bg="#4CAF50", state=tk.NORMAL)

    def set_scene_list(self, items: List[Any]):
        """刷新场景监控列表。"""
        if not self._scene_list:
            return

        for item_id in self._scene_list.get_children():
            self._scene_list.delete(item_id)

        for item in items:
            scene_id, values = self._format_scene_item(item)
            self._scene_list.insert("", tk.END, iid=scene_id, values=values)

    def _format_scene_item(self, item: Any) -> tuple:
        """返回 (scene_id, values_tuple)。"""
        if not isinstance(item, dict):
            return ("", ("☐", str(item), "", "", "", "", "", ""))

        scene_id = str(item.get("scene_id", ""))
        name = item.get("scene_name") or item.get("name") or "未命名场景"
        templates = item.get("templates") or item.get("template_list") or []
        template_count = len(templates) if isinstance(templates, list) else 0

        roi = item.get("roi") or {}
        if item.get("fullscreen"):
            roi_text = "全屏"
        else:
            roi_text = f"({roi.get('x', 0)},{roi.get('y', 0)}) {roi.get('w', 0)}x{roi.get('h', 0)}"

        threshold = item.get("threshold", 0.75)
        sensitivity = item.get("sensitivity", 50)
        effective = self._compute_effective_threshold(threshold, sensitivity)

        standalone = "是" if item.get("standalone_window") else "否"
        interval = item.get("trigger_interval", "")
        enabled_str = "已启用" if item.get("enabled") else "未启用"

        return (
            scene_id,
            (
                enabled_str,
                name,
                template_count,
                roi_text,
                f"{effective:.3f}",
                sensitivity,
                standalone,
                interval,
            ),
        )

    @staticmethod
    def _compute_effective_threshold(threshold: float, sensitivity: int) -> float:
        return max(0.05, min(0.99, threshold * (1 - (sensitivity - 50) / 200)))

    def set_shared_memory_data(self, data: Any):
        """刷新共享内存表格。"""
        self._shared_memory_rows = self._format_shared_memory_rows(data)
        if not self._shared_memory_tree:
            return

        for item_id in self._shared_memory_tree.get_children():
            self._shared_memory_tree.delete(item_id)

        for field, value in self._shared_memory_rows:
            self._shared_memory_tree.insert("", tk.END, values=(field, value))

    def _format_shared_memory_rows(self, data: Any) -> List[Tuple[str, str]]:
        if not isinstance(data, dict):
            return []

        rows: List[Tuple[str, str]] = []
        for field, value in data.items():
            rows.append((str(field), self._format_shared_memory_value(value)))
        return rows

    def _format_shared_memory_value(self, value: Any) -> str:
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        if value is None:
            return "null"
        return str(value)

    def _schedule_shared_memory_refresh(self, initial_delay: int = 5000):
        if not self.root:
            return
        try:
            if not self.root.winfo_exists():
                return
            self.root.after(initial_delay, self._refresh_shared_memory)
        except tk.TclError:
            return

    def _refresh_shared_memory(self):
        self._trigger("refresh_shared_memory")
        self._schedule_shared_memory_refresh(self._shared_memory_refresh_interval)

    def set_connection_status(self, name: str, connected: bool):
        """兼容旧后台调用；路线版 GUI 不再显示这些状态。"""
        return

    def set_apple_position(self, x: Optional[int], y: Optional[int]):
        """兼容旧后台调用；路线版 GUI 不再显示苹果坐标。"""
        return

    @property
    def mobbing_enabled(self) -> bool:
        """路线版 GUI 不提供刷怪脚本开关。"""
        return False

    def log(self, message: str):
        """添加带时间戳的日志。"""
        if not self._log_text:
            self._pending_logs.append(message)
            return
        self._append_log(message)

    def _append_log(self, message: str):
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        try:
            self._log_text.insert(tk.END, f"[{timestamp}] {message}\n")
            self._log_text.see(tk.END)
        except tk.TclError:
            return

    @property
    def log_ready(self) -> bool:
        """日志文本框是否已创建。"""
        return self._log_text is not None

    def on(self, event: str, callback: Callable):
        """注册按钮事件回调。"""
        if event not in self._callbacks:
            self._callbacks[event] = []
        self._callbacks[event].append(callback)

    def _trigger(self, event: str, *args):
        """触发事件。"""
        for cb in self._callbacks.get(event, []):
            try:
                cb(*args)
            except Exception as e:
                self.log(f"[主控] 回调错误: {e}")

    def _on_close(self):
        """窗口关闭处理。"""
        self._trigger("close")
        if self.root:
            self.root.destroy()

    def run(self):
        """启动 GUI 主循环。"""
        if self.root:
            self.root.mainloop()

    def is_alive(self) -> bool:
        """检查 GUI 是否仍在运行。"""
        return self.root is not None and self.root.winfo_exists()
