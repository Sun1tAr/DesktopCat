"""Read window geometry only on Windows; no screenshots, hooks or window titles."""
import sys

def foreground():
    if sys.platform!='win32':return None
    try:
        import ctypes as c
        from ctypes import wintypes as w
        u=c.windll.user32; u.GetForegroundWindow.restype=w.HWND; h=u.GetForegroundWindow()
        if not h or h in (u.GetDesktopWindow(),u.GetShellWindow()):return None
        pid=w.DWORD();u.GetWindowThreadProcessId(h,c.byref(pid))
        import os
        if pid.value==os.getpid():return None
        r=w.RECT()
        if not u.GetWindowRect(h,c.byref(r)):return None
        return r.left,r.top,r.right,r.bottom
    except Exception:return None
