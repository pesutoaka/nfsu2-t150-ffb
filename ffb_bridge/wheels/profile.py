"""What a wheel model *is*: data, never behaviour.

Every difference between wheels -- how DirectInput names it, how wide its
force range is, whether it kicks on connect -- is a field here. Adding support
for another wheel means adding a module next to ``thrustmaster.py``, listing
it in ``registry.PROFILES`` and giving ``bridge.js`` a matching report
profile; the DirectInput device code does not change.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WheelProfile:
    """The parts of wheel handling that vary from model to model.

    ``product_name_hints`` are lower-case substrings matched against the name
    DirectInput reports for an attached device, so "thrustmaster" covers a
    driver family while "t150" pins the exact model.
    """

    key: str
    display_name: str
    product_name_hints: tuple[str, ...] = ()
    max_force: int = 10_000       # DirectInput constant-force range
    self_test_force: int = 0      # right/left kick on connect, 0 disables it

    def matches(self, product_name: str) -> bool:
        """True if DirectInput's product name looks like this model."""
        name = (product_name or "").lower()
        return any(hint in name for hint in self.product_name_hints)


# Used for a wheel no profile claims: it still gets force feedback, just
# without a self test and with the full DirectInput range.
DEFAULT_PROFILE = WheelProfile(key="generic", display_name="Unknown force-feedback wheel")
