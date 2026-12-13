"""Start ElMouse with Windows: one value under the user's Run key, nothing else.

Only the packaged ElMouse.exe registers itself; it then starts minimized
(--minimized). The value names this program's own path, so a copy that was
moved elsewhere shows the setting as off until it is turned on again.

Task Manager and Settings → Apps → Startup can switch the entry off without
removing it: they mark it under StartupApproved. ElMouse shows such an entry
as off, and turning it on in ElMouse removes that mark again.
"""
import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
VALUE = "ElMouse"


def available():
    """Only the packaged program has a fixed path to start."""
    return bool(getattr(sys, "frozen", False))


def command(program=None):
    return f'"{program or sys.executable}" --minimized'


def approved(value=VALUE, approved_key=APPROVED_KEY):
    """False when the entry was switched off in Task Manager or Settings → Apps → Startup."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, approved_key) as handle:
            data, kind = winreg.QueryValueEx(handle, value)
    except OSError:
        return True  # no mark: Windows starts the entry
    # 12 bytes; an odd first byte (3, 7) means switched off, an even one (2, 6) on.
    return not (kind == 3 and isinstance(data, bytes) and len(data) > 0 and data[0] & 1)  # REG_BINARY


def enabled(key=RUN_KEY, value=VALUE, program=None, approved_key=APPROVED_KEY):
    """Whether Windows starts this program at sign-in."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            data, kind = winreg.QueryValueEx(handle, value)
    except OSError:
        return False
    return (kind in (1, 2) and str(data).strip().lower() == command(program).lower()  # REG_SZ, REG_EXPAND_SZ
            and approved(value, approved_key))


def _forget_approval(value, approved_key):
    """Remove a Task Manager mark, so that the Run value alone decides."""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, approved_key, 0, winreg.KEY_SET_VALUE) as handle:
            winreg.DeleteValue(handle, value)
    except OSError:
        pass  # no mark, or Windows refused: enabled() then shows what is in effect


def set_enabled(on, key=RUN_KEY, value=VALUE, program=None, approved_key=APPROVED_KEY):
    """Turn starting with Windows on or off; returns the state that is now in effect."""
    import winreg

    if on:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as handle:
            winreg.SetValueEx(handle, value, 0, winreg.REG_SZ, command(program))
    else:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as handle:
                winreg.DeleteValue(handle, value)
        except FileNotFoundError:
            pass
    _forget_approval(value, approved_key)
    return enabled(key, value, program, approved_key)
