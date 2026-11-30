"""The loop that turns :class:`ForceState` samples into motor updates."""

from __future__ import annotations

import threading
import time

from . import config


class ForceActuator:
    """Drives an actuator from force samples.

    Depends only on the two methods it uses (``pump`` and ``set_force``), so any
    object with that shape can stand in for the real wheel.
    """

    def __init__(self, wheel, state, tick_interval: float = config.TICK_INTERVAL):
        self._wheel = wheel
        self._state = state
        self._tick_interval = tick_interval
        self._applied = None
        self._refreshed_at = 0.0
        self._stopped = threading.Event()

    def run(self) -> None:
        """Loop until :meth:`stop` is called or the caller interrupts."""
        while not self._stopped.is_set():
            self._wheel.pump()
            self.step(time.monotonic())
            time.sleep(self._tick_interval)

    def step(self, now: float) -> None:
        """Apply one update; only touches the motor when something changed."""
        target = self._state.target(now)
        if target == self._applied and not self._needs_refresh(target, now):
            return
        self._applied = target
        self._refreshed_at = now
        self._wheel.set_force(target)

    def stop(self) -> None:
        self._stopped.set()

    def _needs_refresh(self, target: int, now: float) -> bool:
        """DirectInput forgets a force it has not seen recently; re-send it."""
        return target != 0 and (now - self._refreshed_at) > config.FORCE_REFRESH_INTERVAL
