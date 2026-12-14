"""Loopback port choice, so a busy port never stops a session."""

from __future__ import annotations

import os
import socket
import time


def candidates(preferred: int, tries: int = 1):
    """Ports to try in order; ``0`` means "any free port" and stands alone."""
    if preferred <= 0:
        return [0]
    return list(range(preferred, preferred + max(1, tries)))


def free_port(host: str, preferred: int, tries: int = 1) -> int:
    """First candidate this process can bind right now, ``0`` when none can."""
    for port in candidates(preferred, tries):
        if port == 0:
            return 0
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind((host, port))
            except OSError:
                continue
            return port
    return 0


def write_port(path: str, port: int) -> None:
    """Publish the port the bridge settled on."""
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(f"{port}\n")
    except OSError:
        pass


def clear_port(path: str) -> None:
    """Drop a published port, so a stale file never lies."""
    try:
        os.remove(path)
    except OSError:
        pass


def wait_for_port(path: str, timeout: float) -> int:
    """Port published at ``path``, or ``0`` when it does not appear in time."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            with open(path, "r", encoding="utf-8") as handle:
                return int(handle.read().strip())
        except (OSError, ValueError):
            pass
        if time.monotonic() >= deadline:
            return 0
        time.sleep(0.05)
