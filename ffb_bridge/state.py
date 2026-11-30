"""Thread-safe hand-off of force samples from HTTP handlers to the actuator loop."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

from . import config


@dataclass
class ForceState:
    """The last force the page asked for, plus the policy for holding it.

    Replaces the four module-level globals the bridge used to share between its
    HTTP threads and its actuator loop, so the policy can be exercised without
    a wheel: submit samples, ask for the target.
    """

    hold_window: float = config.FORCE_HOLD_WINDOW
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)
    _latest: int = field(default=0, repr=False)
    _last_nonzero: int = field(default=0, repr=False)
    _last_nonzero_at: float = field(default=0.0, repr=False)
    _has_client: bool = field(default=False, repr=False)

    def submit(self, magnitude: int, now: float = None) -> bool:
        """Record a sample; return ``True`` the first time any client reports in."""
        now = time.monotonic() if now is None else now
        with self._lock:
            first_contact = not self._has_client
            self._has_client = True
            if magnitude:
                self._last_nonzero = magnitude
                self._last_nonzero_at = now
            self._latest = magnitude
            return first_contact

    def target(self, now: float = None) -> int:
        """Force the actuator should hold now, bridging gaps between game frames."""
        now = time.monotonic() if now is None else now
        with self._lock:
            if self._latest == 0 and (now - self._last_nonzero_at) < self.hold_window:
                return self._last_nonzero
            return self._latest
