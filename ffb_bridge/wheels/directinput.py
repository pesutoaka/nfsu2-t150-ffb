"""A wheel driven through one DirectInput8 constant-force effect.

Model-independent: the model supplies data (:mod:`.profile`), the choice of
device comes from :mod:`.registry`, and the in-page shim decodes the model's
HID reports. Every DirectInput call -- enumeration, data format, cooperative
level, effect parameters -- stays inside this module.
"""

from __future__ import annotations

import atexit
import ctypes
import time
from ctypes import wintypes

from . import registry
from .profile import WheelProfile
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

DATA_SIZE = 16
SELF_TEST_PAUSE = 0.25


class DirectInputForceFeedbackWheel:
    """One attached wheel and its live constant-force effect.

    ``set_force`` is the whole public surface used by the actuator loop; the
    only model-specific values it reads arrive through :attr:`profile`.
    """

    def __init__(self, profile: WheelProfile = None):
        self._profile = profile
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

    @property
    def profile(self) -> WheelProfile:
        """Model data in use; resolved from the attached device during open."""
        return self._profile

    def set_force(self, magnitude: int) -> int:
        """Apply a signed force in this wheel's DirectInput units."""
        limit = self._profile.max_force
        self._constant_force.lMagnitude = max(-limit, min(limit, int(magnitude)))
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
        """Enumerate force-feedback devices, pick one and resolve its profile."""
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

        product_name, guid = registry.choose(found)
        if self._profile is None:
            self._profile = registry.resolve(product_name)
        print(f"[DirectInput] Driving {product_name} as '{self._profile.key}'")
        return guid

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
        force = self._profile.self_test_force
        if not force:
            return
        print(f"[DirectInput] {self._profile.display_name} ready! Testing right/left pulse...")
        self.set_force(force)
        time.sleep(SELF_TEST_PAUSE)
        self.set_force(-force)
        time.sleep(SELF_TEST_PAUSE)
        self.set_force(0)
