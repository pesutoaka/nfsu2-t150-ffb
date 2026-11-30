"""The hardware layer: everything that talks to a wheel.

``winapi`` and ``directinput`` are model-independent plumbing. ``profile``,
``thrustmaster`` and ``registry`` are the per-model data and the rule for
picking which attached device to drive. Only ``thrustmaster.py`` names a
specific wheel; a new model gets its own module there.
"""

from .directinput import DirectInputForceFeedbackWheel
from .profile import DEFAULT_PROFILE, WheelProfile
from .registry import PROFILES, choose, resolve
from .winapi import DirectInputError

__all__ = [
    "DEFAULT_PROFILE",
    "DirectInputError",
    "DirectInputForceFeedbackWheel",
    "PROFILES",
    "WheelProfile",
    "choose",
    "resolve",
]
