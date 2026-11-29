import atexit
import ctypes
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import struct
import threading
import time

DIRECTINPUT_VERSION = 0x0800
GUID_IDirectInput8W = struct.pack(
    "<IHH8B", 0xBF798031, 0x483A, 0x4DA2, 0xAA, 0x99, 0x5D, 0x64, 0xED, 0x36, 0x97, 0x00
)
GUID_ConstantForce = struct.pack(
    "<IHH8B", 0x13541C20, 0x8E33, 0x11D0, 0x9A, 0xD0, 0x00, 0xA0, 0xC9, 0xA0, 0x6E, 0x35
)
GUID_XAxis = struct.pack(
    "<IHH8B", 0xA36D02E0, 0xC9F3, 0x11CF, 0xBF, 0xC7, 0x44, 0x45, 0x53, 0x54, 0x00, 0x00
)

DI8DEVCLASS_GAMECTRL = 4
DIEDFL_ATTACHEDONLY = 0x00000001
DIEDFL_FORCEFEEDBACK = 0x00000100
DISCL_EXCLUSIVE = 0x00000001
DISCL_BACKGROUND = 0x00000008

DIDF_ABSAXIS = 0x00000001
DIDFT_AXIS = 0x00000003
DIDFT_ANYINSTANCE = 0x00FFFF00

DIEFF_CARTESIAN = 0x00000010
DIEFF_OBJECTOFFSETS = 0x00000002
DIEP_DIRECTION = 0x00000040
DIEP_TYPESPECIFICPARAMS = 0x00000100
DIEP_START = 0x20000000
INFINITE = 0xFFFFFFFF
PM_REMOVE = 0x0001
WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class DIDEVICEINSTANCEW(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("guidInstance", GUID),
        ("guidProduct", GUID),
        ("dwDevType", wintypes.DWORD),
        ("tszInstanceName", wintypes.WCHAR * 260),
        ("tszProductName", wintypes.WCHAR * 260),
        ("guidFFDriver", GUID),
        ("wUsagePage", wintypes.WORD),
        ("wUsage", wintypes.WORD),
    ]


class DIOBJECTDATAFORMAT(ctypes.Structure):
    _fields_ = [
        ("pguid", ctypes.POINTER(GUID)),
        ("dwOfs", wintypes.DWORD),
        ("dwType", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
    ]


class DIDATAFORMAT(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("dwObjSize", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("dwDataSize", wintypes.DWORD),
        ("dwNumObjs", wintypes.DWORD),
        ("rgodf", ctypes.POINTER(DIOBJECTDATAFORMAT)),
    ]


class DICONSTANTFORCE(ctypes.Structure):
    _fields_ = [("lMagnitude", wintypes.LONG)]


class DIEFFECT(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("dwDuration", wintypes.DWORD),
        ("dwSamplePeriod", wintypes.DWORD),
        ("dwGain", wintypes.DWORD),
        ("dwTriggerButton", wintypes.DWORD),
        ("dwTriggerRepeatInterval", wintypes.DWORD),
        ("cAxes", wintypes.DWORD),
        ("rgdwAxes", ctypes.POINTER(wintypes.DWORD)),
        ("rglDirection", ctypes.POINTER(wintypes.LONG)),
        ("lpEnvelope", ctypes.c_void_p),
        ("cbTypeSpecificParams", wintypes.DWORD),
        ("lpvTypeSpecificParams", ctypes.c_void_p),
        ("dwStartDelay", wintypes.DWORD),
    ]


def get_vtable_func(ptr, index, restype, *argtypes):
    vtable = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return proto(vtable[index])

class T150DirectInput:
    def __init__(self):
        self.dinput = ctypes.c_void_p()
        self.device = ctypes.c_void_p()
        self.effect = ctypes.c_void_p()
        self.cf = DICONSTANTFORCE(0)
        self.axes = (wintypes.DWORD * 1)(0)
        self.dirs = (wintypes.LONG * 1)(1)
        self.eff = DIEFFECT()
        self._init_dinput()
        atexit.register(self.cleanup)

    def _init_dinput(self):
        dinput8 = ctypes.windll.dinput8
        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32

        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        user32.CreateWindowExW.argtypes = [
            wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
        ]
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.PeekMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG), wintypes.HWND,
            wintypes.UINT, wintypes.UINT, wintypes.UINT
        ]
        user32.PeekMessageW.restype = wintypes.BOOL
        user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
        user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
        dinput8.DirectInput8Create.argtypes = [
            wintypes.HINSTANCE, wintypes.DWORD, ctypes.POINTER(GUID),
            ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p,
        ]
        dinput8.DirectInput8Create.restype = ctypes.c_long

        self.user32 = user32
        self.msg = wintypes.MSG()
        hinst = kernel32.GetModuleHandleW(None)
        self.hwnd = user32.CreateWindowExW(
            WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            "STATIC", "T150FFBBridge",
            WS_POPUP | WS_VISIBLE,
            0, 0, 1, 1,
            None, None, hinst, None
        )

        guid_di8 = GUID.from_buffer_copy(GUID_IDirectInput8W)
        hr = dinput8.DirectInput8Create(
            hinst, DIRECTINPUT_VERSION, ctypes.byref(guid_di8),
            ctypes.byref(self.dinput), None
        )
        if hr != 0:
            raise RuntimeError(f"DirectInput8Create failed: 0x{hr & 0xFFFFFFFF:08x}")

        found_guid = None
        ENUM_CB = ctypes.WINFUNCTYPE(wintypes.BOOL, ctypes.POINTER(DIDEVICEINSTANCEW), ctypes.c_void_p)

        def enum_devices_cb(inst_ptr, _):
            nonlocal found_guid
            inst = inst_ptr.contents
            print(f"[DirectInput] Found FFB wheel: {inst.tszProductName}")
            if "T150" in inst.tszProductName or "Thrustmaster" in inst.tszProductName or found_guid is None:
                found_guid = GUID.from_buffer_copy(inst.guidInstance)
            return True

        enum_devices = get_vtable_func(
            self.dinput, 4, ctypes.c_long,
            wintypes.DWORD, ENUM_CB, ctypes.c_void_p, wintypes.DWORD
        )
        enum_devices(
            self.dinput, DI8DEVCLASS_GAMECTRL, ENUM_CB(enum_devices_cb), None,
            DIEDFL_ATTACHEDONLY | DIEDFL_FORCEFEEDBACK
        )
        if not found_guid:
            raise RuntimeError("No Force Feedback wheel found in DirectInput!")

        create_device = get_vtable_func(
            self.dinput, 3, ctypes.c_long,
            ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p
        )
        hr = create_device(self.dinput, ctypes.byref(found_guid), ctypes.byref(self.device), None)
        if hr != 0:
            raise RuntimeError(f"CreateDevice failed: 0x{hr & 0xFFFFFFFF:08x}")

        self.guid_x = GUID.from_buffer_copy(GUID_XAxis)
        self.obj_fmt = (DIOBJECTDATAFORMAT * 1)(
            DIOBJECTDATAFORMAT(ctypes.pointer(self.guid_x), 0, DIDFT_AXIS | DIDFT_ANYINSTANCE, 0)
        )
        self.data_fmt = DIDATAFORMAT(
            dwSize=ctypes.sizeof(DIDATAFORMAT),
            dwObjSize=ctypes.sizeof(DIOBJECTDATAFORMAT),
            dwFlags=DIDF_ABSAXIS,
            dwDataSize=16,
            dwNumObjs=1,
            rgodf=self.obj_fmt,
        )
        set_data_format = get_vtable_func(self.device, 11, ctypes.c_long, ctypes.POINTER(DIDATAFORMAT))
        hr = set_data_format(self.device, ctypes.byref(self.data_fmt))
        if hr != 0:
            raise RuntimeError(f"SetDataFormat failed: 0x{hr & 0xFFFFFFFF:08x}")

        set_coop = get_vtable_func(self.device, 13, ctypes.c_long, wintypes.HWND, wintypes.DWORD)
        hr = set_coop(self.device, self.hwnd, DISCL_EXCLUSIVE | DISCL_BACKGROUND)
        if hr != 0:
            raise RuntimeError(f"SetCooperativeLevel failed: 0x{hr & 0xFFFFFFFF:08x}")

        self.acquire_fn = get_vtable_func(self.device, 7, ctypes.c_long)
        self.unacquire_fn = get_vtable_func(self.device, 8, ctypes.c_long)
        hr = self.acquire_fn(self.device)
        if hr < 0:
            raise RuntimeError(f"Acquire failed: 0x{hr & 0xFFFFFFFF:08x}")

        self.eff.dwSize = ctypes.sizeof(DIEFFECT)
        self.eff.dwFlags = DIEFF_CARTESIAN | DIEFF_OBJECTOFFSETS
        self.eff.dwDuration = INFINITE
        self.eff.dwGain = 10000
        self.eff.dwTriggerButton = 0xFFFFFFFF
        self.eff.cAxes = 1
        self.eff.rgdwAxes = self.axes
        self.eff.rglDirection = self.dirs
        self.eff.cbTypeSpecificParams = ctypes.sizeof(DICONSTANTFORCE)
        self.eff.lpvTypeSpecificParams = ctypes.cast(ctypes.byref(self.cf), ctypes.c_void_p)

        guid_cf = GUID.from_buffer_copy(GUID_ConstantForce)
        create_effect = get_vtable_func(
            self.device, 18, ctypes.c_long,
            ctypes.POINTER(GUID), ctypes.POINTER(DIEFFECT),
            ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p
        )
        hr = create_effect(
            self.device, ctypes.byref(guid_cf), ctypes.byref(self.eff),
            ctypes.byref(self.effect), None
        )
        if hr != 0:
            raise RuntimeError(f"CreateEffect failed: 0x{hr & 0xFFFFFFFF:08x}")

        self.set_params = get_vtable_func(
            self.effect, 6, ctypes.c_long, ctypes.POINTER(DIEFFECT), wintypes.DWORD
        )
        self.start_effect = get_vtable_func(
            self.effect, 7, ctypes.c_long, wintypes.DWORD, wintypes.DWORD
        )
        self.stop_effect = get_vtable_func(self.effect, 8, ctypes.c_long)
        self.release_effect = get_vtable_func(self.effect, 2, wintypes.ULONG)
        self.release_device = get_vtable_func(self.device, 2, wintypes.ULONG)
        self.release_dinput = get_vtable_func(self.dinput, 2, wintypes.ULONG)

        self.start_effect(self.effect, 1, 0)
        print("[DirectInput] Actuator ready! Testing right/left pulse...")

        self.set_force(4500)
        time.sleep(0.25)
        self.set_force(-4500)
        time.sleep(0.25)
        self.set_force(0)

    def pump_messages(self):
        while self.user32.PeekMessageW(ctypes.byref(self.msg), None, 0, 0, PM_REMOVE):
            self.user32.TranslateMessage(ctypes.byref(self.msg))
            self.user32.DispatchMessageW(ctypes.byref(self.msg))

    def set_force(self, magnitude: int) -> int:
        mag = max(-10000, min(10000, int(magnitude)))
        self.cf.lMagnitude = mag
        flags = DIEP_TYPESPECIFICPARAMS | DIEP_DIRECTION | DIEP_START
        hr = self.set_params(self.effect, ctypes.byref(self.eff), flags)
        if hr < 0:
            self.acquire_fn(self.device)
            hr = self.set_params(self.effect, ctypes.byref(self.eff), flags)
        return hr

    def cleanup(self):
        try:
            if self.effect:
                self.stop_effect(self.effect)
                self.release_effect(self.effect)
                self.effect = ctypes.c_void_p()
            if self.device:
                self.unacquire_fn(self.device)
                self.release_device(self.device)
                self.device = ctypes.c_void_p()
            if self.dinput:
                self.release_dinput(self.dinput)
                self.dinput = ctypes.c_void_p()
        except Exception:
            pass

state_lock = threading.Lock()
latest_mag = 0
last_nonzero_mag = 0
last_nonzero_ts = 0.0
chrome_seen = False


class FFBHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send_cors_headers(self, code=200):
        self.send_response(code)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"OK")

    def do_OPTIONS(self):
        self._send_cors_headers(204)

    def do_GET(self):
        self._send_cors_headers(200)

    def do_POST(self):
        global latest_mag, last_nonzero_mag, last_nonzero_ts, chrome_seen
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(body.decode("utf-8"))
            cmd = data.get("cmd", "")
            mag = int(data.get("mag", 0)) if cmd == "force" else 0
            now = time.monotonic()

            with state_lock:
                if not chrome_seen:
                    chrome_seen = True
                    print("[Bridge] Chrome connected!")
                if mag != 0:
                    last_nonzero_mag = mag
                    last_nonzero_ts = now
                latest_mag = mag
        except Exception:
            pass

        self._send_cors_headers(200)

    def log_message(self, format, *args):
        return


def main():
    t150 = T150DirectInput()
    server = ThreadingHTTPServer(("0.0.0.0", 8765), FFBHandler)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    print("[Bridge] Listening on http://0.0.0.0:8765 ...")

    applied_mag = None
    last_keepalive = 0.0

    try:
        while True:
            t150.pump_messages()
            now = time.monotonic()

            with state_lock:
                target = latest_mag
                if target == 0 and (now - last_nonzero_ts) < 0.035:
                    target = last_nonzero_mag

            if target != applied_mag or (target != 0 and (now - last_keepalive) > 0.15):
                applied_mag = target
                last_keepalive = now
                t150.set_force(applied_mag)

            time.sleep(0.016)
    except KeyboardInterrupt:
        print("\n[Bridge] Stopping...")
    finally:
        t150.cleanup()
        server.shutdown()


if __name__ == "__main__":
    main()
