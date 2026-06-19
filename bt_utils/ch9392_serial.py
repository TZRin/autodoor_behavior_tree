import ctypes
import json
import os
import re
import struct
import subprocess
import sys
import time
import winreg
from ctypes import wintypes
from typing import Any, Dict, List, Optional


DEFAULT_CONFIG_PATH = os.path.normpath(
    os.path.join(os.path.dirname(os.path.dirname(__file__)), "config", "ch9392_default_commands.json")
)


def list_serial_ports() -> List[Dict[str, str]]:
    """列出可用串口。优先使用 pyserial，其次调用独立 helper 脚本，最后回退到 SetupAPI/注册表。"""
    ports: List[Dict[str, str]] = []

    try:
        import serial.tools.list_ports
        ports = [
            {"port": item.device, "description": item.description, "hwid": item.hwid}
            for item in serial.tools.list_ports.comports()
        ]
    except Exception:
        ports = _list_serial_ports_from_helper() or []

    if not ports and os.name == "nt":
        ports = _list_serial_ports_setupapi() or []

    for item in ports:
        item["name"] = _extract_port_name(item.get("description", ""))

    return sorted(ports, key=lambda item: _port_sort_key(item.get("port", "")))


def _list_serial_ports_from_helper() -> Optional[List[Dict[str, str]]]:
    """调用独立 helper 脚本（依赖 pyserial）获取串口列表。"""
    helper_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "list_serial_ports_helper.py")
    if not os.path.exists(helper_path):
        return None
    try:
        result = subprocess.run(
            [sys.executable, helper_path],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        data = json.loads(result.stdout)
        if isinstance(data, list):
            return data
    except Exception:
        pass
    return None


def _extract_port_name(description: str) -> str:
    name = description.strip()
    name = re.sub(r"\s*\([^)]*\)\s*$", "", name)
    name = name.strip()
    if not name:
        return "未知串口"
    return name


def _port_sort_key(port: str) -> int:
    if port.upper().startswith("COM") and port[3:].isdigit():
        return int(port[3:])
    return 9999


def _get_com_ports_registry() -> Dict[str, str]:
    ports: Dict[str, str] = {}
    try:
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM")
        index = 0
        while True:
            try:
                name, value, _ = winreg.EnumValue(key, index)
                ports[value] = name
                index += 1
            except OSError:
                break
        winreg.CloseKey(key)
    except OSError:
        pass
    return ports


def _list_serial_ports_setupapi() -> List[Dict[str, str]]:
    """Windows 下使用 SetupAPI 获取串口信息，获得比注册表更友好的设备描述。"""
    ports_registry = _get_com_ports_registry()
    result: List[Dict[str, str]] = []

    guid_comport = (
        0x86E0D1E0, 0x8089, 0x11D0,
        (0x9C, 0xE4, 0x08, 0x00, 0x3E, 0x30, 0x1F, 0x73)
    )
    DIGCF_PRESENT = 0x00000002
    DIGCF_DEVICEINTERFACE = 0x00000010
    SPDRP_DEVICEDESC = 0x00000000
    SPDRP_HARDWAREID = 0x00000001
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    try:
        setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
    except OSError:
        for port_name in sorted(ports_registry.keys()):
            result.append({"port": port_name, "description": "", "hwid": ""})
        return result

    class SP_DEVINFO_DATA(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_uint32),
            ("ClassGuid", ctypes.c_ubyte * 16),
            ("DevInst", ctypes.c_uint32),
            ("Reserved", ctypes.c_void_p),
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
            result.append({"port": port_name, "description": "", "hwid": ""})
        return result

    dev_data = SP_DEVINFO_DATA()
    dev_data.cbSize = ctypes.sizeof(SP_DEVINFO_DATA)
    member_idx = 0
    while setupapi.SetupDiEnumDeviceInfo(dev_info, member_idx, ctypes.byref(dev_data)):
        member_idx += 1
        desc = ""
        hw_id = ""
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

        port_name = ""
        for pname in ports_registry:
            if pname in desc or pname in hw_id:
                port_name = pname
                break
        result.append({"port": port_name, "description": desc, "hwid": hw_id})

    setupapi.SetupDiDestroyDeviceInfoList(dev_info)

    unmatched = [p for p in sorted(ports_registry.keys())]
    for entry in result:
        if entry["port"] and entry["port"] in unmatched:
            unmatched.remove(entry["port"])
    for entry in result:
        if not entry["port"] and unmatched:
            entry["port"] = unmatched.pop(0)
    for pname in unmatched:
        result.append({"port": pname, "description": ports_registry.get(pname, ""), "hwid": ""})

    result.sort(key=lambda x: _port_sort_key(x.get("port", "")))
    return result


class _DCB(ctypes.Structure):
    _fields_ = [
        ("DCBlength", wintypes.DWORD),
        ("BaudRate", wintypes.DWORD),
        ("Flags", wintypes.DWORD),
        ("wReserved", wintypes.WORD),
        ("XonLim", wintypes.WORD),
        ("XoffLim", wintypes.WORD),
        ("ByteSize", wintypes.BYTE),
        ("Parity", wintypes.BYTE),
        ("StopBits", wintypes.BYTE),
        ("XonChar", ctypes.c_char),
        ("XoffChar", ctypes.c_char),
        ("ErrorChar", ctypes.c_char),
        ("EofChar", ctypes.c_char),
        ("EvtChar", ctypes.c_char),
        ("wReserved1", wintypes.WORD),
    ]


class _COMMTIMEOUTS(ctypes.Structure):
    _fields_ = [
        ("ReadIntervalTimeout", wintypes.DWORD),
        ("ReadTotalTimeoutMultiplier", wintypes.DWORD),
        ("ReadTotalTimeoutConstant", wintypes.DWORD),
        ("WriteTotalTimeoutMultiplier", wintypes.DWORD),
        ("WriteTotalTimeoutConstant", wintypes.DWORD),
    ]


class _WinSerialConnection:
    def __init__(self, port: str, baudrate: int):
        self.port = port
        self.baudrate = baudrate
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel32.CreateFileW.restype = wintypes.HANDLE
        self._kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        self._kernel32.GetCommState.argtypes = [wintypes.HANDLE, ctypes.POINTER(_DCB)]
        self._kernel32.SetCommState.argtypes = [wintypes.HANDLE, ctypes.POINTER(_DCB)]
        self._kernel32.SetCommTimeouts.argtypes = [wintypes.HANDLE, ctypes.POINTER(_COMMTIMEOUTS)]
        self._kernel32.PurgeComm.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self._kernel32.WriteFile.argtypes = [
            wintypes.HANDLE,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            wintypes.LPVOID,
        ]
        self._handle = None
        self._open()

    def _open(self) -> None:
        port_path = self.port if self.port.startswith("\\\\.\\") else f"\\\\.\\{self.port}"
        handle = self._kernel32.CreateFileW(port_path, 0xC0000000, 0, None, 3, 0x80, None)
        invalid_handle = ctypes.c_void_p(-1).value
        if handle == invalid_handle or handle is None:
            raise OSError(f"无法打开串口 {self.port}: error {ctypes.get_last_error()}")

        dcb = _DCB()
        dcb.DCBlength = ctypes.sizeof(_DCB)
        if not self._kernel32.GetCommState(handle, ctypes.byref(dcb)):
            err = ctypes.get_last_error()
            self._kernel32.CloseHandle(handle)
            raise OSError(f"读取串口状态失败: error {err}")

        dcb.BaudRate = self.baudrate
        dcb.ByteSize = 8
        dcb.Parity = 0
        dcb.StopBits = 0
        dcb.Flags = 0x00000001
        if not self._kernel32.SetCommState(handle, ctypes.byref(dcb)):
            err = ctypes.get_last_error()
            self._kernel32.CloseHandle(handle)
            raise OSError(f"设置串口状态失败: error {err}")

        timeouts = _COMMTIMEOUTS(
            ReadIntervalTimeout=0xFFFFFFFF,
            ReadTotalTimeoutMultiplier=0,
            ReadTotalTimeoutConstant=0,
            WriteTotalTimeoutMultiplier=0,
            WriteTotalTimeoutConstant=2000,
        )
        self._kernel32.SetCommTimeouts(handle, ctypes.byref(timeouts))
        self._kernel32.PurgeComm(handle, 0x0004 | 0x0008)
        self._handle = handle

    @property
    def is_open(self) -> bool:
        return self._handle is not None

    def write(self, data: bytes) -> None:
        if self._handle is None:
            raise OSError("串口未打开")
        written = wintypes.DWORD()
        buf = ctypes.create_string_buffer(data, len(data))
        if not self._kernel32.WriteFile(self._handle, buf, len(data), ctypes.byref(written), None):
            raise OSError(f"串口写入失败: error {ctypes.get_last_error()}")
        if written.value != len(data):
            raise OSError(f"串口写入不完整: {written.value}/{len(data)}")

    def close(self) -> None:
        if self._handle is not None:
            try:
                self._kernel32.PurgeComm(self._handle, 0x0004 | 0x0008)
                self._kernel32.CloseHandle(self._handle)
            finally:
                self._handle = None


class CH9392SerialManager:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._connection = None
            cls._instance._port = ""
            cls._instance._baudrate = 0
        return cls._instance

    def send_key(self, port: str, key: str, action: str, duration_ms: int = 0,
                 config_path: str = "", baudrate: int = 0) -> bool:
        config = self._load_config(config_path)
        baudrate = int(baudrate or config.get("baudrate", 9600))
        if not self._ensure_open(port, baudrate):
            return False

        key_def = self._get_key_definition(config, key)
        if not key_def:
            raise ValueError(f"CH9392指令表中未找到按键: {key}")

        action = action or "press"
        if action == "down":
            self._write(self._packet_for_key(key_def))
        elif action == "up":
            self._write(self._release_packet(config))
        else:
            self._write(self._packet_for_key(key_def))
            delay = max(0, int(duration_ms or config.get("press_duration_ms", 50))) / 1000.0
            if delay:
                time.sleep(delay)
            self._write(self._release_packet(config))
        return True

    def _ensure_open(self, port: str, baudrate: int) -> bool:
        if not port:
            return False
        if self._connection and self._connection.is_open and self._port == port and self._baudrate == baudrate:
            return True
        self.close()
        try:
            self._connection = _WinSerialConnection(port, baudrate)
            self._port = port
            self._baudrate = baudrate
            return True
        except Exception:
            self._connection = None
            self._port = ""
            self._baudrate = 0
            return False

    def _write(self, data: bytes) -> None:
        if not self._connection or not self._connection.is_open:
            raise OSError("串口未打开")
        self._connection.write(data)

    def close(self) -> None:
        if self._connection:
            try:
                self._connection.close()
            except Exception:
                pass
        self._connection = None
        self._port = ""
        self._baudrate = 0

    def _load_config(self, config_path: str = "") -> Dict[str, Any]:
        path = config_path or DEFAULT_CONFIG_PATH
        if path.startswith("./"):
            path = os.path.normpath(os.path.join(os.getcwd(), path[2:]))
        if not os.path.exists(path):
            path = DEFAULT_CONFIG_PATH
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)

    def _get_key_definition(self, config: Dict[str, Any], key: str) -> Optional[Dict[str, int]]:
        keys = config.get("keys", {})
        normalized = self._normalize_key(key)
        key_def = keys.get(normalized) or keys.get(key)
        if not key_def:
            return None
        return {
            "modifier": int(key_def.get("modifier", 0)),
            "hid": int(key_def.get("hid", 0)),
        }

    def _packet_for_key(self, key_def: Dict[str, int]) -> bytes:
        payload = bytes([key_def["modifier"], 0, key_def["hid"], 0, 0, 0, 0, 0])
        return self._make_packet(0x02, payload)

    def _release_packet(self, config: Dict[str, Any]) -> bytes:
        release_hex = config.get("release")
        if release_hex:
            return bytes.fromhex(str(release_hex).replace(" ", ""))
        return self._make_packet(0x02, bytes(8))

    @staticmethod
    def _make_packet(command: int, payload: bytes) -> bytes:
        header = bytes([0x57, 0xAB, 0x00, command, len(payload)])
        frame = header + payload
        checksum = sum(frame) & 0xFF
        return frame + bytes([checksum])

    @staticmethod
    def _normalize_key(key: str) -> str:
        aliases = {
            "esc": "escape",
            "return": "enter",
            "page_up": "pageup",
            "page_down": "pagedown",
            "ctrl_l": "ctrlleft",
            "ctrl_r": "ctrlright",
            "shift_l": "shiftleft",
            "shift_r": "shiftright",
            "alt_l": "altleft",
            "alt_r": "altright",
            "left_arrow": "left",
            "right_arrow": "right",
            "up_arrow": "up",
            "down_arrow": "down",
        }
        normalized = str(key or "").strip().lower()
        return aliases.get(normalized, normalized)

