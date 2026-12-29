"""
================================================================================
  SPOTIFY AUTOMATION ROBOT (ENGINE + COMMAND LINE)
  Author: Chaos Crow & Noghte 💙
  Automates the exact 8-step Spotify playlist workflow:
  1. Click Search Bar
  2. Type Song Name
  3. Click 3 Dots (More)
  4. Click 'Add to Playlist'
  5. Click 'Find a Playlist'
  6. Type Playlist Name
  7. Click Searched Playlist
  8. Click Clear Search Field (X)

  The desktop window (gui_app.py) and the command line use this same engine.
================================================================================
"""

import argparse
import ctypes
import os
import sys
import threading
import time
from ctypes import wintypes

import pyautogui
import pyperclip

import app_data
import playlist_manager

# Configure stdout for UTF-8 on Windows terminals
if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Enable PyAutoGUI safety mechanism (mouse in a screen corner stops the robot)
pyautogui.FAILSAFE = True

MODE_KEYBOARD = 1
MODE_MOUSE = 2

VK_ESCAPE = 0x1B
BASE_PAUSE = 0.2       # seconds PyAutoGUI waits after every action at 1.0x speed
START_COUNTDOWN = 4    # seconds before the robot takes the mouse


class RobotStopped(Exception):
    """The user asked the robot to stop."""


class SpotifyNotReady(Exception):
    """Spotify is not open, or another window is in front of it."""


# ==============================================================================
# NATIVE WINDOWS UNICODE TYPING ENGINE (Direct SendInput)
# ==============================================================================
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_KEYUP = 0x0002


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ctypes.c_void_p)
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ctypes.c_void_p)
    ]


class INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", ctypes.c_ulong), ("u", INPUT_UNION)]


def utf16_units(char):
    """Windows types in 16-bit units, so an emoji has to be sent as two of them."""
    raw = char.encode("utf-16-le", errors="surrogatepass")
    return [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)]


def _send_char(char):
    units = utf16_units(char)
    events = (INPUT * (len(units) * 2))()
    for i, (unit, flags) in enumerate(
        [(u, KEYEVENTF_UNICODE) for u in units] + [(u, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP) for u in units]
    ):
        events[i].type = 1
        events[i].ki.wScan = unit
        events[i].ki.dwFlags = flags
    return user32.SendInput(len(events), events, ctypes.sizeof(INPUT)) == len(events)


def type_into_field(text, speed=1.0, check_stop=lambda: None):
    """
    Types text into the focused input field, character by character. Works with any
    keyboard language and with emoji. If Windows blocks typing, pastes the text instead.
    """
    interval = max(0.003, 0.012 / speed)
    for position, char in enumerate(text):
        check_stop()
        if not _send_char(char):
            pyperclip.copy(text[position:])
            pyautogui.hotkey("ctrl", "v")
            return
        time.sleep(interval)


# ==============================================================================
# SPOTIFY WINDOW
# ==============================================================================
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
for _name in ("IsWindowVisible", "GetWindowTextLengthW", "IsIconic", "SetForegroundWindow"):
    getattr(user32, _name).argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
_EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [_EnumWindowsProc, wintypes.LPARAM]
_MonitorEnumProc = ctypes.WINFUNCTYPE(
    wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM
)
user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.c_void_p, _MonitorEnumProc, wintypes.LPARAM]


def _window_program(hwnd):
    """File name of the program that owns a window, for example 'spotify.exe'."""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    process = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not process:
        return ""
    try:
        size = wintypes.DWORD(1024)
        path = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)):
            return ""
        return os.path.basename(path.value).lower()
    finally:
        kernel32.CloseHandle(process)


def find_spotify_window():
    """
    Finds Spotify by its program, not its title: the title changes to the song name
    while music plays, and this robot's own window also has 'Spotify' in its title.
    """
    found = []

    def callback(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) and _window_program(hwnd) == "spotify.exe":
            found.append(hwnd)
            return False
        return True

    user32.EnumWindows(_EnumWindowsProc(callback), 0)
    return found[0] if found else None


def spotify_has_focus():
    hwnd = user32.GetForegroundWindow()
    return bool(hwnd) and _window_program(hwnd) == "spotify.exe"


def bring_spotify_to_foreground():
    hwnd = find_spotify_window()
    if not hwnd:
        return False
    if user32.IsIconic(hwnd):  # only when minimized: restoring a maximized window would shrink it
        user32.ShowWindow(hwnd, 9)
    user32.SetForegroundWindow(hwnd)
    return True


def screen_corners():
    """The corners of every monitor. PyAutoGUI itself only knows those of the main one."""
    corners = []

    def callback(monitor, dc, area, _):
        area = area.contents
        corners.extend((x, y) for x in (area.left, area.right - 1) for y in (area.top, area.bottom - 1))
        return True

    user32.EnumDisplayMonitors(None, None, _MonitorEnumProc(callback), 0)
    return corners


def is_key_down(vk_code):
    return (user32.GetAsyncKeyState(vk_code) & 0x8000) != 0


# ==============================================================================
# THE ROBOT
# ==============================================================================
class Robot:
    """
    settings / coordinates: the two parts of config.json
    log:         function that receives status text
    should_stop: function that returns True when the user wants to stop
    """

    def __init__(self, settings, coordinates=None, log=print, should_stop=None, dry_run=False):
        self.settings = settings
        self.coordinates = {**app_data.DEFAULT_CONFIG["coordinates"], **(coordinates or {})}
        self.log = log
        self.should_stop = should_stop or self.escape_pressed
        self.dry_run = dry_run
        self._pressing_escape = False

    # ---- stopping and timing -------------------------------------------------
    def escape_pressed(self):
        """True when the user holds ESC. Ignores the ESC that the robot presses itself."""
        return is_key_down(VK_ESCAPE) and not self._pressing_escape

    def check_stop(self):
        if self.should_stop():
            raise RobotStopped()

    def wait(self, seconds):
        """Like time.sleep, but reacts to a stop request right away."""
        end = time.monotonic() + seconds
        while True:
            self.check_stop()
            left = end - time.monotonic()
            if left <= 0:
                return
            time.sleep(min(left, 0.02))

    @property
    def speed(self):
        speed = float(self.settings.get("speed_multiplier", 1.0))
        return speed if speed > 0 else 1.0

    def scaled(self, seconds, minimum):
        return max(minimum, seconds / self.speed)

    def delay(self, name, minimum):
        return self.scaled(self.settings.get(name, app_data.DEFAULT_CONFIG["settings"][name]), minimum)

    # ---- single actions ------------------------------------------------------
    def check_typing(self):
        """Runs before every key: a window that pops up must not receive the rest."""
        self.check_stop()
        self.require_spotify()

    def press(self, *keys):
        self.check_typing()
        pyautogui.hotkey(*keys)

    def click(self, target):
        self.check_stop()
        point = self.coordinates[target]
        pyautogui.moveTo(point["x"], point["y"], duration=self.delay("mouse_speed", 0.02), tween=pyautogui.easeInOutQuad)
        self.check_stop()
        pyautogui.click()

    def require_spotify(self):
        """Stops before typing if another program is in front, so its text is never erased."""
        for _ in range(20):
            if spotify_has_focus():
                return
            self.wait(0.05)
        raise SpotifyNotReady("Another window is in front of Spotify, so the robot stopped before typing into it.")

    def replace_text(self, text):
        """Clears the focused field and types new text."""
        self.require_spotify()
        self.press("ctrl", "a")
        self.wait(self.scaled(0.08, 0.03))
        self.press("backspace")
        self.wait(self.scaled(0.08, 0.03))
        type_into_field(text, self.speed, self.check_typing)

    def confirm_search(self):
        self.wait(self.delay("search_delay", 0.35))
        if self.settings.get("press_enter_after_search", False):
            self.press("enter")
            self.wait(self.scaled(0.35, 0.12))

    # ---- one song ------------------------------------------------------------
    def add_track(self, mode, track, playlist):
        if self.dry_run:
            self._simulate_track(mode, track, playlist)
            return
        pyautogui.PAUSE = BASE_PAUSE / self.speed
        if mode == MODE_KEYBOARD:
            self._add_with_keyboard(track, playlist)
        else:
            self._add_with_mouse(track, playlist)

    def clear_search(self, mode):
        """Step 8. The song is already in the playlist when this starts."""
        if self.dry_run:
            return
        self.wait(self.delay("delay_between_actions", 0.12))
        if mode == MODE_KEYBOARD:
            self._clear_with_keyboard()
        else:
            self._clear_with_mouse()

    def _simulate_track(self, mode, track, playlist):
        if mode == MODE_KEYBOARD:
            self.log(f"    [DRY-RUN] Ctrl+L, type '{track}', open menu, 'Add to playlist', type '{playlist}', Enter")
        else:
            points = " -> ".join(f"({p['x']}, {p['y']})" for p in (self.coordinates[k] for k in app_data.DEFAULT_CONFIG["coordinates"]))
            self.log(f"    [DRY-RUN] Clicks {points}, typing '{track}' and '{playlist}'")
        self.wait(0.15 / self.speed)

    def _add_with_keyboard(self, track, playlist):
        # 1-2. Focus the search bar and type the song
        self.require_spotify()
        self.press("ctrl", "l")
        self.wait(self.scaled(0.2, 0.06))
        self.replace_text(track)
        self.confirm_search()

        # 3. Go to the first result and open its menu
        self.require_spotify()
        self.press("down")
        self.wait(self.scaled(0.2, 0.04))
        self.press("shift", "f10")
        self.wait(self.delay("delay_between_actions", 0.12))

        # 4. Jump to 'Add to playlist' and open the submenu
        self.press("a")
        self.wait(self.scaled(0.3, 0.05))
        self.press("right")
        self.wait(self.scaled(0.3, 0.05))

        # 5-7. Filter the playlists and choose the first one
        self.require_spotify()
        type_into_field(playlist, self.speed, self.check_typing)
        self.wait(self.scaled(0.3, 0.08))
        self.press("enter")

    def _clear_with_keyboard(self):
        # 8. Clear the search for the next song
        self.require_spotify()
        self.press("ctrl", "l")
        self.wait(self.scaled(0.1, 0.03))
        self.press("ctrl", "a")
        self.press("backspace")

    def _add_with_mouse(self, track, playlist):
        menu_delay = self.delay("menu_delay", 0.15)

        # 1-2. Click the search bar (the second click puts the cursor in it) and type the song
        self._click_field("search_bar")
        self.replace_text(track)
        self.confirm_search()

        # 3-4. Three dots, then 'Add to playlist'
        self.click("three_dots_more")
        self.wait(menu_delay)
        self.click("add_to_playlist")
        self.wait(menu_delay)

        # 5-6. 'Find a playlist', then type its name
        self._click_field("find_playlist_input")
        self.replace_text(playlist)
        self.wait(menu_delay)

        # 7. Choose the playlist
        self.click("searched_playlist_item")

    def _clear_with_mouse(self):
        # 8. Clear the search field, and close any menu that is still open
        if self.coordinates["clear_search_btn"]["x"] != 0:  # negative on a monitor left of the main one
            self.click("clear_search_btn")
            self.wait(self.scaled(0.25, 0.08))
        self._press_escape()

    def _click_field(self, target):
        self.click(target)
        self.wait(self.scaled(0.30, 0.12))
        self.check_stop()
        pyautogui.click()
        self.wait(self.scaled(0.15, 0.08))

    def _press_escape(self):
        self.check_typing()
        self._pressing_escape = True
        try:
            pyautogui.press("esc")
            time.sleep(0.05)
        finally:
            self._pressing_escape = False

    # ---- the whole list ------------------------------------------------------
    def run(self, mode, tracks, playlist, on_progress=lambda done: None):
        """
        Adds every song. Raises RobotStopped, SpotifyNotReady or
        pyautogui.FailSafeException if it ends early.
        """
        if not self.dry_run:
            pyautogui.FAILSAFE_POINTS = screen_corners() or pyautogui.FAILSAFE_POINTS
            if not bring_spotify_to_foreground():
                raise SpotifyNotReady("Spotify is not open. Open the Spotify desktop app and try again.")
            self.log(f"[*] Switching to Spotify. Starting in {START_COUNTDOWN} seconds, hands off the mouse!")
            for i in range(START_COUNTDOWN, 0, -1):
                self.log(f"  Countdown: {i}...")
                self.wait(1)

        for number, track in enumerate(tracks, start=1):
            self.check_stop()
            self.log(f"[{number}/{len(tracks)}] Processing: '{track}'")
            self.add_track(mode, track, playlist)
            if not self.dry_run:
                playlist_manager.mark_track_processed(playlist, track)
            on_progress(number)
            self.clear_search(mode)


# ==============================================================================
# COMMAND LINE
# ==============================================================================
def run_from_terminal(mode, tracks, playlist, config, dry_run=False):
    """Returns True when every song was processed."""
    stop_requested, finished = threading.Event(), threading.Event()
    robot = Robot(config["settings"], config["coordinates"], should_stop=stop_requested.is_set, dry_run=dry_run)

    def watch_escape():
        """A short press can start and end while the mouse is moving, so the key is watched all the time."""
        while not finished.is_set():
            if robot.escape_pressed():
                stop_requested.set()
            time.sleep(0.01)

    print("\n" + "=" * 65)
    print(f"[>] MODE {mode} | Speed: {robot.speed:.1f}x | Playlist: '{playlist}' | {len(tracks)} songs")
    print("[!] Emergency Stop: flick the mouse to a screen corner OR press ESC!")
    print("=" * 65)

    done = 0

    def on_progress(number):
        nonlocal done
        done = number

    threading.Thread(target=watch_escape, daemon=True).start()
    try:
        robot.run(mode, tracks, playlist, on_progress)
    except (RobotStopped, KeyboardInterrupt):
        print(f"\n[!] Stopped by you after {done} of {len(tracks)} songs.")
    except pyautogui.FailSafeException:
        print(f"\n[!] Mouse moved to a corner. Stopped after {done} of {len(tracks)} songs.")
    except SpotifyNotReady as e:
        print(f"\n[!] {e} ({done} of {len(tracks)} songs were done.)")
    else:
        print(f"\n[OK] Finished all {len(tracks)} songs.")
        return True
    finally:
        finished.set()
    return False


def main():
    parser = argparse.ArgumentParser(description="Spotify Desktop GUI Automation Robot")
    parser.add_argument("--mode", type=int, choices=[1, 2], help="1: Keyboard shortcuts, 2: Mouse robot")
    parser.add_argument("--playlist", type=str, default=playlist_manager.DEFAULT_PLAYLIST_NAME, help="Target playlist name in Spotify")
    parser.add_argument("--tracks", type=str, default=app_data.DEFAULT_TRACKS_PATH, help="Path to tracks list text file")
    parser.add_argument("--config", type=str, default=app_data.CONFIG_PATH, help="Path to coordinates config JSON")
    parser.add_argument("--dry-run", action="store_true", help="Simulate without moving the mouse or touching Spotify")
    parser.add_argument("--speed", type=float, default=None, help="Speed multiplier (e.g. 1.5, 2.0, 3.0)")
    enter = parser.add_mutually_exclusive_group()
    enter.add_argument("--enter", action="store_true", help="Press Enter after typing the song in the search bar")
    enter.add_argument("--no-enter", action="store_true", help="Do not press Enter (instant search)")
    parser.add_argument("--calibrate", action="store_true", help="Launch the 6-step position calibrator")
    args = parser.parse_args()

    if args.speed is not None and args.speed <= 0:
        parser.error("--speed must be greater than 0")

    if args.calibrate:
        from calibrator import run_calibration
        run_calibration(args.config)
        return 0

    if not os.path.exists(args.tracks):
        print(f"[!] Track list file not found: {args.tracks}")
        return 1
    tracks = app_data.read_tracks_file(args.tracks)
    if not tracks:
        print(f"[!] No songs found in: {args.tracks}")
        return 1

    config = app_data.load_config(args.config)
    if args.speed is not None:
        config["settings"]["speed_multiplier"] = args.speed
    if args.enter or args.no_enter:
        config["settings"]["press_enter_after_search"] = args.enter

    mode, dry_run = args.mode, args.dry_run
    if mode is None:
        print(f"""
=================================================================
       SPOTIFY PLAYLIST AUTOMATION ROBOT v{app_data.VERSION}
=================================================================
Tracks loaded: {len(tracks)} song(s) from '{os.path.basename(args.tracks)}'
Target Playlist: '{args.playlist}'
=================================================================
Choose an operation:
  [1] Keyboard Shortcuts Mode{' (dry run)' if dry_run else ''}
  [2] Mouse Robot Mode, exact 8 steps{' (dry run)' if dry_run else ''}
  [3] Calibrate Screen Positions (6 targets)
  [4] Dry-Run Simulation (does not touch the mouse or Spotify)
  [5] Exit
=================================================================
""")
        try:
            choice = input("Enter choice [1-5]: ").strip()
            if choice == "4":
                dry_run = True
                choice = input("Simulate [1] Keyboard or [2] Mouse mode? ").strip()
                if choice not in ("1", "2"):
                    choice = ""
        except (KeyboardInterrupt, EOFError):
            print("\nExiting.")
            return 0

        if choice in ("1", "2"):
            mode = int(choice)
        elif choice == "3":
            from calibrator import run_calibration
            run_calibration(args.config)
            return 0
        elif choice == "5":
            print("Goodbye.")
            return 0
        else:
            print("Invalid choice.")
            return 1

    if mode == MODE_MOUSE and not dry_run and not app_data.is_calibrated(config["coordinates"]):
        print("[!] Not all 6 screen positions are set yet. Run this first: python spotify_bot.py --calibrate")
        return 1

    return 0 if run_from_terminal(mode, tracks, args.playlist, config, dry_run) else 1


if __name__ == "__main__":
    sys.exit(main())
