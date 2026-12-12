"""OS appearance signals the browser may not pass on (DESIGN D14).

Windows "Transparency effects" (Settings > Personalization > Colors) is stored as
HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize\\EnableTransparency (DWORD,
0 = off). The value is widely relied on but not documented [reported]; the documented API is WinRT
UISettings.AdvancedEffectsEnabled, which a Rust/Tauri port should use instead.
"""

from __future__ import annotations

import os
import sys

_KEY = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def transparency_enabled() -> bool:
    """False only when the OS says transparency effects are off. `AGENTIC_THEME_TRANSPARENCY=0|1`
    overrides it (tests and manual checks)."""
    forced = os.environ.get("AGENTIC_THEME_TRANSPARENCY")
    if forced in ("0", "1"):
        return forced == "1"
    if sys.platform != "win32":
        return True
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY) as key:
            value, _ = winreg.QueryValueEx(key, "EnableTransparency")
            return bool(value)
    except OSError:
        return True
