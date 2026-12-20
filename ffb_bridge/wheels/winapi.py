"""ctypes bindings for the slice of Win32 and DirectInput8 this project uses.

Only marshalling lives here: structures, GUIDs, vtable lookup and the hidden
message window. Wheel behaviour belongs in :mod:`ffb_bridge.wheels.directinput`.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes


DIRECTINPUT_VERSION = 0x0800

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

DIGAIN_FULL = 10_000
DITRIGGER_NONE = 0xFFFFFFFF
FORCE_DIRECTION = 1

WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

# COM vtable slots. IUnknown occupies 0-2, the rest are per-interface.
VTBL_RELEASE = 2
VTBL_ENUM_DEVICES = 4
VTBL_CREATE_DEVICE = 3
VTBL_ACQUIRE = 7
VTBL_UNACQUIRE = 8
VTBL_SET_DATA_FORMAT = 11
VTBL_SET_COOP_LEVEL = 13
VTBL_CREATE_EFFECT = 18
VTBL_EFFECT_SET_PARAMETERS = 6
VTBL_EFFECT_START = 7
VTBL_EFFECT_STOP = 8


class DirectInputError(RuntimeError):
    """A DirectInput/COM call failed, or no usable wheel is attached."""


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


class DIPERIODIC(ctypes.Structure):
    _fields_ = [
        ("dwMagnitude", wintypes.DWORD),
        ("lOffset", wintypes.LONG),
        ("dwPhase", wintypes.DWORD),
        ("dwPeriod", wintypes.DWORD),
    ]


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


def make_guid(data1: int, data2: int, data3: int, tail) -> GUID:
    """Build a Windows GUID from its five textual parts."""
    return GUID(data1, data2, data3, (ctypes.c_ubyte * 8)(*tail))


# Module-level GUIDs stay alive for the whole process, so pointers into them
# never dangle while a device or effect holds on to one.
GUID_IDirectInput8W = make_guid(
    0xBF798031, 0x483A, 0x4DA2, (0xAA, 0x99, 0x5D, 0x64, 0xED, 0x36, 0x97, 0x00)
)
GUID_ConstantForce = make_guid(
    0x13541C20, 0x8E33, 0x11D0, (0x9A, 0xD0, 0x00, 0xA0, 0xC9, 0xA0, 0x6E, 0x35)
)
GUID_Square = make_guid(
    0x13541C22, 0x8E33, 0x11D0, (0x9A, 0xD0, 0x00, 0xA0, 0xC9, 0xA0, 0x6E, 0x35)
)
GUID_Sine = make_guid(
    0x13541C23, 0x8E33, 0x11D0, (0x9A, 0xD0, 0x00, 0xA0, 0xC9, 0xA0, 0x6E, 0x35)
)
GUID_Triangle = make_guid(
    0x13541C24, 0x8E33, 0x11D0, (0x9A, 0xD0, 0x00, 0xA0, 0xC9, 0xA0, 0x6E, 0x35)
)
GUID_SawtoothUp = make_guid(
    0x13541C25, 0x8E33, 0x11D0, (0x9A, 0xD0, 0x00, 0xA0, 0xC9, 0xA0, 0x6E, 0x35)
)
GUID_SawtoothDown = make_guid(
    0x13541C26, 0x8E33, 0x11D0, (0x9A, 0xD0, 0x00, 0xA0, 0xC9, 0xA0, 0x6E, 0x35)
)
GUID_XAxis = make_guid(
    0xA36D02E0, 0xC9F3, 0x11CF, (0xBF, 0xC7, 0x44, 0x45, 0x53, 0x54, 0x00, 0x00)
)


def check_hresult(hr: int, operation: str) -> int:
    """Raise :class:`DirectInputError` for a failing HRESULT, else pass it through."""
    if hr < 0:
        raise DirectInputError(f"{operation} failed: 0x{hr & 0xFFFFFFFF:08x}")
    return hr


def vtable_method(pointer, slot: int, restype, *argtypes):
    """Bind one raw COM vtable slot to a callable that takes ``this`` first."""
    vtable = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    prototype = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return prototype(vtable[slot])


def _signature(function, argtypes, restype=ctypes.c_int):
    function.argtypes = argtypes
    function.restype = restype
    return function


class HiddenWindow:
    """Invisible, non-activating window.

    DirectInput needs a window handle for background cooperative level, and it
    needs the owning thread to dispatch messages so effect updates take effect.
    """

    def __init__(self):
        self.user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        _signature(kernel32.GetModuleHandleW, [wintypes.LPCWSTR], wintypes.HMODULE)
        _signature(
            self.user32.CreateWindowExW,
            [
                wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
            ],
            wintypes.HWND,
        )
        _signature(
            self.user32.PeekMessageW,
            [
                ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                wintypes.UINT, wintypes.UINT, wintypes.UINT,
            ],
            wintypes.BOOL,
        )
        _signature(self.user32.TranslateMessage, [ctypes.POINTER(wintypes.MSG)], wintypes.BOOL)
        _signature(self.user32.DispatchMessageW, [ctypes.POINTER(wintypes.MSG)])

        self._message = wintypes.MSG()
        self.module_handle = kernel32.GetModuleHandleW(None)
        self.hwnd = self.user32.CreateWindowExW(
            WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            "STATIC",
            "FFBBridge",
            WS_POPUP | WS_VISIBLE,
            0, 0, 1, 1,
            None, None, self.module_handle, None,
        )
        if not self.hwnd:
            raise DirectInputError("CreateWindowExW failed")

    def pump(self) -> None:
        """Dispatch every pending window message; effect updates need this."""
        message = ctypes.byref(self._message)
        while self.user32.PeekMessageW(message, None, 0, 0, PM_REMOVE):
            self.user32.TranslateMessage(message)
            self.user32.DispatchMessageW(message)


def create_direct_input8(module_handle) -> ctypes.c_void_p:
    """Create the process-wide ``IDirectInput8W`` instance."""
    dinput8 = ctypes.windll.dinput8
    _signature(
        dinput8.DirectInput8Create,
        [
            wintypes.HINSTANCE, wintypes.DWORD, ctypes.POINTER(GUID),
            ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p,
        ],
        ctypes.c_long,
    )

    instance = ctypes.c_void_p()
    check_hresult(
        dinput8.DirectInput8Create(
            module_handle,
            DIRECTINPUT_VERSION,
            ctypes.byref(GUID_IDirectInput8W),
            ctypes.byref(instance),
            None,
        ),
        "DirectInput8Create",
    )
    return instance
