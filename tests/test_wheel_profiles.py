"""Wheel model data, device selection and the motor behaviour it drives.

No wheel is attached: the device object is built without its COM interfaces and
only the methods that touch DirectInput are replaced, so the profile-driven
logic runs for real.
"""

import unittest
from unittest import mock

from ffb_bridge import config
from ffb_bridge.wheels import directinput as di
from ffb_bridge.wheels.directinput import DirectInputForceFeedbackWheel
from ffb_bridge.wheels.profile import DEFAULT_PROFILE, WheelProfile
from ffb_bridge.wheels.registry import PROFILES, choose, resolve
from ffb_bridge.wheels.thrustmaster import T150


def bare_wheel(profile):
    """A device with no COM interfaces; only the motor calls are faked."""
    wheel = DirectInputForceFeedbackWheel.__new__(DirectInputForceFeedbackWheel)
    wheel._profile = profile
    wheel._constant_force = di.DICONSTANTFORCE(0)
    wheel._effect_params = di.DIEFFECT()
    wheel._device = None
    wheel._effect = None
    wheel._acquires = 0
    wheel._acquire = lambda _device: setattr(wheel, "_acquires", wheel._acquires + 1)
    return wheel


class ProfileResolutionTest(unittest.TestCase):
    def test_model_name_resolves_to_the_t150_profile(self):
        self.assertIs(resolve("Thrustmaster T150 Racing Wheel"), T150)

    def test_hints_match_case_insensitively(self):
        self.assertIs(resolve("thrustmaster t150"), T150)

    def test_driver_family_resolves_to_a_known_profile(self):
        self.assertIs(resolve("Thrustmaster T300RS"), T150)

    def test_unknown_wheel_falls_back_to_the_generic_profile(self):
        self.assertIs(resolve("Logitech G29"), DEFAULT_PROFILE)

    def test_generic_profile_does_not_kick_on_connect(self):
        self.assertEqual(DEFAULT_PROFILE.self_test_force, 0)

    def test_empty_product_name_does_not_match(self):
        self.assertFalse(T150.matches(""))
        self.assertIs(resolve(None), DEFAULT_PROFILE)


class DeviceSelectionTest(unittest.TestCase):
    def test_known_wheel_wins_over_an_unrelated_device(self):
        pad = ("Generic Gamepad", "guid-pad")
        wheel = ("Thrustmaster T150", "guid-wheel")
        self.assertEqual(choose([pad, wheel]), wheel)

    def test_single_unknown_device_is_driven(self):
        pad = ("Generic Gamepad", "guid-pad")
        self.assertEqual(choose([pad]), pad)

    def test_registry_lists_profiles_in_preference_order(self):
        self.assertIs(PROFILES[0], T150)


class MotorBehaviourTest(unittest.TestCase):
    def test_force_is_clamped_to_the_profile_range(self):
        wheel = bare_wheel(WheelProfile(key="narrow", display_name="Narrow", max_force=250))
        wheel._set_parameters = lambda *args: 0

        wheel.set_force(9_999)
        self.assertEqual(wheel._constant_force.lMagnitude, 250)
        wheel.set_force(-9_999)
        self.assertEqual(wheel._constant_force.lMagnitude, -250)

    def test_failed_update_reacquires_and_retries_once(self):
        wheel = bare_wheel(WheelProfile(key="retry", display_name="Retry"))
        results = [-1, 0]
        wheel._set_parameters = lambda *args: results.pop(0)

        wheel.set_force(100)

        self.assertEqual(wheel._acquires, 1)
        self.assertEqual(wheel._constant_force.lMagnitude, 100)

    def test_self_test_is_skipped_when_the_profile_disables_it(self):
        wheel = bare_wheel(WheelProfile(key="quiet", display_name="Quiet"))
        applied = []
        wheel.set_force = applied.append

        with mock.patch.object(di.time, "sleep"):
            wheel._self_test()

        self.assertEqual(applied, [])
        self.assertEqual(wheel._profile.self_test_force, 0)

    def test_self_test_kicks_with_the_profile_force(self):
        wheel = bare_wheel(WheelProfile(key="kicky", display_name="Kicky", self_test_force=4_500))
        applied = []
        wheel.set_force = applied.append

        with mock.patch.object(di.time, "sleep"):
            wheel._self_test()

        self.assertEqual(applied, [4_500, -4_500, 0])

    def test_explicit_profile_is_used_instead_of_resolution(self):
        explicit = WheelProfile(key="explicit", display_name="Explicit", max_force=10)
        self.assertIs(bare_wheel(explicit).profile, explicit)


class ShimContractTest(unittest.TestCase):
    """The Python half and the browser half of a profile must agree."""

    @classmethod
    def setUpClass(cls):
        with open(config.SHIM_SCRIPT, encoding="utf-8") as handle:
            cls.shim = handle.read()

    def test_binding_name_matches_the_shim(self):
        self.assertIn(f"'{config.BINDING_NAME}'", self.shim)

    def test_bridge_url_matches_the_shim(self):
        self.assertIn(f"const BRIDGE_URL = 'http://{config.HOST}:", self.shim)
        self.assertIn(f"{config.FORCE_PATH}';", self.shim)

    def test_profile_key_matches_the_shim(self):
        self.assertIn(f"id: '{T150.key}'", self.shim)

    def test_force_range_matches_the_shim(self):
        self.assertIn(f"maxForce: {T150.max_force}", self.shim)


if __name__ == "__main__":
    unittest.main()
