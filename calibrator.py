"""
Spotify Screen Position Calibrator (6 targets of the 8-step workflow).
Run it in a terminal, or use '6-Step Walkthrough' in the desktop window.

The capture key is F8, because Spotify ignores it. Space would also be pressed
while typing a song name, and it pauses the music.
"""

import sys
import time

import pyautogui

import app_data
from spotify_bot import VK_ESCAPE, is_key_down

VK_F8 = 0x77

# (config key, title, instructions)
STEPS = [
    ("search_bar", "Search Bar", [
        "In Spotify, put the mouse on the Search Bar at the top."
    ]),
    ("three_dots_more", "3 Dots (...) More Button", [
        "Search for any song in Spotify first.",
        "Put the mouse on the 3-dots (...) button of the first song."
    ]),
    ("add_to_playlist", "'Add to playlist' in Menu", [
        "Click the 3-dots button so the menu opens.",
        "Put the mouse on 'Add to playlist' in that menu."
    ]),
    ("find_playlist_input", "'Find a playlist' Search Field", [
        "Open 'Add to playlist' so the list of playlists shows.",
        "Put the mouse in the 'Find a playlist' box."
    ]),
    ("searched_playlist_item", "Searched Playlist Result Row", [
        "Type your playlist's name in 'Find a playlist'.",
        "Put the mouse on the first playlist that shows below."
    ]),
    ("clear_search_btn", "Clear Search (X) Button", [
        "Look at the main Search Bar at the top again.",
        "Put the mouse on the small (X) that clears the search."
    ])
]


def capture_coordinate(step_num, title, instructions):
    """Returns (x, y) when F8 is pressed, or None when ESC is pressed."""
    print("\n" + "=" * 65)
    print(f"STEP {step_num} of {len(STEPS)}: {title.upper()}")
    print("-" * 65)
    for line in instructions:
        print(f"  • {line}")
    print("  [>] Then press [F8] to save the position. [ESC] cancels.")
    print("=" * 65)

    # Wait until the keys from the previous step are released
    while is_key_down(VK_F8) or is_key_down(VK_ESCAPE):
        time.sleep(0.03)

    last = None
    while True:
        x, y = pyautogui.position()
        if (x, y) != last:
            sys.stdout.write(f"\rMouse position -> X: {x:4d}, Y: {y:4d}  [F8 to save]   ")
            sys.stdout.flush()
            last = (x, y)
        if is_key_down(VK_F8):
            print(f"\n[CAPTURED] {title}: X {x}, Y {y}")
            return x, y
        if is_key_down(VK_ESCAPE):
            print("\n[CANCELLED] Nothing was changed.")
            return None
        time.sleep(0.02)


def run_calibration(config_path=None):
    """Asks for all 6 positions. Saves only when every step was completed."""
    print("""
=================================================================
       SPOTIFY 6-STEP POSITION CALIBRATOR
=================================================================
Open the Spotify desktop app and keep it visible. Don't move or
resize it after calibrating!
=================================================================
""")
    config = app_data.load_config(config_path)
    captured = {}
    for number, (key, title, instructions) in enumerate(STEPS, start=1):
        point = capture_coordinate(number, title, instructions)
        if point is None:
            return False
        captured[key] = point

    for key, (x, y) in captured.items():
        config["coordinates"][key].update(x=x, y=y)
    app_data.save_config(config, config_path)
    print(f"\n[OK] All 6 positions saved to: {config_path or app_data.CONFIG_PATH}")
    return True


if __name__ == "__main__":
    run_calibration()
