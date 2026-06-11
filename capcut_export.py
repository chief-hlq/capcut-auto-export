# capcut_export.py — automated export for modern CapCut Desktop (8.x, Windows)
# Technique documented in README.md. Tested on CapCut 8.7.0 international.
#
# Usage: python capcut_export.py <draft-name> [export-folder]
#
# Requirements: pip install pywin32 windows-capture
import os
import subprocess
import sys
import time
from pathlib import Path

import win32api
import win32con
import win32gui

CAPCUT_EXE = Path(os.environ["LOCALAPPDATA"]) / "CapCut" / "Apps" / "CapCut.exe"

# CapCut remembers the user's last export folder. Pass yours as argv[2] or
# edit this default (check the export dialog once to see where it points).
DEFAULT_EXPORT_DIR = Path.home() / "Desktop" / "Videos"

# Client-area PHYSICAL pixel coords of the FIRST draft tile on the home
# screen (most recent draft is always first). Calibrate once: capture the
# home window with windows-capture, measure the tile center on that image.
TILE_X, TILE_Y = 368, 756

# Export dialog window title prefixes per UI language.
EXPORT_DIALOG_PREFIXES = ("Export-", "Exportar-", "导出")

VK_CONTROL, VK_E, VK_RETURN, VK_ESCAPE, VK_MENU = 0x11, 0x45, 0x0D, 0x1B, 0x12


def windows_matching(predicate):
    out = []

    def cb(hwnd, _):
        if win32gui.IsWindowVisible(hwnd):
            title = win32gui.GetWindowText(hwnd)
            if predicate(title):
                l, t, r, b = win32gui.GetWindowRect(hwnd)
                out.append((hwnd, title, r - l, b - t))

    win32gui.EnumWindows(cb, None)
    return out


def biggest(windows):
    return max(windows, key=lambda w: w[2] * w[3]) if windows else None


def post_click(hwnd, x, y):
    """Background click: client-area physical pixels, no focus, no real mouse."""
    lp = (y << 16) | (x & 0xFFFF)
    win32gui.PostMessage(hwnd, win32con.WM_MOUSEMOVE, 0, lp)
    time.sleep(0.05)
    win32gui.PostMessage(hwnd, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lp)
    time.sleep(0.06)
    win32gui.PostMessage(hwnd, win32con.WM_LBUTTONUP, 0, lp)


def restore_to_bottom(hwnd):
    """Un-minimize without activating (WGC can't capture minimized windows)."""
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
        time.sleep(1)
    win32gui.SetWindowPos(hwnd, win32con.HWND_BOTTOM, 0, 0, 0, 0,
                          win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)


def hybrid_ctrl_e(editor_hwnd):
    """The key trick: real global Ctrl + 'E' posted only to the editor.

    The Export button lives in CapCut's custom title bar and ignores posted
    clicks. But Qt composes shortcuts by reading modifier state globally
    (GetKeyState), so a real Ctrl press plus a posted WM_KEYDOWN('E')
    delivered straight to the editor window opens the export dialog with
    zero focus change. The stray Ctrl press is harmless to the foreground app.
    """
    win32api.keybd_event(VK_CONTROL, 0, 0, 0)
    time.sleep(0.08)
    win32gui.PostMessage(editor_hwnd, win32con.WM_KEYDOWN, VK_E, 0x00120001)
    time.sleep(0.05)
    win32gui.PostMessage(editor_hwnd, win32con.WM_KEYUP, VK_E, 0xC0120001)
    time.sleep(0.08)
    win32api.keybd_event(VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)


def force_foreground(hwnd):
    """SetForegroundWindow with the classic ALT fallback when Windows refuses."""
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        win32api.keybd_event(VK_MENU, 0, 0, 0)
        try:
            win32gui.SetForegroundWindow(hwnd)
        finally:
            win32api.keybd_event(VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)


def press(vk):
    win32api.keybd_event(vk, 0, 0, 0)
    time.sleep(0.05)
    win32api.keybd_event(vk, 0, win32con.KEYEVENTF_KEYUP, 0)


def wait_for_stable_mp4(folder, newer_than_ts, timeout=1800):
    """Export is done when a new .mp4 stops growing."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        fresh = [f for f in folder.glob("*.mp4") if f.stat().st_mtime > newer_than_ts]
        if fresh:
            f = max(fresh, key=lambda p: p.stat().st_mtime)
            s1 = f.stat().st_size
            time.sleep(4)
            if f.stat().st_size == s1 and s1 > 0:
                return f
        time.sleep(3)
    return None


def main():
    draft = sys.argv[1] if len(sys.argv) > 1 else None
    export_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_EXPORT_DIR
    if not draft:
        sys.exit("usage: python capcut_export.py <draft-name> [export-folder]")
    started = time.time()

    # 1) CapCut on the home screen, restored but at the bottom of the z-order
    wins = windows_matching(lambda t: "capcut" in t.lower())
    if not wins:
        subprocess.Popen([str(CAPCUT_EXE)], cwd=str(CAPCUT_EXE.parent))
        print("launching CapCut...")
        time.sleep(30)
        wins = windows_matching(lambda t: "capcut" in t.lower())
    home = biggest(wins)
    if not home:
        sys.exit("no CapCut window found")
    restore_to_bottom(home[0])
    print(f"home window: {home}")

    # 2) open the draft (first tile = most recent; sort your draft to the top
    #    by saving it last, or adjust TILE_X/TILE_Y)
    post_click(home[0], TILE_X, TILE_Y)
    time.sleep(12)
    editor = biggest([w for w in windows_matching(lambda t: "capcut" in t.lower()) if w[2] > 1000])
    if not editor:
        sys.exit("editor window did not appear (tile coords need calibration?)")
    print(f"editor window: {editor}")

    # 3) hybrid Ctrl+E -> export dialog
    hybrid_ctrl_e(editor[0])
    time.sleep(5)
    dialogs = windows_matching(lambda t: t.startswith(EXPORT_DIALOG_PREFIXES))
    if not dialogs:
        sys.exit("export dialog did not appear")
    dialog = dialogs[0]
    print(f"export dialog: {dialog}")

    # 4) Enter on the dialog (default button = Export). Only ~2s of focus.
    previous_fg = win32gui.GetForegroundWindow()
    force_foreground(dialog[0])
    time.sleep(1)
    press(VK_RETURN)
    if previous_fg and win32gui.IsWindow(previous_fg):
        try:
            force_foreground(previous_fg)
        except Exception:
            pass

    # 5) wait for the rendered file
    result = wait_for_stable_mp4(export_dir, started)
    print(f"EXPORTED: {result}" if result else "TIMEOUT waiting for the mp4")

    # 6) cleanup: close dialog and CapCut to free RAM/GPU
    for hwnd, *_ in windows_matching(lambda t: t.startswith(EXPORT_DIALOG_PREFIXES)):
        force_foreground(hwnd)
        time.sleep(0.5)
        press(VK_ESCAPE)
    time.sleep(2)
    for hwnd, *_ in windows_matching(lambda t: "capcut" in t.lower()):
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
    print("CapCut closed")


if __name__ == "__main__":
    main()
