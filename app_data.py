"""
================================================================================
  APP DATA
  Where settings and playlists are stored, and how they are read and written.

  Personal data lives in the user's own folder, not in the program folder, so
  rebuilding or updating the app never erases calibrated positions or progress:
      C:\\Users\\<you>\\.spotify-playlist-robot
  Set SPOTIFY_ROBOT_DATA_DIR to use a different folder.
================================================================================
"""

import copy
import json
import os
import threading
import time

VERSION = "3.1.2"

# Files that ship with the program (read only)
RESOURCE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TRACKS_PATH = os.path.join(RESOURCE_DIR, "tracks.txt")

# Files that belong to the user
DATA_DIR = os.environ.get("SPOTIFY_ROBOT_DATA_DIR") or os.path.join(
    os.path.expanduser("~"), ".spotify-playlist-robot"
)
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DB_PATH = os.path.join(DATA_DIR, "playlists_db.json")

# One lock for every read and write: the robot saves progress from its own
# thread while the window reads the same files.
FILE_LOCK = threading.RLock()

DEFAULT_CONFIG = {
    "settings": {
        "failsafe": True,
        "speed_multiplier": 1.5,
        "press_enter_after_search": False,
        "mouse_speed": 0.35,
        "delay_between_actions": 0.6,
        "search_delay": 1.2,
        "menu_delay": 0.8,
    },
    "coordinates": {
        "search_bar": {"x": 480, "y": 45, "description": "1. Search Bar"},
        "three_dots_more": {"x": 800, "y": 280, "description": "3. 3-Dots Button"},
        "add_to_playlist": {"x": 840, "y": 320, "description": "4. 'Add to playlist'"},
        "find_playlist_input": {"x": 980, "y": 240, "description": "5. 'Find a playlist'"},
        "searched_playlist_item": {"x": 980, "y": 290, "description": "7. Searched Playlist Row"},
        "clear_search_btn": {"x": 620, "y": 45, "description": "8. Clear Search (X)"},
    },
}


# ==============================================================================
# JSON FILES
# ==============================================================================
def _retry_while_busy(action, attempts=20):
    """Windows briefly refuses access while another program has the file open."""
    for attempt in range(attempts):
        try:
            return action()
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.025)


def write_json(path, data):
    """Writes to a temporary file first, so a crash can never leave half a file."""
    with FILE_LOCK:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        _retry_while_busy(lambda: os.replace(tmp_path, path))


def read_json(path):
    """
    Returns the JSON object in the file, or None if there is no usable file.
    A damaged file is renamed and kept, never overwritten.
    """
    def load():
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)

    with FILE_LOCK:
        if not os.path.exists(path):
            return None
        try:
            data = _retry_while_busy(load)
            if isinstance(data, dict):
                return data
        except ValueError:  # not valid JSON, or not valid text
            pass
        kept_path = f"{path}.damaged-{time.strftime('%Y%m%d-%H%M%S')}"
        os.replace(path, kept_path)
        print(f"[!] {os.path.basename(path)} was damaged. It was kept as: {kept_path}")
        return None


# ==============================================================================
# SETTINGS
# ==============================================================================
def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def load_config(path=None):
    """Reads the settings and fills in anything missing or unusable with defaults."""
    config = copy.deepcopy(DEFAULT_CONFIG)
    saved = read_json(path or CONFIG_PATH) or {}

    settings = saved.get("settings")
    if isinstance(settings, dict):
        for key, value in settings.items():
            default = DEFAULT_CONFIG["settings"].get(key)
            if _is_number(default) and not (_is_number(value) and value >= 0):
                continue
            if isinstance(default, bool) and not isinstance(value, bool):
                continue
            config["settings"][key] = value
    if config["settings"]["speed_multiplier"] <= 0:
        config["settings"]["speed_multiplier"] = 1.0

    coordinates = saved.get("coordinates")
    if isinstance(coordinates, dict):
        for key, point in coordinates.items():
            if isinstance(point, dict) and _is_number(point.get("x")) and _is_number(point.get("y")):
                config["coordinates"].setdefault(key, {}).update(point)
    return config


def save_config(config, path=None):
    write_json(path or CONFIG_PATH, config)


def is_calibrated(coordinates):
    """False while the positions are still the example numbers the app ships with."""
    defaults = DEFAULT_CONFIG["coordinates"]
    return any(
        (coordinates.get(key, {}).get("x"), coordinates.get(key, {}).get("y")) != (point["x"], point["y"])
        for key, point in defaults.items()
    )


# ==============================================================================
# SONG LISTS
# ==============================================================================
# Invisible characters that set the text direction. Web pages and chats add them around Persian and Arabic text.
_DIRECTION_MARKS = "\u200b\u200e\u200f\u061c\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\ufeff"


def clean_line(line):
    """Removes spaces and invisible direction marks from both ends."""
    previous = None
    while line != previous:
        previous, line = line, line.strip().strip(_DIRECTION_MARKS)
    return line


def parse_tracks(text):
    """One song per line. Empty lines and lines starting with # are skipped."""
    lines = (clean_line(line) for line in text.splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def read_text_file(path):
    """Reads a text file saved in any encoding that Windows Notepad offers."""
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("mbcs" if os.name == "nt" else "latin-1", errors="replace")


def read_tracks_file(path):
    return parse_tracks(read_text_file(path))
