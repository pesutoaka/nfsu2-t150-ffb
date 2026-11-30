"""Which wheels this bridge knows, and which attached device to drive."""

from __future__ import annotations

from .profile import DEFAULT_PROFILE, WheelProfile
from .thrustmaster import T150

# Ordered by preference: earlier profiles win when several devices are attached.
PROFILES: tuple[WheelProfile, ...] = (T150,)


def resolve(product_name: str) -> WheelProfile:
    """Profile describing the device DirectInput named, else the generic one."""
    for profile in PROFILES:
        if profile.matches(product_name):
            return profile
    return DEFAULT_PROFILE


def choose(wheels):
    """Pick one wheel from ``[(product_name, guid), ...]``.

    A device matching a known profile wins, earliest profile first; otherwise
    the first device found is used so unknown wheels still get force feedback.
    """
    for profile in PROFILES:
        for product_name, guid in wheels:
            if profile.matches(product_name):
                return product_name, guid
    return wheels[0]
