"""Windows Explorer right-click menu registration for .md files (HKCU, no admin needed)."""
import ctypes
import os

from . import paths

MENU_REL = r"Software\Classes\SystemFileAssociations\.md\shell\MDReaderPro"
MENU_LABEL = "用 MD Reader Pro 打开"

try:
    import winreg
except ImportError:  # non-Windows
    winreg = None


def _notify_shell():
    try:
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    except Exception:
        pass


def register():
    """Register '用 MD Reader Pro 打开' in the .md right-click menu."""
    if winreg is None:
        return False, "仅支持 Windows 系统"
    exe = os.path.abspath(paths.executable_path())
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, MENU_REL) as key:
        winreg.SetValue(key, "", winreg.REG_SZ, MENU_LABEL)
        winreg.SetValue(key, "Icon", winreg.REG_SZ, '"' + exe + '",0')
    cmd_key = MENU_REL + r"\command"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, cmd_key) as key:
        winreg.SetValue(key, "", winreg.REG_SZ, '"' + exe + '" "%1"')
    _notify_shell()
    return True, "已注册右键菜单: " + MENU_LABEL + "\n目标程序: " + exe


def unregister():
    """Remove the right-click menu entry."""
    if winreg is None:
        return False, "仅支持 Windows 系统"
    for sub in (MENU_REL + r"\command", MENU_REL):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
        except FileNotFoundError:
            pass
    _notify_shell()
    return True, "已取消右键菜单注册"


def is_registered():
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, MENU_REL + r"\command") as key:
            value, _ = winreg.QueryValueEx(key, "")
            return bool(value)
    except OSError:
        return False
