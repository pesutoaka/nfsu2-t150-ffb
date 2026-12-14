"""Finding and launching Chrome/Edge as a standalone app window."""

from __future__ import annotations

import os
import shlex
import shutil

from . import config

WINDOWS_BROWSER_PATHS = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
)


def find_browser():
    """Return the first usable Chrome/Edge executable, or ``None``."""
    candidates = [
        config.BROWSER,
        shutil.which("chrome"),
        shutil.which("msedge"),
        *WINDOWS_BROWSER_PATHS,
    ]
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None


def app_command(browser_path: str, profile_dir: str = None, debug_port: int = None):
    """Build the argument list for a debuggable, extension-free app window."""
    return [
        browser_path,
        "--app=about:blank",
        f"--user-data-dir={profile_dir if profile_dir is not None else config.PROFILE_DIR}",
        f"--remote-debugging-port={debug_port if debug_port is not None else config.DEBUG_PORT}",
        "--remote-allow-origins=*",
        "--no-first-run",
        *shlex.split(config.BROWSER_ARGS),
    ]
