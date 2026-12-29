"""
Automated tests for the Spotify Playlist Robot.

They never move the mouse, never touch Spotify, and use a temporary data folder,
so the real playlists and calibrated positions stay as they are.

Run: python -m unittest test_bot
"""

import contextlib
import io
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

TEST_DATA_DIR = tempfile.mkdtemp(prefix="spotify-robot-test-")
os.environ["SPOTIFY_ROBOT_DATA_DIR"] = TEST_DATA_DIR  # must be set before the app is imported

import app_data
import calibrator
import gui_app
import playlist_manager as pm
import spotify_bot
from spotify_bot import MODE_KEYBOARD, MODE_MOUSE, Robot, RobotStopped, SpotifyNotReady

FAST = {"speed_multiplier": 50.0, "press_enter_after_search": False}


def tearDownModule():
    shutil.rmtree(TEST_DATA_DIR, ignore_errors=True)


class CleanDataFolder(unittest.TestCase):
    def setUp(self):
        self.assertEqual(app_data.DATA_DIR, TEST_DATA_DIR)
        shutil.rmtree(TEST_DATA_DIR, ignore_errors=True)
        os.makedirs(TEST_DATA_DIR)

    def write(self, name, data):
        path = os.path.join(TEST_DATA_DIR, name)
        with open(path, "wb") as f:
            f.write(data)
        return path


class TestSettings(CleanDataFolder):
    def test_defaults_when_there_is_no_file(self):
        self.assertEqual(app_data.load_config(), app_data.DEFAULT_CONFIG)

    def test_saved_positions_are_read_back(self):
        config = app_data.load_config()
        self.assertFalse(app_data.is_calibrated(config["coordinates"]))
        config["coordinates"]["search_bar"].update(x=1194, y=26)
        app_data.save_config(config)
        self.assertEqual(app_data.load_config()["coordinates"]["search_bar"]["x"], 1194)
        self.assertFalse(app_data.is_calibrated(app_data.load_config()["coordinates"]))  # five are still examples
        for point in config["coordinates"].values():
            point["y"] += 7
        self.assertTrue(app_data.is_calibrated(config["coordinates"]))

    def test_unusable_values_fall_back_to_defaults(self):
        self.write("config.json", json.dumps({
            "settings": {"speed_multiplier": 0, "search_delay": "fast", "press_enter_after_search": True},
            "coordinates": {"search_bar": {"x": "left"}, "clear_search_btn": {"x": 5, "y": 6}},
        }).encode())
        config = app_data.load_config()
        self.assertEqual(config["settings"]["speed_multiplier"], 1.0)
        self.assertEqual(config["settings"]["search_delay"], 1.2)
        self.assertTrue(config["settings"]["press_enter_after_search"])
        self.assertEqual(config["coordinates"]["search_bar"]["x"], 480)
        self.assertEqual(config["coordinates"]["clear_search_btn"]["x"], 5)

    def test_calibration_steps_match_the_positions(self):
        self.assertEqual([s[0] for s in calibrator.STEPS], list(app_data.DEFAULT_CONFIG["coordinates"]))
        self.assertEqual([k for k, _ in gui_app.TARGET_KEYS], list(app_data.DEFAULT_CONFIG["coordinates"]))


class TestTrackFiles(CleanDataFolder):
    def test_masterlist(self):
        tracks = app_data.read_tracks_file(app_data.DEFAULT_TRACKS_PATH)
        self.assertEqual(len(tracks), 110)
        self.assertEqual(tracks[0], "Cigarettes After Sex - Nothing's Gonna Hurt You Baby")

    def test_every_notepad_encoding(self):
        text = "# comment\r\nBeyoncé - Halo\r\n\r\n  گوگوش - پل  \r\n"
        for encoding in ("utf-8", "utf-8-sig", "utf-16"):
            with self.subTest(encoding=encoding):
                path = self.write("songs.txt", text.encode(encoding))
                self.assertEqual(app_data.read_tracks_file(path), ["Beyoncé - Halo", "گوگوش - پل"])


    def test_invisible_direction_marks(self):
        text = "\u200f# comment\n\u200e\n \u200f گوگوش - پل \u200e\u3000\n\u202bمی\u200cخوام\u202c\n💜\u200d🔥"
        self.assertEqual(app_data.parse_tracks(text), ["گوگوش - پل", "می\u200cخوام", "💜\u200d🔥"])


class TestPlaylistMemory(CleanDataFolder):
    def test_direction_marks_do_not_make_a_new_song(self):
        self.write("playlists_db.json", json.dumps({"Mix": {"tracks": ["\u200fپل", "b"]}}).encode())
        pm.save_playlist("Mix", app_data.parse_tracks("پل\u200e\nc"), append=True)
        self.assertEqual(pm.get_playlist("Mix")["tracks"], ["پل", "b", "c"])
        pm.mark_track_processed("Mix", "پل")
        self.assertEqual(pm.get_unprocessed_tracks("Mix"), ["b", "c"])

    def test_save_append_and_resume(self):
        pm.save_playlist("Mix", ["a", "b", "c", "d"])
        pm.update_processed_index("Mix", 2)
        self.assertEqual(pm.get_unprocessed_tracks("Mix"), ["c", "d"])
        pm.save_playlist("Mix", ["a", "e", "f"], append=True)
        self.assertEqual(pm.get_unprocessed_tracks("Mix"), ["c", "d", "e", "f"])
        self.assertTrue(pm.delete_playlist("Mix"))
        self.assertNotIn("Mix", pm.list_playlists())

    def test_progress_only_moves_forward(self):
        pm.save_playlist("Mix", list("abcdef"))
        pm.update_processed_index("Mix", 4)
        for track in ("a", "not in the list"):
            pm.mark_track_processed("Mix", track)
            self.assertEqual(pm.get_playlist("Mix")["last_processed_index"], 4)
        pm.mark_track_processed("Mix", "e")
        self.assertEqual(pm.get_playlist("Mix")["last_processed_index"], 5)

    def test_progress_with_a_repeated_song(self):
        pm.save_playlist("Mix", ["a", "b", "a", "c"])
        for expected, track in enumerate(["a", "b", "a", "c"], start=1):
            pm.mark_track_processed("Mix", track)
            self.assertEqual(pm.get_playlist("Mix")["last_processed_index"], expected)

    def test_starting_over_does_not_jump_to_a_later_copy(self):
        pm.save_playlist("Mix", ["a", "b", "c", "a"])
        pm.update_processed_index("Mix", 2)
        for track, left in (("a", ["c", "a"]), ("b", ["c", "a"]), ("c", ["a"]), ("a", [])):
            pm.mark_track_processed("Mix", track)
            self.assertEqual(pm.get_unprocessed_tracks("Mix"), left)

    def test_editing_keeps_progress_on_the_same_song(self):
        pm.save_playlist("Mix", list("abcdef"))
        pm.update_processed_index("Mix", 4)
        pm.save_playlist("Mix", list("acdef"))  # removed a finished song
        self.assertEqual(pm.get_unprocessed_tracks("Mix"), ["e", "f"])
        pm.save_playlist("Mix", list("xy"))     # a completely different list
        self.assertEqual(pm.get_unprocessed_tracks("Mix"), ["x", "y"])

    def test_editing_never_skips_an_unfinished_song(self):
        for old, finished, new, left in (
            ("zam", 1, "amz", "amz"),    # sorted: a and m were not done yet
            ("aba", 1, "ba", "ba"),      # the finished a was removed, the second one is still waiting
            ("abac", 3, "abacd", "cd"),  # a repeated song must not move progress back
        ):
            with self.subTest(old=old, new=new):
                pm.save_playlist("Mix", list(old))
                pm.update_processed_index("Mix", finished)
                pm.save_playlist("Mix", list(new))
                self.assertEqual(pm.get_unprocessed_tracks("Mix"), list(left))
                pm.delete_playlist("Mix")

    def test_damaged_file_is_kept(self):
        self.write("playlists_db.json", b'{"Mine": {"tracks": ["a", ')
        self.assertEqual(pm.list_playlists(), [pm.DEFAULT_PLAYLIST_NAME])
        kept = [n for n in os.listdir(TEST_DATA_DIR) if ".damaged-" in n]
        self.assertEqual(len(kept), 1)

    def test_reading_while_the_robot_saves(self):
        pm.save_playlist("Mix", [f"song {i}" for i in range(100)])
        stop = threading.Event()

        def save_all_the_time():
            while not stop.is_set():
                pm.update_processed_index("Mix", 5)

        thread = threading.Thread(target=save_all_the_time)
        thread.start()
        try:
            end = time.time() + 2
            while time.time() < end:
                self.assertEqual(len(pm.get_playlist("Mix")["tracks"]), 100)
        finally:
            stop.set()
            thread.join()


class TestRobot(CleanDataFolder):
    """Runs the real robot code with the mouse, keyboard and window checks replaced by a recorder."""

    def setUp(self):
        super().setUp()
        self.actions = []
        self.focused = True
        gui = mock.Mock(easeInOutQuad=None, FailSafeException=spotify_bot.pyautogui.FailSafeException)
        gui.moveTo.side_effect = lambda x, y, **_: self.actions.append(("move", x, y))
        gui.click.side_effect = lambda: self.actions.append(("click",))
        gui.hotkey.side_effect = lambda *keys: self.actions.append(("keys",) + keys)
        gui.press.side_effect = lambda key: self.actions.append(("keys", key))
        for name, value in {
            "pyautogui": gui,
            "START_COUNTDOWN": 0,
            "bring_spotify_to_foreground": lambda: True,
            "spotify_has_focus": lambda: self.focused,
            "type_into_field": lambda text, *_: self.actions.append(("type", text)),
        }.items():
            patcher = mock.patch.object(spotify_bot, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def robot(self, **kwargs):
        kwargs.setdefault("should_stop", lambda: False)
        return Robot(dict(FAST, **kwargs.pop("settings", {})), log=lambda msg: None, **kwargs)

    def test_mouse_mode_follows_the_8_steps(self):
        self.robot().run(MODE_MOUSE, ["Song"], "My Mix")
        moves = [a[1:] for a in self.actions if a[0] == "move"]
        self.assertEqual(moves, [(p["x"], p["y"]) for p in app_data.DEFAULT_CONFIG["coordinates"].values()])
        self.assertEqual([a[1] for a in self.actions if a[0] == "type"], ["Song", "My Mix"])
        self.assertNotIn(("keys", "enter"), self.actions)

    def test_clears_the_search_on_a_monitor_to_the_left(self):
        self.robot(coordinates={"clear_search_btn": {"x": -700, "y": 45}}).run(MODE_MOUSE, ["Song"], "My Mix")
        self.assertIn(("move", -700, 45), self.actions)

    def test_enter_setting_works_in_both_modes(self):
        for mode, expected in ((MODE_MOUSE, 1), (MODE_KEYBOARD, 2)):  # keyboard mode also confirms the playlist
            with self.subTest(mode=mode):
                self.actions.clear()
                self.robot(settings={"press_enter_after_search": True}).run(mode, ["Song"], "My Mix")
                self.assertEqual(self.actions.count(("keys", "enter")), expected)

    def test_progress_is_saved(self):
        pm.save_playlist("My Mix", ["a", "b", "c"])
        self.robot().run(MODE_MOUSE, ["a", "b"], "My Mix")
        self.assertEqual(pm.get_unprocessed_tracks("My Mix"), ["c"])

    def test_dry_run_changes_nothing(self):
        pm.save_playlist("My Mix", ["a", "b"])
        for mode in (MODE_KEYBOARD, MODE_MOUSE):
            self.robot(dry_run=True).run(mode, ["a", "b"], "My Mix")
        self.assertEqual(self.actions, [])
        self.assertEqual(pm.get_unprocessed_tracks("My Mix"), ["a", "b"])

    def test_never_types_into_another_window(self):
        self.focused = False
        for mode in (MODE_KEYBOARD, MODE_MOUSE):
            with self.subTest(mode=mode), self.assertRaises(SpotifyNotReady):
                self.robot().run(mode, ["Song"], "My Mix")
        self.assertFalse([a for a in self.actions if a[0] in ("keys", "type")])

    @mock.patch.object(Robot, "wait", lambda self, seconds: self.check_stop())
    def test_window_that_pops_up_gets_no_keys(self):
        for mode in (MODE_KEYBOARD, MODE_MOUSE):
            self.actions.clear()
            self.focused = True
            self.robot().run(mode, ["Song"], "My Mix")
            everything = list(self.actions)
            for number, action in enumerate(everything):
                if action[0] != "keys":
                    continue
                with self.subTest(mode=mode, key=action, number=number):
                    self.actions.clear()
                    with mock.patch.object(spotify_bot, "spotify_has_focus", lambda: len(self.actions) < number), \
                            self.assertRaises(SpotifyNotReady):
                        self.robot().run(mode, ["Song"], "My Mix")
                    self.assertFalse([a for a in self.actions[number:] if a[0] in ("keys", "type")])

    def test_typing_stops_when_another_window_comes_to_the_front(self):
        typed = []

        def type_slowly(text, speed, check):
            for char in text:
                check()
                typed.append(char)
                self.focused = len(typed) < 3

        with mock.patch.object(spotify_bot, "type_into_field", type_slowly), self.assertRaises(SpotifyNotReady):
            self.robot().run(MODE_MOUSE, ["Long song name"], "My Mix")
        self.assertEqual("".join(typed), "Lon")

    def test_stops_in_the_middle_of_a_song(self):
        pm.save_playlist("My Mix", ["a", "b"])
        robot = self.robot(should_stop=lambda: len(self.actions) >= 6)
        with self.assertRaises(RobotStopped):
            robot.run(MODE_MOUSE, ["a", "b"], "My Mix")
        self.assertLessEqual(len(self.actions), 6)
        self.assertEqual(pm.get_unprocessed_tracks("My Mix"), ["a", "b"])

    def test_song_counts_when_stopped_while_clearing_the_search(self):
        row = app_data.DEFAULT_CONFIG["coordinates"]["searched_playlist_item"]
        chosen = {
            MODE_MOUSE: [("move", row["x"], row["y"]), ("click",)],
            MODE_KEYBOARD: [("type", "My Mix"), ("keys", "enter")],
        }
        for mode, last_actions in chosen.items():
            with self.subTest(mode=mode):
                pm.save_playlist("My Mix", ["a", "b"])
                pm.update_processed_index("My Mix", 0)
                self.actions.clear()
                robot = self.robot(should_stop=lambda: self.actions[-2:] == last_actions)
                with self.assertRaises(RobotStopped):
                    robot.run(mode, ["a", "b"], "My Mix")
                self.assertEqual(pm.get_unprocessed_tracks("My Mix"), ["b"])

    def test_wait_reacts_quickly_to_stop(self):
        start = time.monotonic()
        with self.assertRaises(RobotStopped):
            self.robot(should_stop=lambda: time.monotonic() - start > 0.1).wait(10)
        self.assertLess(time.monotonic() - start, 1)

    def test_corner_stop_knows_every_monitor(self):
        self.assertIn((0, 0), spotify_bot.screen_corners())  # the main monitor always starts there
        both = [(0, 0), (0, 1079), (1919, 0), (1919, 1079), (-1280, 0), (-1280, 1023), (-1, 0), (-1, 1023)]
        with mock.patch.object(spotify_bot, "screen_corners", lambda: both):
            self.robot().run(MODE_MOUSE, ["Song"], "My Mix")
        self.assertEqual(spotify_bot.pyautogui.FAILSAFE_POINTS, both)

    def test_own_escape_key_is_not_an_emergency_stop(self):
        robot = self.robot()
        with mock.patch.object(spotify_bot, "is_key_down", lambda key: True):
            self.assertTrue(robot.escape_pressed())
            seen = []
            spotify_bot.pyautogui.press.side_effect = lambda key: seen.append(robot.escape_pressed())
            robot._press_escape()
            self.assertEqual(seen, [False])

    def test_short_escape_press_stops_the_command_line(self):
        pm.save_playlist("My Mix", ["a", "b"])
        held = threading.Event()

        def move(x, y, **_):
            self.actions.append(("move", x, y))
            if len(self.actions) == 1:  # ESC goes down and up again while the mouse is moving
                held.set()
                time.sleep(0.1)
                held.clear()

        spotify_bot.pyautogui.moveTo.side_effect = move
        config = {"settings": FAST, "coordinates": {}}
        with mock.patch.object(spotify_bot, "is_key_down", lambda key: held.is_set()), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertFalse(spotify_bot.run_from_terminal(MODE_MOUSE, ["a", "b"], "My Mix", config))
        self.assertIn("Stopped by you after 0 of 2 songs", output.getvalue())
        self.assertEqual(len(self.actions), 1)


class TestTyping(unittest.TestCase):
    def test_emoji_is_sent_as_two_units(self):
        self.assertEqual(spotify_bot.utf16_units("a"), [0x61])
        self.assertEqual(spotify_bot.utf16_units("پ"), [0x67E])
        self.assertEqual(spotify_bot.utf16_units("💜"), [0xD83D, 0xDC9C])

    def test_pastes_the_rest_when_windows_blocks_typing(self):
        with mock.patch.object(spotify_bot, "_send_char", side_effect=[True, False]), \
                mock.patch.object(spotify_bot, "pyperclip") as clipboard, \
                mock.patch.object(spotify_bot, "pyautogui") as gui:
            spotify_bot.type_into_field("abc", speed=50)
        clipboard.copy.assert_called_once_with("bc")
        gui.hotkey.assert_called_once_with("ctrl", "v")


class TestCommandLine(CleanDataFolder):
    def test_unreadable_track_list_is_reported(self):
        for path in (TEST_DATA_DIR, os.path.join(TEST_DATA_DIR, "missing.txt")):  # a folder, and no file at all
            with self.subTest(path=path), mock.patch("builtins.print") as output, \
                    mock.patch("sys.argv", ["spotify_bot.py", "--mode", "1", "--dry-run", "--tracks", path]):
                self.assertEqual(spotify_bot.main(), 1)
                self.assertIn("Could not read the track list", output.call_args[0][0])


class TestWindow(CleanDataFolder):
    """Opens the real window off screen and uses it like a person would."""

    def setUp(self):
        super().setUp()
        self.dialogs = []
        self.answer = True

        def dialog(title, text="", **_):
            self.dialogs.append(title)
            return self.answer

        for name in ("showinfo", "showwarning", "showerror", "askyesno", "askyesnocancel"):
            patcher = mock.patch.object(gui_app.messagebox, name, dialog)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.app = gui_app.SpotifyBotGUI()
        self.app.withdraw()
        self.addCleanup(self.app.on_close)

    def type_songs(self, *songs):
        self.app.track_textbox.delete("1.0", "end")
        self.app.track_textbox.insert("end", "\n".join(songs))

    def run_until_finished(self, seconds=15):
        end = time.time() + seconds
        while str(self.app.btn_start["state"]) == "disabled" and time.time() < end:
            self.app.update()
            time.sleep(0.005)
        self.assertEqual(str(self.app.btn_start["state"]), "normal")

    def test_dry_run_from_start_to_finish(self):
        pm.save_playlist("My Mix", ["a", "b", "c"])
        self.app.playlist_var.set("My Mix")
        self.type_songs("a", "b", "c")
        self.app.dry_run_var.set(True)
        self.app.start_automation()
        self.run_until_finished()
        self.assertEqual(self.dialogs, ["Done"])
        self.assertEqual(self.app.progress_bar["value"], 3)
        self.assertEqual(pm.get_unprocessed_tracks("My Mix"), ["a", "b", "c"])

    def test_stop_button(self):
        self.app.dry_run_var.set(True)
        self.app.start_automation()
        self.app.after(300, self.app.stop_automation)
        self.run_until_finished()
        self.assertLess(self.app.progress_bar["value"], 110)
        self.assertIn("Robot stopped", self.app.log_text.get("1.0", "end"))

    def test_escape_still_stops_after_a_failed_update(self):
        self.app.dry_run_var.set(True)
        with mock.patch.object(gui_app.playlist_manager, "get_playlist", side_effect=PermissionError("file is locked")), \
                mock.patch.object(self.app, "report_callback_exception", lambda *_: None):
            self.app.start_automation()
            end = time.time() + 5
            while self.app.progress_bar["value"] < 2 and time.time() < end:
                self.app.update()
        with mock.patch.object(spotify_bot, "is_key_down", lambda key: True):
            self.run_until_finished()
        self.assertLess(self.app.progress_bar["value"], 110)
        self.assertIn("file is locked", self.app.log_text.get("1.0", "end"))

    def test_mouse_mode_needs_calibrated_positions(self):
        self.app.start_automation()
        self.assertFalse(self.app.is_running())
        self.assertEqual(self.dialogs, ["Set the Positions First"])

    def test_one_position_is_not_enough_to_start(self):
        self.app.coord_vars["search_bar"][0].set("1194")
        with mock.patch.object(gui_app.threading, "Thread") as thread:
            self.app.start_automation()
        self.assertFalse(thread.called)
        self.assertEqual(self.dialogs, ["Set the Positions First"])

    def test_wrong_number_is_reported_and_not_saved(self):
        self.app.coord_vars["search_bar"][0].set("12a")
        self.app.save_configuration()
        self.assertEqual(self.dialogs, ["Check the Numbers"])
        self.assertFalse(os.path.exists(app_data.CONFIG_PATH))

    def test_positions_and_enter_setting_are_saved(self):
        self.app.coord_vars["search_bar"][0].set("1194")
        self.app.press_enter_var.set(True)
        self.app.save_configuration()
        saved = app_data.load_config()
        self.assertEqual(saved["coordinates"]["search_bar"]["x"], 1194)
        self.assertTrue(saved["settings"]["press_enter_after_search"])

    def test_unreadable_track_file_does_not_start(self):
        self.app.switch_input_mode("file")
        self.app.track_file_var.set(TEST_DATA_DIR)
        self.app.start_automation()
        self.assertEqual(self.dialogs, ["Empty Track List"])

    def test_failed_button_is_reported(self):
        self.app.playlist_var.set("My Mix")
        self.type_songs("a")
        self.app.after(0, self.app.save_current_to_memory)
        with mock.patch.object(gui_app.playlist_manager, "save_playlists_db", side_effect=PermissionError("file is locked")), \
                mock.patch.object(gui_app.tk.Tk, "report_callback_exception"):
            self.app.update()
        self.assertEqual(self.dialogs, ["Something Went Wrong"])
        self.assertIn("file is locked", self.app.log_text.get("1.0", "end"))

    def test_saving_the_resumed_list_keeps_the_finished_songs(self):
        pm.save_playlist("My Mix", list("abcd"))
        pm.update_processed_index("My Mix", 2)
        self.app.playlist_var.set("My Mix")
        self.app.resume_unprocessed_tracks()
        self.app.save_current_to_memory()
        self.assertEqual(pm.get_playlist("My Mix")["tracks"], list("abcd"))
        self.answer = None  # Cancel
        self.type_songs("x")
        self.app.save_current_to_memory()
        self.assertEqual(pm.get_playlist("My Mix")["tracks"], list("abcd"))

    def test_library_asks_before_dropping_typed_changes(self):
        for button in ("append_clipboard", "reset_progress", "load_all_to_robot", "resume_to_robot", "on_close"):
            for answer, saved in ((True, ["typed", "a"]), (False, ["a"]), (None, ["a"])):
                with self.subTest(button=button, answer=answer):
                    pm.save_playlist("My Mix", ["a"])
                    library = gui_app.PlaylistLibraryWindow(self.app)
                    library.select_playlist_by_name("My Mix")
                    library.tracks_textbox.insert("1.0", "typed\n")
                    self.dialogs.clear()
                    self.answer = answer
                    with mock.patch.object(gui_app.pyperclip, "paste", return_value="a"):
                        getattr(library, button)()
                    self.assertEqual(self.dialogs[0], "Unsaved Changes")
                    self.assertEqual(pm.get_playlist("My Mix")["tracks"], saved)
                    if answer is None:
                        self.assertEqual(len(self.dialogs), 1)
                        self.assertIn("typed", library.tracks_textbox.get("1.0", "end"))
                    library.destroy()

    def test_library_keeps_typed_changes_when_choosing_another_playlist_is_cancelled(self):
        pm.save_playlist("My Mix", ["a"])
        library = gui_app.PlaylistLibraryWindow(self.app)
        self.addCleanup(library.destroy)
        first, second = library.pl_listbox.get(0, "end")
        library.tracks_textbox.insert("1.0", "typed\n")
        for answer, selected in ((None, first), (False, second)):
            self.answer = answer
            library.pl_listbox.selection_clear(0, "end")
            library.pl_listbox.selection_set(1)
            library.on_playlist_select()
            self.assertEqual(library.selected_playlist, selected)
            self.assertEqual(library.pl_listbox.get(library.pl_listbox.curselection()[0]), selected)
            self.assertEqual("typed" in library.tracks_textbox.get("1.0", "end"), answer is None)

    def test_library_window(self):
        pm.save_playlist("My Mix", ["a", "b"])
        library = gui_app.PlaylistLibraryWindow(self.app)
        with mock.patch.object(gui_app.simpledialog, "askstring", return_value="My Mix"):
            library.create_new_playlist()
        self.assertEqual(pm.get_playlist("My Mix")["tracks"], ["a", "b"])
        with mock.patch.object(gui_app.pyperclip, "paste", return_value="b\r\nc\r\n"):
            library.append_clipboard()
        self.assertEqual(pm.get_playlist("My Mix")["tracks"], ["a", "b", "c"])
        while pm.list_playlists():
            library.delete_selected_playlist()
        self.assertEqual(library.tracks_textbox.get("1.0", "end").strip(), "")
        library.destroy()

    def test_library_buttons_fit_on_a_scaled_screen(self):
        normal = self.app.tk.call("tk", "scaling")
        self.addCleanup(lambda: self.app.tk.call("tk", "scaling", normal))
        self.app.tk.call("tk", "scaling", 2.0)  # Windows display scale 150%
        library = gui_app.PlaylistLibraryWindow(self.app)
        self.addCleanup(library.destroy)
        library.update()
        width, height = (int(n) for n in library.geometry().split("+")[0].split("x"))
        self.assertGreaterEqual(width, min(library.winfo_reqwidth(), library.winfo_screenwidth() - 40))
        self.assertGreaterEqual(height, min(library.winfo_reqheight(), library.winfo_screenheight() - 90))

    def test_calibration_walkthrough(self):
        self.app.launch_calibrator()
        window = self.app.calibration_window
        for number in range(1, 7):
            window.capture(number * 100, number)
        self.assertFalse(window.winfo_exists())
        self.assertEqual(self.app.coord_vars["clear_search_btn"][0].get(), "600")
        self.assertEqual(app_data.load_config()["coordinates"]["search_bar"]["x"], 100)

    def test_cancelled_calibration_changes_nothing(self):
        self.app.launch_calibrator()
        self.app.calibration_window.capture(7, 7)
        self.app.calibration_window.destroy()
        self.app.update()
        self.assertEqual(self.app.coord_vars["search_bar"][0].get(), "480")


if __name__ == "__main__":
    unittest.main()
