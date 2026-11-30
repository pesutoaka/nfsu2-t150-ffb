"""Thrustmaster T150.

The Python half of this wheel's profile; its browser half is the
``thrustmaster-t150`` entry in ``PROFILES`` at the top of ``bridge.js``. That
half decodes the wheel's HID reports, this half drives the motor, so both must
describe the same model.
"""

from __future__ import annotations

from .profile import WheelProfile

T150 = WheelProfile(
    key="thrustmaster-t150",
    display_name="Thrustmaster T150",
    # The T150 driver family also covers the T300/T500. They are accepted
    # deliberately: they speak the same constant-force HID protocol, so they
    # get force feedback via the generic path instead of the "unknown wheel"
    # fallback. Move a model to its own profile once its reports are known.
    product_name_hints=("t150", "thrustmaster"),
    max_force=10_000,
    self_test_force=4_500,
)
