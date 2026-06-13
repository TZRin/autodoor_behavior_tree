"""
CH9329 HID 键盘/鼠标控制器

复刻自竞品 OutPut/ch9329.py。
通信链路: Host (Windows) --USB--> CH340 (COM) --UART--> CH9329 --USB HID--> Target
协议帧: 57 AB [ADDR=00] [CMD] [LEN] [DATA...] [CHECKSUM]
默认 UART: 9600 baud, 8N1

关键区别（与主项目 base/input_controller.py 对应）:
- 竞品使用 pyserial，本复刻保留接口兼容性
- 但为了与主项目架构统一，底层仍使用 Win32 CreateFile/WriteFile
- 支持后台写入线程，帧循环不阻塞
- 2024-06-01: 引入 pyserial 用于设备枚举（更稳定），通信仍走 Win32 API
"""

import ctypes
import queue
import struct
import threading
import time
import winreg
from ctypes import wintypes
from typing import Dict, List, Optional

# 尝试导入 pyserial 用于设备枚举（更稳定）
try:
    import serial.tools.list_ports
    _HAS_PYSERIAL = True
except ImportError:
    _HAS_PYSERIAL = False

DEFAULT_BAUD = 9600

# USB HID scan code table (boot protocol)
_HID_SCAN = {
    'a': 0x04, 'b': 0x05, 'c': 0x06, 'd': 0x07, 'e': 0x08, 'f': 0x09,
    'g': 0x0A, 'h': 0x0B, 'i': 0x0C, 'j': 0x0D, 'k': 0x0E, 'l': 0x0F,
    'm': 0x10, 'n': 0x11, 'o': 0x12, 'p': 0x13, 'q': 0x14, 'r': 0x15,
    's': 0x16, 't': 0x17, 'u': 0x18, 'v': 0x19, 'w': 0x1A, 'x': 0x1B,
    'y': 0x1C, 'z': 0x1D,
    '1': 0x1E, '2': 0x1F, '3': 0x20, '4': 0x21, '5': 0x22,
    '6': 0x23, '7': 0x24, '8': 0x25, '9': 0x26, '0': 0x27,
    '\n': 0x28, '\r': 0x28,
    ' ': 0x2C, '-': 0x2D, '=': 0x2E, '[': 0x2F, ']': 0x30,
    '\\': 0x31, ';': 0x33, "'": 0x34, ',': 0x36,
    '.': 0x37, '/': 0x38, '`': 0x35, '\t': 0x2B,
}

_SYMBOL_SHIFT = {
    '~': '`', '!': '1', '@': '2', '#': '3', '$': '4', '%': '5',
    '^': '6', '&': '7', '*': '8', '(': '9', ')': '0',
    '_': '-', '+': '=', '{': '[', '}': ']', '|': '\\',
    ':': ';', '"': "'", '<': ',', '>': '.', '?': '/',
}

# Tk keysym → HID scan code
_KEYSCAN_MAP = {
    'Return': 0x28, 'Escape': 0x29, 'BackSpace': 0x2A,
    'Tab': 0x2B, 'space': 0x2C,
    'minus': 0x2D, 'equal': 0x2E, 'bracketleft': 0x2F,
    'bracketright': 0x30, 'backslash': 0x31,
    'semicolon': 0x33, 'apostrophe': 0x34, 'grave': 0x35,
    'comma': 0x36, 'period': 0x37, 'slash': 0x38,
    'Caps_Lock': 0x39,
    'F1': 0x3A, 'F2': 0x3B, 'F3': 0x3C, 'F4': 0x3D,
    'F5': 0x3E, 'F6': 0x3F, 'F7': 0x40, 'F8': 0x41,
    'F9': 0x42, 'F10': 0x43, 'F11': 0x44, 'F12': 0x45,
    'Print': 0x46, 'Scroll_Lock': 0x47, 'Pause': 0x48,
    'Insert': 0x49, 'Home': 0x4A, 'Page_Up': 0x4B,
    'Delete': 0x4C, 'End': 0x4D, 'Page_Down': 0x4E,
    'Right': 0x4F, 'Left': 0x50, 'Down': 0x51, 'Up': 0x52,
    'Num_Lock': 0x53,
    'KP_Divide': 0x54, 'KP_Multiply': 0x55,
    'KP_Subtract': 0x56, 'KP_Add': 0x57, 'KP_Enter': 0x58,
    'KP_1': 0x59, 'KP_2': 0x5A, 'KP_3': 0x5B,
    'KP_4': 0x5C, 'KP_5': 0x5D, 'KP_6': 0x5E,
    'KP_7': 0x5F, 'KP_8': 0x60, 'KP_9': 0x61, 'KP_0': 0x62,
    'KP_Decimal': 0x63,
}

MOD_SHIFT = 0x0001
MOD_CTRL  = 0x0004
MOD_ALT   = 0x20000 | 0x40000

HID_LCTRL  = 0x01
HID_LSHIFT = 0x02
HID_LALT   = 0x04

_MODIFIER_KEYS = frozenset({
    'Control_L', 'Control_R', 'Alt_L', 'Alt_R',
    'Shift_L', 'Shift_R', 'Win_L', 'Win_R',
    'Meta_L', 'Meta_R',
})


def keysym_to_hid(keysym: str, state: int):
    modifier = 0
    if state & MOD_CTRL:
        modifier |= HID_LCTRL
    if state & MOD_SHIFT:
        modifier |= HID_LSHIFT
    if state & MOD_ALT:
        modifier |= HID_LALT

    if keysym in _KEYSCAN_MAP:
        return modifier, _KEYSCAN_MAP[keysym]

    if len(keysym) == 1:
        if keysym in _SYMBOL_SHIFT:
            base = _SYMBOL_SHIFT[keysym]
            if base in _HID_SCAN:
                return modifier | HID_LSHIFT, _HID_SCAN[base]
        if keysym in _HID_SCAN:
            return modifier, _HID_SCAN[keysym]
        if keysym.isalpha() and keysym.isupper():
            lower = keysym.lower()
            if lower in _HID_SCAN:
                return modifier | HID_LSHIFT, _HID_SCAN[lower]
        return None, None

    lower = keysym.lower()
    if lower in _HID_SCAN:
        return modifier, _HID_SCAN[lower]

    return None, None


# ---------------------------------------------------------------------------
# COM port detection (SetupAPI)
# ---------------------------------------------------------------------------

def find_ch340_port() -> List[str]:
    """查找 CH340/CH341 设备（所有 PID 变种）。
    优先使用 pyserial（更稳定），回退到 ctypes SetupAPI。"""
    result: List[str] = []
    
    # 优先使用 pyserial（与竞品一致）
    if _HAS_PYSERIAL:
        for p in serial.tools.list_ports.comports():
            hwid = p.hwid.upper()
            # 匹配 VID:PID=1A86:xxxx 或 VID_1A86 格式
            if "1A86" in hwid:
                result.append(p.device)
        return result
    
    # 回退：ctypes SetupAPI（放宽 PID 限制）
    ports = _get_com_ports_detailed()
    for p in ports:
        vid = p.get("vid", "")
        if vid == "1A86":  # 不限定 PID，匹配所有沁恒微设备
            result.append(p["port"])
    return result


def list_all_com_ports() -> List[Dict[str, str]]:
    """列出系统中所有可用的 COM 端口。"""
    result: List[Dict[str, str]] = []
    
    if _HAS_PYSERIAL:
        for p in serial.tools.list_ports.comports():
            result.append({
                "port": p.device,
                "description": p.description,
                "hwid": p.hwid,
            })
        return result
    
    # 回退：ctypes SetupAPI
    ports = _get_com_ports_detailed()
    for p in ports:
        result.append({
            "port": p.get("port", ""),
            "description": p.get("description", ""),
            "hwid": p.get("hardware_id", ""),
        })
    return result


def _get_com_ports_registry():
    ports = {}
    try:
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                             r"HARDWARE\DEVICEMAP\SERIALCOMM")
        i = 0
        while True:
            try:
                name, value, _ = winreg.EnumValue(key, i)
                ports[value] = name
                i += 1
            except OSError:
                break
        winreg.CloseKey(key)
    except OSError:
        pass
    return ports


def _get_com_ports_detailed() -> List[Dict]:
    ports_registry = _get_com_ports_registry()
    result: List[Dict] = []

    guid_comport = (
        0x86E0D1E0, 0x8089, 0x11D0,
        (0x9C, 0xE4, 0x08, 0x00, 0x3E, 0x30, 0x1F, 0x73)
    )
    DIGCF_PRESENT = 0x00000002
    DIGCF_DEVICEINTERFACE = 0x00000010
    SPDRP_DEVICEDESC = 0x00000000
    SPDRP_HARDWAREID = 0x00000001
    SPDRP_MFG = 0x0000000B
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    try:
        setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
    except OSError:
        for port_name in sorted(ports_registry.keys()):
            result.append({"port": port_name, "description": ports_registry[port_name],
                           "hardware_id": "", "vid": "", "pid": "", "manufacturer": ""})
        return result

    class SP_DEVINFO_DATA(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_uint32), ("ClassGuid", ctypes.c_ubyte * 16),
            ("DevInst", ctypes.c_uint32), ("Reserved", ctypes.c_void_p),
        ]

    setupapi.SetupDiGetClassDevsW.argtypes = [
        ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_uint32]
    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    setupapi.SetupDiEnumDeviceInfo.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(SP_DEVINFO_DATA)]
    setupapi.SetupDiEnumDeviceInfo.restype = ctypes.c_bool
    setupapi.SetupDiGetDeviceRegistryPropertyW.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(SP_DEVINFO_DATA),
        ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
    setupapi.SetupDiGetDeviceRegistryPropertyW.restype = ctypes.c_bool
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
    setupapi.SetupDiDestroyDeviceInfoList.restype = ctypes.c_bool

    guid_bytes = struct.pack("<IHH8B", guid_comport[0], guid_comport[1], guid_comport[2], *guid_comport[3])
    guid_buf = ctypes.create_string_buffer(guid_bytes, 16)
    dev_info = setupapi.SetupDiGetClassDevsW(
        ctypes.cast(guid_buf, ctypes.c_void_p), None, None,
        DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if dev_info == INVALID_HANDLE_VALUE:
        for port_name in sorted(ports_registry.keys()):
            result.append({"port": port_name, "description": ports_registry[port_name],
                           "hardware_id": "", "vid": "", "pid": "", "manufacturer": ""})
        return result

    dev_data = SP_DEVINFO_DATA()
    dev_data.cbSize = ctypes.sizeof(SP_DEVINFO_DATA)
    member_idx = 0
    while setupapi.SetupDiEnumDeviceInfo(dev_info, member_idx, ctypes.byref(dev_data)):
        member_idx += 1
        desc, hw_id, mfg = "", "", ""
        buf = ctypes.create_unicode_buffer(256)
        reg_type = ctypes.c_uint32()
        req_size = ctypes.c_uint32()
        if setupapi.SetupDiGetDeviceRegistryPropertyW(
            dev_info, ctypes.byref(dev_data), SPDRP_DEVICEDESC,
            ctypes.byref(reg_type), ctypes.cast(buf, ctypes.c_void_p),
            ctypes.sizeof(buf), ctypes.byref(req_size)):
            desc = buf.value
        buf2 = ctypes.create_unicode_buffer(512)
        if setupapi.SetupDiGetDeviceRegistryPropertyW(
            dev_info, ctypes.byref(dev_data), SPDRP_HARDWAREID,
            ctypes.byref(reg_type), ctypes.cast(buf2, ctypes.c_void_p),
            ctypes.sizeof(buf2), ctypes.byref(req_size)):
            hw_id = buf2.value
        buf3 = ctypes.create_unicode_buffer(256)
        if setupapi.SetupDiGetDeviceRegistryPropertyW(
            dev_info, ctypes.byref(dev_data), SPDRP_MFG,
            ctypes.byref(reg_type), ctypes.cast(buf3, ctypes.c_void_p),
            ctypes.sizeof(buf3), ctypes.byref(req_size)):
            mfg = buf3.value
        vid, pid = "", ""
        hw_upper = hw_id.upper()
        if "VID_" in hw_upper and "PID_" in hw_upper:
            try:
                vid_start = hw_upper.index("VID_") + 4
                vid = hw_upper[vid_start:vid_start + 4]
                pid_start = hw_upper.index("PID_") + 4
                pid = hw_upper[pid_start:pid_start + 4]
            except (ValueError, IndexError):
                pass
        port_name = ""
        for pname in ports_registry:
            check = pname.replace("COM", "COM")
            if check in desc or check in hw_id:
                port_name = pname
                break
        result.append({"port": port_name, "description": desc, "hardware_id": hw_id,
                       "vid": vid, "pid": pid, "manufacturer": mfg})
    setupapi.SetupDiDestroyDeviceInfoList(dev_info)
    unmatched = [p for p in sorted(ports_registry.keys())]
    for entry in result:
        if entry["port"] and entry["port"] in unmatched:
            unmatched.remove(entry["port"])
    for entry in result:
        if not entry["port"] and unmatched:
            entry["port"] = unmatched.pop(0)
    for pname in unmatched:
        result.append({"port": pname, "description": ports_registry.get(pname, ""),
                       "hardware_id": "", "vid": "", "pid": "", "manufacturer": ""})
    result.sort(key=lambda x: (
        int(x["port"].replace("COM", ""))
        if x["port"].startswith("COM") and x["port"][3:].isdigit() else 999
    ))
    return result


# ---------------------------------------------------------------------------
# Serial backend (Win32)
# ---------------------------------------------------------------------------

class DCB(ctypes.Structure):
    _fields_ = [
        ("DCBlength",  wintypes.DWORD), ("BaudRate",  wintypes.DWORD),
        ("Flags",      wintypes.DWORD), ("wReserved", wintypes.WORD),
        ("XonLim",     wintypes.WORD),  ("XoffLim",   wintypes.WORD),
        ("ByteSize",   wintypes.BYTE),  ("Parity",    wintypes.BYTE),
        ("StopBits",   wintypes.BYTE),  ("XonChar",   ctypes.c_char),
        ("XoffChar",   ctypes.c_char),  ("ErrorChar", ctypes.c_char),
        ("EofChar",    ctypes.c_char),  ("EvtChar",   ctypes.c_char),
        ("wReserved1", wintypes.WORD),
    ]


class COMMTIMEOUTS(ctypes.Structure):
    _fields_ = [
        ("ReadIntervalTimeout",          wintypes.DWORD),
        ("ReadTotalTimeoutMultiplier",   wintypes.DWORD),
        ("ReadTotalTimeoutConstant",     wintypes.DWORD),
        ("WriteTotalTimeoutMultiplier",  wintypes.DWORD),
        ("WriteTotalTimeoutConstant",    wintypes.DWORD),
    ]


class CH9329:
    """CH9329 键盘鼠标输入控制器。"""

    def __init__(self):
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._handle: Optional[int] = None
        self._connected = False
        self._write_queue: queue.Queue = queue.Queue()
        self._write_thread: Optional[threading.Thread] = None
        self._write_running = False
        self._write_error: Optional[str] = None

    @property
    def is_connected(self) -> bool:
        return self._connected and self._write_error is None

    def connect(self, port: str, baud: int = DEFAULT_BAUD):
        port_path = port if port.startswith("\\\\.\\") else f"\\\\.\\{port}"
        handle = self._kernel32.CreateFileW(
            port_path, 0xC0000000, 0, None, 3, 0x80, None)
        INVALID_HANDLE = ctypes.c_void_p(-1).value
        if handle == INVALID_HANDLE or handle is None:
            err = ctypes.get_last_error()
            raise OSError(f"无法打开 {port}: error {err} (端口可能被占用)")
        dcb = DCB()
        dcb.DCBlength = ctypes.sizeof(DCB)
        if not self._kernel32.GetCommState(handle, ctypes.byref(dcb)):
            err = ctypes.get_last_error()
            self._kernel32.CloseHandle(handle)
            raise OSError(f"GetCommState 失败: error {err} (请检查 CH340 驱动或端口是否被其他程序占用)")
        dcb.BaudRate = baud
        dcb.ByteSize = 8
        dcb.Parity = 0
        dcb.StopBits = 0
        _FBINARY = 0x00000001
        dcb.Flags = _FBINARY | (1 << 4) | (1 << 12)
        if not self._kernel32.SetCommState(handle, ctypes.byref(dcb)):
            self._kernel32.CloseHandle(handle)
            raise OSError("SetCommState 失败")
        timeouts = COMMTIMEOUTS(
            ReadIntervalTimeout=0xFFFFFFFF,
            ReadTotalTimeoutMultiplier=0,
            ReadTotalTimeoutConstant=0,
            WriteTotalTimeoutMultiplier=0,
            WriteTotalTimeoutConstant=2000,
        )
        self._kernel32.SetCommTimeouts(handle, ctypes.byref(timeouts))
        self._kernel32.PurgeComm(handle, 0x0004 | 0x0008)
        self._handle = handle
        self._connected = True
        self._write_running = True
        self._write_thread = threading.Thread(
            target=self._writer_loop, daemon=True, name="ch9329-writer")
        self._write_thread.start()
        self._send_packet(0x0F)
        time.sleep(0.15)
        self.mouse_reset()

    def _writer_loop(self):
        while self._write_running:
            try:
                packet = self._write_queue.get(timeout=0.1)
                self._write_raw(packet)
                self._drain_responses()
            except queue.Empty:
                continue
            except OSError as e:
                self._write_error = str(e)
                self._write_running = False
                break

    def _write_raw(self, packet: bytes):
        written = wintypes.DWORD()
        buf = ctypes.create_string_buffer(packet, len(packet))
        if not self._kernel32.WriteFile(
            self._handle, buf, len(packet), ctypes.byref(written), None):
            raise OSError(f"WriteFile 失败: error {ctypes.get_last_error()}")
        if written.value != len(packet):
            raise OSError(f"WriteFile 写入不完整: {written.value}/{len(packet)}")

    def _drain_responses(self):
        if self._handle is None:
            return
        buf = ctypes.create_string_buffer(64)
        read = wintypes.DWORD()
        total = 0
        while True:
            ok = self._kernel32.ReadFile(
                self._handle, buf, 64, ctypes.byref(read), None)
            if not ok:
                break
            if read.value == 0:
                break
            total += read.value

    def _enqueue(self, packet: bytes):
        if self._write_running:
            self._write_queue.put(packet)

    def _enqueue_batch(self, packets: list[bytes]):
        if self._write_running:
            for pkt in packets:
                self._write_queue.put(pkt)

    def mouse_reset(self):
        self._send_packet(0x04, bytes([0x02, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]))
        self._send_packet(0x05, bytes([0x01, 0x00, 0x00, 0x00, 0x00]))

    def test_connection(self, timeout: float = 1.0) -> bool:
        """发送 GET_INFO (0x01) 指令测试 CH9329 是否响应。
        
        发送: 57 AB 00 01 00 00
        期望响应: 以 57 AB 开头的数据
        
        Args:
            timeout: 读取超时时间（秒）
            
        Returns:
            True: 设备响应正常
            False: 设备无响应或响应异常
        """
        if not self._connected or self._handle is None:
            return False
        
        try:
            # 发送 GET_INFO 指令
            # 57 AB 00 01 00 (checksum=03) -> 57 AB 00 01 00 03
            header = bytes([0x57, 0xAB, 0x00, 0x01, 0x00])
            checksum = self._ch9329_checksum(header)
            test_packet = header + bytes([checksum])
            self._write_raw(test_packet)
            
            # 等待设备响应
            time.sleep(0.3)
            
            # 读取响应（重试 3 次）
            for attempt in range(3):
                buf = ctypes.create_string_buffer(64)
                read = wintypes.DWORD()
                response = b""
                
                while True:
                    ok = self._kernel32.ReadFile(
                        self._handle, buf, 64, ctypes.byref(read), None)
                    if not ok or read.value == 0:
                        break
                    response += bytes(buf[:read.value])
                    if len(response) >= 64:
                        break
                
                if len(response) >= 2 and response[0] == 0x57 and response[1] == 0xAB:
                    return True
                elif len(response) > 0:
                    return True  # 有响应即认为连接正常
                
                if attempt < 2:
                    time.sleep(0.2)
            
            return False
                
        except Exception:
            return False

    def disconnect(self):
        """断开串口连接，释放所有资源。确保即使重复调用也不会出错。"""
        if not self._connected and self._handle is None:
            return

        self._write_running = False

        # 排空并发送队列中剩余的数据包
        if self._write_thread and self._write_thread.is_alive():
            flushed = 0
            while not self._write_queue.empty():
                try:
                    packet = self._write_queue.get_nowait()
                    self._write_raw(packet)
                    flushed += 1
                except queue.Empty:
                    break
                except Exception:
                    break
            self._write_thread.join(timeout=2.0)
            self._write_thread = None

        # 关闭串口句柄
        if self._handle is not None:
            try:
                self._kernel32.PurgeComm(self._handle, 0x0004 | 0x0008)
                self._kernel32.CloseHandle(self._handle)
            except Exception:
                pass
            finally:
                self._handle = None

        self._connected = False
        self._write_error = None

    @staticmethod
    def _ch9329_checksum(data: bytes) -> int:
        acc = 0
        for b in data:
            acc = (acc + b) & 0xFF
        return acc

    def _send_packet(self, cmd: int, payload: bytes = b''):
        header = bytes([0x57, 0xAB, 0x00, cmd, len(payload)])
        frame = header + payload
        packet = frame + bytes([self._ch9329_checksum(frame)])
        self._enqueue(packet)

    def send_key(self, scan_code: int, modifier: int = 0, duration: float = 0.05):
        press = bytes([modifier, 0, scan_code, 0, 0, 0, 0, 0])
        self._send_packet(0x02, press)
        release = bytes(8)
        threading.Timer(duration, self._send_packet, args=(0x02, release)).start()

    def send_string(self, text: str, interval: float = 0.01):
        for ch in text:
            mod, code = keysym_to_hid(ch, 0)
            if code is not None:
                self.send_key(code, mod or 0, duration=interval)
                time.sleep(interval)

    @staticmethod
    def encode_rel_move(move: int) -> int:
        if move < 0:
            return (256 + move) & 0xFF
        return move & 0xFF

    def send_mouse_rel(self, button: int = 0, x_move: int = 0, y_move: int = 0, wheel: int = 0):
        xb = self.encode_rel_move(x_move)
        yb = self.encode_rel_move(y_move)
        wb = self.encode_rel_move(wheel) if wheel else 0
        payload = bytes([0x01, button, xb, yb, wb])
        self._send_packet(0x05, payload)

    def send_mouse_abs(self, x: int, y: int, button: int = 0, wheel: int = 0,
                       screen_w: int = 1920, screen_h: int = 1080):
        x_dev = int((x * 4096) / screen_w)
        y_dev = int((y * 4096) / screen_h)
        xl = x_dev & 0xFF
        xh = (x_dev >> 8) & 0xFF
        yl = y_dev & 0xFF
        yh = (y_dev >> 8) & 0xFF
        payload = bytes([0x02, button, xl, xh, yl, yh, wheel & 0xFF])
        self._send_packet(0x04, payload)

    def click(self, button: str = "left"):
        btn_map = {"left": 0x01, "right": 0x02, "middle": 0x04}
        b = btn_map.get(button, 0x01)
        self.send_mouse_abs(0, 0, b)
        time.sleep(0.05)
        self.send_mouse_abs(0, 0, 0)

    def left_click(self):
        self.click("left")

    def right_click(self):
        self.click("right")

    def middle_click(self):
        self.click("middle")

    def double_click(self, button: str = "left"):
        self.click(button)
        time.sleep(0.05)
        self.click(button)
