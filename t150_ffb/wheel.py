"""The T150's motor, driven through a single DirectInput8 constant-force effect."""

from __future__ import annotations

import atexit
import ctypes
from ctypes import wintypes
import time

from . import config
from .winapi import (
    DIDATAFORMAT,
    DICONSTANTFORCE,
    DIEFFECT,
    DIOBJECTDATAFORMAT,
    DIDEVICEINSTANCEW,
    DIEDFL_ATTACHEDONLY,
    DIEDFL_FORCEFEEDBACK,
    DIEFF_CARTESIAN,
    DIEFF_OBJECTOFFSETS,
    DIEP_DIRECTION,
    DIEP_START,
    DIEP_TYPESPECIFICPARAMS,
    DIGAIN_FULL,
    DITRIGGER_NONE,
    DI8DEVCLASS_GAMECTRL,
    DIDFT_ANYINSTANCE,
    DIDFT_AXIS,
    DIDF_ABSAXIS,
    DISCL_BACKGROUND,
    DISCL_EXCLUSIVE,
    DirectInputError,
    FORCE_DIRECTION,
    GUID,
    GUID_ConstantForce,
    GUID_XAxis,
    HiddenWindow,
    INFINITE,
    VTBL_ACQUIRE,
    VTBL_CREATE_DEVICE,
    VTBL_CREATE_EFFECT,
    VTBL_EFFECT_SET_PARAMETERS,
    VTBL_EFFECT_START,
    VTBL_EFFECT_STOP,
    VTBL_ENUM_DEVICES,
    VTBL_RELEASE,
    VTBL_SET_COOP_LEVEL,
    VTBL_SET_DATA_FORMAT,
    VTBL_UNACQUIRE,
    check_hresult,
    create_direct_input8,
    vtable_method,
)

PREFERRED_PRODUCT_NAMES = ("T150", "Thrustmaster")
DATA_SIZE = 16


class ForceFeedbackWheel:
    """One attached force-feedback wheel and its live constant-force effect.

    ``set_force`` is the whole public surface used by the actuator loop; every
    DirectInput detail (enumeration, data format, cooperative level, effect
    parameters) stays inside this class.
    """

    def __init__(self):
        self._window = HiddenWindow()
        self._dinput = ctypes.c_void_p()
        self._device = ctypes.c_void_p()
        self._effect = ctypes.c_void_p()
        self._data_format = None
        self._constant_force = DICONSTANTFORCE(0)
        self._axes = (wintypes.DWORD * 1)(0)
        self._direction = (wintypes.LONG * 1)(FORCE_DIRECTION)
        self._effect_params = DIEFFECT()

        self._open()
        atexit.register(self.close)

    # -- public surface ---------------------------------------------------

    def set_force(self, magnitude: int) -> int:
        """Apply a signed force in DirectInput units (``-10000..10000``)."""
        self._constant_force.lMagnitude = max(-config.MAX_FORCE, min(config.MAX_FORCE, int(magnitude)))
        flags = DIEP_TYPESPECIFICPARAMS | DIEP_DIRECTION | DIEP_START
        hr = self._set_parameters(self._effect, ctypes.byref(self._effect_params), flags)
        if hr < 0:
            # The wheel drops its exclusive acquire whenever the desktop steals
            # focus; re-acquire once and retry before giving up.
            self._acquire(self._device)
            hr = self._set_parameters(self._effect, ctypes.byref(self._effect_params), flags)
        return hr

    def pump(self) -> None:
        """Dispatch pending window messages so effect updates are applied."""
        self._window.pump()

    def close(self) -> None:
        """Stop the effect and release every COM interface. Safe to call twice."""
        if self._effect:
            self._stop_effect(self._effect)
            self._release_effect(self._effect)
            self._effect = ctypes.c_void_p()
        if self._device:
            self._unacquire(self._device)
            self._release_device(self._device)
            self._device = ctypes.c_void_p()
        if self._dinput:
            self._release_direct_input(self._dinput)
            self._dinput = ctypes.c_void_p()

    # -- setup ------------------------------------------------------------

    def _open(self) -> None:
        self._dinput = create_direct_input8(self._window.module_handle)
        self._open_device()
        self._bind_device()
        self._create_effect()
        self._self_test()

    def _open_device(self) -> None:
        guid = self._find_wheel()
        create_device = vtable_method(
            self._dinput, VTBL_CREATE_DEVICE, ctypes.c_long,
            ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p,
        )
        check_hresult(
            create_device(self._dinput, ctypes.byref(guid), ctypes.byref(self._device), None),
            "CreateDevice",
        )

    def _find_wheel(self) -> GUID:
        """Enumerate force-feedback devices and return the preferred one."""
        found = []

        def collect(instance_ptr, _context):
            instance = instance_ptr.contents
            print(f"[DirectInput] Found FFB wheel: {instance.tszProductName}")
            found.append((instance.tszProductName, GUID.from_buffer_copy(instance.guidInstance)))
            return True

        callback_type = ctypes.WINFUNCTYPE(
            wintypes.BOOL, ctypes.POINTER(DIDEVICEINSTANCEW), ctypes.c_void_p
        )
        enum_devices = vtable_method(
            self._dinput, VTBL_ENUM_DEVICES, ctypes.c_long,
            wintypes.DWORD, callback_type, ctypes.c_void_p, wintypes.DWORD,
        )
        enum_devices(
            self._dinput,
            DI8DEVCLASS_GAMECTRL,
            callback_type(collect),
            None,
            DIEDFL_ATTACHEDONLY | DIEDFL_FORCEFEEDBACK,
        )
        if not found:
            raise DirectInputError("No Force Feedback wheel found in DirectInput!")
        return self._preferred(found)

    @staticmethod
    def _preferred(wheels):
        """Prefer Thrustmaster hardware, otherwise take the first wheel found."""
        for product_name, guid in wheels:
            if any(name in product_name for name in PREFERRED_PRODUCT_NAMES):
                return guid
        return wheels[0][1]

    def _bind_device(self) -> None:
        object_format = (DIOBJECTDATAFORMAT * 1)(
            DIOBJECTDATAFORMAT(
                ctypes.pointer(GUID_XAxis), 0, DIDFT_AXIS | DIDFT_ANYINSTANCE, 0
            )
        )
        self._data_format = DIDATAFORMAT(
            dwSize=ctypes.sizeof(DIDATAFORMAT),
            dwObjSize=ctypes.sizeof(DIOBJECTDATAFORMAT),
            dwFlags=DIDF_ABSAXIS,
            dwDataSize=DATA_SIZE,
            dwNumObjs=1,
            rgodf=object_format,
        )
        set_data_format = vtable_method(
            self._device, VTBL_SET_DATA_FORMAT, ctypes.c_long, ctypes.POINTER(DIDATAFORMAT)
        )
        check_hresult(
            set_data_format(self._device, ctypes.byref(self._data_format)), "SetDataFormat"
        )

        set_coop_level = vtable_method(
            self._device, VTBL_SET_COOP_LEVEL, ctypes.c_long, wintypes.HWND, wintypes.DWORD
        )
        check_hresult(
            set_coop_level(self._device, self._window.hwnd, DISCL_EXCLUSIVE | DISCL_BACKGROUND),
            "SetCooperativeLevel",
        )

        self._acquire = vtable_method(self._device, VTBL_ACQUIRE, ctypes.c_long)
        self._unacquire = vtable_method(self._device, VTBL_UNACQUIRE, ctypes.c_long)
        check_hresult(self._acquire(self._device), "Acquire")

    def _create_effect(self) -> None:
        self._effect_params = DIEFFECT(
            dwSize=ctypes.sizeof(DIEFFECT),
            dwFlags=DIEFF_CARTESIAN | DIEFF_OBJECTOFFSETS,
            dwDuration=INFINITE,
            dwGain=DIGAIN_FULL,
            dwTriggerButton=DITRIGGER_NONE,
            cAxes=1,
            rgdwAxes=self._axes,
            rglDirection=self._direction,
            cbTypeSpecificParams=ctypes.sizeof(DICONSTANTFORCE),
            lpvTypeSpecificParams=ctypes.cast(
                ctypes.byref(self._constant_force), ctypes.c_void_p
            ),
        )
        create_effect = vtable_method(
            self._device, VTBL_CREATE_EFFECT, ctypes.c_long,
            ctypes.POINTER(GUID), ctypes.POINTER(DIEFFECT),
            ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p,
        )
        check_hresult(
            create_effect(
                self._device,
                ctypes.byref(GUID_ConstantForce),
                ctypes.byref(self._effect_params),
                ctypes.byref(self._effect),
                None,
            ),
            "CreateEffect",
        )

        self._set_parameters = vtable_method(
            self._effect, VTBL_EFFECT_SET_PARAMETERS, ctypes.c_long,
            ctypes.POINTER(DIEFFECT), wintypes.DWORD,
        )
        self._start_effect = vtable_method(
            self._effect, VTBL_EFFECT_START, ctypes.c_long, wintypes.DWORD, wintypes.DWORD
        )
        self._stop_effect = vtable_method(self._effect, VTBL_EFFECT_STOP, ctypes.c_long)
        self._release_effect = vtable_method(self._effect, VTBL_RELEASE, wintypes.ULONG)
        self._release_device = vtable_method(self._device, VTBL_RELEASE, wintypes.ULONG)
        self._release_direct_input = vtable_method(self._dinput, VTBL_RELEASE, wintypes.ULONG)

        self._start_effect(self._effect, 1, 0)

    def _self_test(self) -> None:
        """Kick right, kick left, settle: proves the actuator is alive."""
        print("[DirectInput] Actuator ready! Testing right/left pulse...")
        self.set_force(config.SELF_TEST_FORCE)
        time.sleep(0.25)
        self.set_force(-config.SELF_TEST_FORCE)
        time.sleep(0.25)
        self.set_force(0)
