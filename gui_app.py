"""
================================================================================
  SPOTIFY PLAYLIST AUTOMATION ROBOT — DESKTOP WINDOW
  Author: Chaos Crow & Noghte 💙
  Features:
    - Exact 8-Step Spotify Automation Process
    - Direct Visual X, Y Coordinate Input Fields for all 6 targets
    - One-Click 'Pick Position' (3s timer) for each target
    - Dual Song Input: Direct Text Box OR File Import (.txt)
    - Keyboard Shortcuts Mode & 8-Step Mouse Robot Mode
  The robot itself is in spotify_bot.py.
================================================================================
"""

import os
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from PIL import Image, ImageTk
import pyperclip
import pyautogui

import app_data
import playlist_manager
from calibrator import STEPS as CALIBRATION_STEPS, VK_F8
from spotify_bot import MODE_MOUSE, Robot, RobotStopped, SpotifyNotReady, is_key_down

ICON_ICO_PATH = os.path.join(app_data.RESOURCE_DIR, "icon.ico")
ICON_PNG_PATH = os.path.join(app_data.RESOURCE_DIR, "icon.png")

# Palette
BG_DARK = "#121212"
CARD_BG = "#181818"
CARD_BORDER = "#282828"
TEXT_WHITE = "#FFFFFF"
TEXT_MUTED = "#B3B3B3"
SPOTIFY_GREEN = "#1DB954"
SPOTIFY_GREEN_HOVER = "#1ED760"
RED_DANGER = "#E91429"

# 6 Target definitions matching user's exact workflow
TARGET_KEYS = [
    ("search_bar", "Step 1: Main Search Bar"),
    ("three_dots_more", "Step 3: 3-Dots (...) More Button"),
    ("add_to_playlist", "Step 4: 'Add to playlist' in Menu"),
    ("find_playlist_input", "Step 5: 'Find a playlist' Search Field"),
    ("searched_playlist_item", "Step 7: Searched Playlist Row"),
    ("clear_search_btn", "Step 8: Clear Search (X) Button")
]

class SpotifyBotGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Spotify Playlist Robot — Chaos Crow & Noghte 💙")
        self.configure(bg=BG_DARK)

        # Set Window Icons
        if os.path.exists(ICON_ICO_PATH):
            try:
                self.iconbitmap(ICON_ICO_PATH)
            except Exception:
                pass
        if os.path.exists(ICON_PNG_PATH):
            try:
                self.icon_img = ImageTk.PhotoImage(file=ICON_PNG_PATH)
                self.iconphoto(False, self.icon_img)
            except Exception:
                pass

        self.running_thread = None
        self.robot = None
        self.stop_requested = False
        self.pick_job = None
        self.calibration_window = None
        self.ui_queue = queue.Queue() # Work that the robot's thread hands to the window
        self.input_mode = "direct" # "direct" or "file"
        self.coord_vars = {} # {key: (x_var, y_var)}

        self.config_data = app_data.load_config()
        self.build_ui()
        self.fit_window_to_screen()
        self.load_default_tracks()
        self.refresh_saved_playlists_menu()
        self.update_playlist_memory_badge()

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.poll_job = self.after(30, self.poll)

    # ---- window and background work -------------------------------------------
    def fit_window_to_screen(self):
        """Never opens taller than the screen, so START can always be reached."""
        self.update_idletasks()
        width = max(820, self.scrollable_frame.winfo_reqwidth() + 24)
        height = min(self.scrollable_frame.winfo_reqheight(), self.winfo_screenheight() - 90)
        self.geometry(f"{width}x{height}")
        self.minsize(min(760, width), min(500, height))

    def poll(self):
        """Runs what the robot's thread asked for, and watches the ESC key."""
        while True:
            try:
                action = self.ui_queue.get_nowait()
            except queue.Empty:
                break
            try:
                action()
            except Exception as e:  # must not end this loop, because it also watches the ESC key
                self.log_message(f"[!] The window could not be updated: {e}")
        if self.is_running() and not self.stop_requested and self.robot.escape_pressed():
            self.log_message("\n[!] EMERGENCY STOP: ESC key pressed by user!")
            self.stop_requested = True
        self.poll_job = self.after(30, self.poll)

    def report_callback_exception(self, exc_type, error, traceback):
        """Tk calls this when a button fails. The app has no console, so the user has to see it here."""
        super().report_callback_exception(exc_type, error, traceback)
        self.log_message(f"[!] Something went wrong: {error}")
        messagebox.showerror("Something Went Wrong", f"That didn't work:\n{error}")

    def on_ui(self, func, *args, **kwargs):
        """Tk may only be used from the main thread, so the robot's thread calls it through here."""
        if threading.current_thread() is threading.main_thread():
            func(*args, **kwargs)
        else:
            self.ui_queue.put(lambda: func(*args, **kwargs))

    def is_running(self):
        return self.running_thread is not None and self.running_thread.is_alive()

    def on_close(self):
        self.stop_requested = True
        if self.is_running():
            self.running_thread.join(timeout=1.5)
        self.after_cancel(self.poll_job)
        self.destroy()

    # ---- settings -------------------------------------------------------------
    def read_coordinates(self):
        """Returns ({key: (x, y)}, [labels of fields that are not whole numbers])."""
        points, invalid = {}, []
        for key, label in TARGET_KEYS:
            x_var, y_var = self.coord_vars[key]
            try:
                points[key] = (int(x_var.get()), int(y_var.get()))
            except ValueError:
                invalid.append(label)
        return points, invalid

    def store_settings(self):
        """Saves settings to disk. Returns False and tells the user if that failed."""
        try:
            app_data.save_config(self.config_data)
            return True
        except OSError as e:
            self.log_message(f"[!] Error saving settings: {e}")
            messagebox.showerror("Not Saved", f"Settings could not be saved:\n{e}")
            return False

    def apply_coordinates(self, points):
        for key, (x, y) in points.items():
            self.coord_vars[key][0].set(str(x))
            self.coord_vars[key][1].set(str(y))
            self.config_data["coordinates"][key].update(x=x, y=y)
        return self.store_settings()

    def save_configuration(self):
        points, invalid = self.read_coordinates()
        if invalid:
            messagebox.showerror("Check the Numbers", "X and Y must be whole numbers for:\n\n" + "\n".join(invalid))
            return
        self.config_data["settings"]["speed_multiplier"] = round(self.speed_var.get(), 2)
        self.config_data["settings"]["press_enter_after_search"] = bool(self.press_enter_var.get())
        if self.apply_coordinates(points):
            self.log_message("[OK] Coordinates & Settings saved successfully!")
            messagebox.showinfo("Saved", "Screen coordinates & settings saved successfully!")

    def build_ui(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Horizontal.TProgressbar", background=SPOTIFY_GREEN, troughcolor="#282828")

        # Scrollable container or main canvas
        main_canvas = tk.Canvas(self, bg=BG_DARK, highlightthickness=0)
        v_scroll = ttk.Scrollbar(self, orient="vertical", command=main_canvas.yview)
        self.scrollable_frame = tk.Frame(main_canvas, bg=BG_DARK)

        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: main_canvas.configure(scrollregion=main_canvas.bbox("all"))
        )

        frame_id = main_canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        main_canvas.bind("<Configure>", lambda e: main_canvas.itemconfigure(frame_id, width=e.width))
        main_canvas.configure(yscrollcommand=v_scroll.set)

        def on_mouse_wheel(event):
            # Text boxes scroll themselves, and other windows are not ours to scroll
            hovered = self.winfo_containing(event.x_root, event.y_root)
            if hovered is None or hovered.winfo_toplevel() is not self or isinstance(hovered, tk.Text):
                return
            if self.scrollable_frame.winfo_height() > main_canvas.winfo_height():
                main_canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
        self.bind_all("<MouseWheel>", on_mouse_wheel)

        v_scroll.pack(side="right", fill="y")
        main_canvas.pack(side="left", fill="both", expand=True)

        # 1. Header Frame
        header = tk.Frame(self.scrollable_frame, bg=BG_DARK, pady=10)
        header.pack(fill="x", padx=20)

        if os.path.exists(ICON_PNG_PATH):
            try:
                pil_img = Image.open(ICON_PNG_PATH).resize((54, 54), Image.Resampling.LANCZOS)
                self.header_logo = ImageTk.PhotoImage(pil_img)
                logo_label = tk.Label(header, image=self.header_logo, bg=BG_DARK)
                logo_label.pack(side="left", padx=(0, 12))
            except Exception:
                pass

        header_text_frame = tk.Frame(header, bg=BG_DARK)
        header_text_frame.pack(side="left", fill="both")

        title_lbl = tk.Label(header_text_frame, text="Spotify Playlist Automation Robot", font=("Segoe UI", 16, "bold"), fg=TEXT_WHITE, bg=BG_DARK)
        title_lbl.pack(anchor="w")

        sub_lbl = tk.Label(header_text_frame, text="Exact 8-Step Automation • Visual Coordinate Mapping • Dual Input", font=("Segoe UI", 9), fg=TEXT_MUTED, bg=BG_DARK)
        sub_lbl.pack(anchor="w")

        # 2. Main Config Card (Playlist & Song Input)
        card1 = tk.Frame(self.scrollable_frame, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1, padx=16, pady=12)
        card1.pack(fill="x", padx=20, pady=(0, 10))

        # Playlist Header Row (Title on Left, Library Manager button on Right)
        p_hdr = tk.Frame(card1, bg=CARD_BG)
        p_hdr.pack(fill="x", pady=(0, 4))

        lbl_p = tk.Label(p_hdr, text="Target Playlist Name in Spotify:", font=("Segoe UI", 10, "bold"), fg=TEXT_WHITE, bg=CARD_BG)
        lbl_p.pack(side="left")

        btn_open_lib = tk.Button(p_hdr, text="📚 Playlist Library Manager", font=("Segoe UI", 8, "bold"), bg="#282828", fg=SPOTIFY_GREEN, activebackground="#383838", activeforeground=SPOTIFY_GREEN_HOVER, relief="flat", padx=8, pady=2, cursor="hand2", command=self.open_library_manager)
        btn_open_lib.pack(side="right")

        # Playlist Input & Actions Row
        p_input_row = tk.Frame(card1, bg=CARD_BG)
        p_input_row.pack(fill="x", pady=(0, 4))

        self.playlist_var = tk.StringVar(value="Late Night Intimacy")
        self.playlist_entry = tk.Entry(p_input_row, textvariable=self.playlist_var, font=("Segoe UI", 10), bg="#282828", fg=TEXT_WHITE, insertbackground=TEXT_WHITE, relief="flat", highlightthickness=1, highlightbackground="#3e3e3e")
        self.playlist_entry.pack(side="left", fill="x", expand=True, ipady=3)
        self.playlist_entry.bind("<KeyRelease>", lambda e: self.update_playlist_memory_badge())

        # Saved Playlists Dropdown Menu Button
        self.btn_saved_dropdown = tk.Menubutton(p_input_row, text="📚 Saved ▾", font=("Segoe UI", 8, "bold"), bg="#333333", fg=TEXT_WHITE, activebackground="#444444", relief="flat", padx=8)
        self.saved_menu = tk.Menu(self.btn_saved_dropdown, tearoff=0, bg="#202020", fg=TEXT_WHITE, activebackground=SPOTIFY_GREEN, activeforeground="#000000")
        self.btn_saved_dropdown["menu"] = self.saved_menu
        self.btn_saved_dropdown.pack(side="left", padx=(5, 0))

        # Save to Memory button
        btn_save_mem = tk.Button(p_input_row, text="💾 Save to Memory", font=("Segoe UI", 8), bg="#282828", fg=TEXT_WHITE, activebackground="#383838", relief="flat", padx=8, cursor="hand2", command=self.save_current_to_memory)
        btn_save_mem.pack(side="left", padx=(5, 0))

        # Playlist Memory Status Badge & Quick Actions Row
        p_badge_row = tk.Frame(card1, bg=CARD_BG)
        p_badge_row.pack(fill="x", pady=(0, 8))

        self.playlist_memory_badge = tk.Label(p_badge_row, text="💾 Memory: Late Night Intimacy", font=("Segoe UI", 8), fg=SPOTIFY_GREEN, bg=CARD_BG)
        self.playlist_memory_badge.pack(side="left")

        # Quick action buttons on right of badge
        self.btn_copy_tracks = tk.Button(p_badge_row, text="📋 Copy All Songs", font=("Segoe UI", 8), bg="#282828", fg=TEXT_MUTED, activebackground="#383838", activeforeground=TEXT_WHITE, relief="flat", padx=6, pady=1, cursor="hand2", command=self.copy_all_tracks_to_clipboard)
        self.btn_copy_tracks.pack(side="right", padx=(4, 0))

        self.btn_resume_tracks = tk.Button(p_badge_row, text="⏩ Resume (#1+)", font=("Segoe UI", 8), bg="#282828", fg=TEXT_MUTED, activebackground="#383838", activeforeground=TEXT_WHITE, relief="flat", padx=6, pady=1, cursor="hand2", command=self.resume_unprocessed_tracks)
        self.btn_resume_tracks.pack(side="right")

        # Segmented Input Method Switcher
        tab_btn_frame = tk.Frame(card1, bg=CARD_BG)
        tab_btn_frame.pack(fill="x", pady=(0, 6))

        self.btn_tab_direct = tk.Button(tab_btn_frame, text="📝  Type / Paste Song List", font=("Segoe UI", 9, "bold"), bg=SPOTIFY_GREEN, fg="#000000", activebackground=SPOTIFY_GREEN_HOVER, relief="flat", padx=12, pady=4, cursor="hand2", command=lambda: self.switch_input_mode("direct"))
        self.btn_tab_direct.pack(side="left", padx=(0, 8))

        self.btn_tab_file = tk.Button(tab_btn_frame, text="📁  Load from .txt File", font=("Segoe UI", 9), bg="#282828", fg=TEXT_MUTED, activebackground="#383838", activeforeground=TEXT_WHITE, relief="flat", padx=12, pady=4, cursor="hand2", command=lambda: self.switch_input_mode("file"))
        self.btn_tab_file.pack(side="left")

        # Container for the two input frames
        self.input_container = tk.Frame(card1, bg=CARD_BG)
        self.input_container.pack(fill="x")

        # A) Direct Text Input Frame
        self.frame_direct_input = tk.Frame(self.input_container, bg=CARD_BG)
        self.frame_direct_input.pack(fill="x")

        box_label_frame = tk.Frame(self.frame_direct_input, bg=CARD_BG)
        box_label_frame.pack(fill="x", pady=(0, 3))

        lbl_box = tk.Label(box_label_frame, text="Song titles (one per line):", font=("Segoe UI", 8), fg=TEXT_MUTED, bg=CARD_BG)
        lbl_box.pack(side="left")

        self.direct_count_lbl = tk.Label(box_label_frame, text="Tracks: 0", font=("Segoe UI", 8, "bold"), fg=SPOTIFY_GREEN, bg=CARD_BG)
        self.direct_count_lbl.pack(side="right")

        text_scroll_frame = tk.Frame(self.frame_direct_input, bg=CARD_BG)
        text_scroll_frame.pack(fill="x")

        self.track_textbox = tk.Text(text_scroll_frame, bg="#0d0d0d", fg="#ffffff", font=("Consolas", 9), wrap="none", relief="flat", height=5, padx=6, pady=4, insertbackground="#ffffff", highlightthickness=1, highlightbackground="#3e3e3e")
        self.track_textbox.pack(side="left", fill="both", expand=True)
        self.track_textbox.bind("<KeyRelease>", lambda e: self.update_direct_track_count())

        tb_scroll = ttk.Scrollbar(text_scroll_frame, command=self.track_textbox.yview)
        self.track_textbox.configure(yscrollcommand=tb_scroll.set)
        tb_scroll.pack(side="right", fill="y")

        tb_toolbar = tk.Frame(self.frame_direct_input, bg=CARD_BG)
        tb_toolbar.pack(fill="x", pady=(4, 0))

        btn_paste = tk.Button(tb_toolbar, text="📋 Paste Clipboard", font=("Segoe UI", 8), bg="#333333", fg=TEXT_WHITE, relief="flat", padx=8, pady=2, command=self.paste_to_textbox)
        btn_paste.pack(side="left", padx=(0, 5))

        btn_copy_tb = tk.Button(tb_toolbar, text="📋 Copy All Songs", font=("Segoe UI", 8), bg="#333333", fg=TEXT_WHITE, relief="flat", padx=8, pady=2, command=self.copy_all_tracks_to_clipboard)
        btn_copy_tb.pack(side="left", padx=(0, 5))

        btn_reload = tk.Button(tb_toolbar, text="✨ Load 110 Masterlist", font=("Segoe UI", 8), bg="#282828", fg=TEXT_MUTED, relief="flat", padx=8, pady=2, command=self.load_default_tracks)
        btn_reload.pack(side="left", padx=(0, 5))

        btn_save_pl = tk.Button(tb_toolbar, text="💾 Save to Memory", font=("Segoe UI", 8), bg="#282828", fg=SPOTIFY_GREEN, relief="flat", padx=8, pady=2, command=self.save_current_to_memory)
        btn_save_pl.pack(side="left", padx=(0, 5))

        btn_clear = tk.Button(tb_toolbar, text="🗑 Clear", font=("Segoe UI", 8), bg="#282828", fg="#ff5555", relief="flat", padx=6, pady=2, command=self.clear_textbox)
        btn_clear.pack(side="left")

        # B) File Input Frame
        self.frame_file_input = tk.Frame(self.input_container, bg=CARD_BG)

        f_row = tk.Frame(self.frame_file_input, bg=CARD_BG)
        f_row.pack(fill="x", pady=(0, 4))

        self.track_file_var = tk.StringVar(value=app_data.DEFAULT_TRACKS_PATH)
        self.track_entry = tk.Entry(f_row, textvariable=self.track_file_var, font=("Segoe UI", 9), bg="#282828", fg=TEXT_WHITE, insertbackground=TEXT_WHITE, relief="flat", highlightthickness=1, highlightbackground="#3e3e3e")
        self.track_entry.pack(side="left", fill="x", expand=True, ipady=3)
        self.track_entry.bind("<KeyRelease>", lambda e: self.update_file_track_count())

        btn_browse = tk.Button(f_row, text="Browse...", font=("Segoe UI", 8, "bold"), bg="#333333", fg=TEXT_WHITE, relief="flat", padx=10, command=self.browse_tracks)
        btn_browse.pack(side="left", padx=(6, 0))

        self.file_count_lbl = tk.Label(self.frame_file_input, text="Tracks in File: 0", font=("Segoe UI", 8), fg=SPOTIFY_GREEN, bg=CARD_BG)
        self.file_count_lbl.pack(anchor="w", pady=(2, 0))

        # 3. Mode Selection Card
        card2 = tk.Frame(self.scrollable_frame, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1, padx=16, pady=10)
        card2.pack(fill="x", padx=20, pady=(0, 10))

        lbl_mode = tk.Label(card2, text="Automation Mode:", font=("Segoe UI", 10, "bold"), fg=TEXT_WHITE, bg=CARD_BG)
        lbl_mode.pack(anchor="w", pady=(0, 4))

        self.mode_var = tk.IntVar(value=2) # Default to user's requested Coordinate mode

        r2 = tk.Radiobutton(card2, text="Mode 2: Exact 8-Step Coordinate Mouse Robot (Uses below X, Y coordinates)",
                            variable=self.mode_var, value=2, font=("Segoe UI", 9, "bold"), fg=TEXT_WHITE, bg=CARD_BG, selectcolor="#282828", activebackground=CARD_BG, activeforeground=TEXT_WHITE)
        r2.pack(anchor="w", pady=1)

        r1 = tk.Radiobutton(card2, text="Mode 1: Resilient Keyboard Shortcuts (Ctrl+L & Context Menu — resolution independent)",
                            variable=self.mode_var, value=1, font=("Segoe UI", 9), fg=TEXT_MUTED, bg=CARD_BG, selectcolor="#282828", activebackground=CARD_BG, activeforeground=TEXT_WHITE)
        r1.pack(anchor="w", pady=1)

        self.dry_run_var = tk.BooleanVar(value=False)
        chk_dry = tk.Checkbutton(card2, text="Dry-Run Simulation Mode (Simulate without moving mouse or touching Spotify)",
                                variable=self.dry_run_var, font=("Segoe UI", 8, "italic"), fg=TEXT_MUTED, bg=CARD_BG, selectcolor="#282828", activebackground=CARD_BG, activeforeground=TEXT_WHITE)
        chk_dry.pack(anchor="w", pady=(4, 2))

        self.press_enter_var = tk.BooleanVar(value=bool(self.config_data["settings"].get("press_enter_after_search", False)))
        chk_enter = tk.Checkbutton(card2, text="⏎ Press ENTER key after typing song in Search Bar (تایید سرچ با فشردن کلید اینتر)",
                                   variable=self.press_enter_var, font=("Segoe UI", 8), fg=TEXT_WHITE, bg=CARD_BG, selectcolor="#282828", activebackground=CARD_BG, activeforeground=TEXT_WHITE, command=self.on_press_enter_toggle)
        chk_enter.pack(anchor="w", pady=(0, 6))

        # Speed Multiplier Control
        speed_box = tk.Frame(card2, bg="#1e1e1e", highlightbackground="#333333", highlightthickness=1, padx=12, pady=8)
        speed_box.pack(fill="x", pady=(4, 2))

        speed_hdr = tk.Frame(speed_box, bg="#1e1e1e")
        speed_hdr.pack(fill="x", pady=(0, 4))

        lbl_speed_title = tk.Label(speed_hdr, text="⚡ Robot Automation Speed Multiplier:", font=("Segoe UI", 9, "bold"), fg=TEXT_WHITE, bg="#1e1e1e")
        lbl_speed_title.pack(side="left")

        initial_speed = float(self.config_data["settings"].get("speed_multiplier", 1.5))
        self.speed_var = tk.DoubleVar(value=initial_speed)

        self.speed_val_lbl = tk.Label(speed_hdr, text=f"⚡ {initial_speed:.1f}x", font=("Segoe UI", 9, "bold"), fg=SPOTIFY_GREEN, bg="#1e1e1e")
        self.speed_val_lbl.pack(side="right")

        # Speed Slider
        self.speed_slider = ttk.Scale(speed_box, from_=1.0, to=3.5, orient="horizontal", variable=self.speed_var, command=self.on_speed_slider_change)
        self.speed_slider.pack(fill="x", pady=(2, 6))

        # Quick Preset Buttons
        preset_frame = tk.Frame(speed_box, bg="#1e1e1e")
        preset_frame.pack(fill="x")

        self.preset_buttons = {}
        presets = [
            (1.0, "1.0x Normal"),
            (1.5, "1.5x Fast"),
            (2.0, "2.0x Turbo"),
            (2.5, "2.5x Super"),
            (3.0, "3.0x Ultra")
        ]
        for p_val, p_lbl in presets:
            btn = tk.Button(preset_frame, text=p_lbl, font=("Segoe UI", 8), bg="#282828", fg=TEXT_MUTED, activebackground="#383838", activeforeground=TEXT_WHITE, relief="flat", padx=8, pady=2, cursor="hand2", command=lambda v=p_val: self.set_speed_preset(v))
            btn.pack(side="left", padx=(0, 6))
            self.preset_buttons[p_val] = btn

        self.update_speed_label(initial_speed)

        # 4. EXACT VISUAL COORDINATES CARD (Matches the 6 targets for the 8-step flow)
        card_coords = tk.Frame(self.scrollable_frame, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1, padx=16, pady=12)
        card_coords.pack(fill="x", padx=20, pady=(0, 10))

        coord_hdr = tk.Frame(card_coords, bg=CARD_BG)
        coord_hdr.pack(fill="x", pady=(0, 8))

        lbl_c_title = tk.Label(coord_hdr, text="🎯 Calibrated Coordinates (X, Y Screen Positions for Mode 2):", font=("Segoe UI", 10, "bold"), fg=TEXT_WHITE, bg=CARD_BG)
        lbl_c_title.pack(side="left")

        btn_save_coords = tk.Button(coord_hdr, text="💾 Save Coordinates", font=("Segoe UI", 8, "bold"), bg=SPOTIFY_GREEN, fg="#000000", relief="flat", padx=10, pady=2, command=self.save_configuration)
        btn_save_coords.pack(side="right")

        btn_run_calib = tk.Button(coord_hdr, text="🎯 6-Step Walkthrough", font=("Segoe UI", 8), bg="#333333", fg=TEXT_WHITE, relief="flat", padx=8, pady=2, command=self.launch_calibrator)
        btn_run_calib.pack(side="right", padx=(0, 6))

        # Table of 6 coordinates
        coords_data = self.config_data["coordinates"]
        table_frame = tk.Frame(card_coords, bg=CARD_BG)
        table_frame.pack(fill="x")

        for idx, (key, label_text) in enumerate(TARGET_KEYS):
            row_frame = tk.Frame(table_frame, bg=CARD_BG, pady=2)
            row_frame.pack(fill="x")

            lbl = tk.Label(row_frame, text=label_text, font=("Segoe UI", 9), fg=TEXT_WHITE, bg=CARD_BG, width=32, anchor="w")
            lbl.pack(side="left")

            init_x = coords_data.get(key, {}).get("x", 0)
            init_y = coords_data.get(key, {}).get("y", 0)

            x_var = tk.StringVar(value=str(init_x))
            y_var = tk.StringVar(value=str(init_y))
            self.coord_vars[key] = (x_var, y_var)

            lbl_x = tk.Label(row_frame, text="X:", font=("Segoe UI", 8, "bold"), fg=TEXT_MUTED, bg=CARD_BG)
            lbl_x.pack(side="left", padx=(5, 2))

            ent_x = tk.Entry(row_frame, textvariable=x_var, width=6, font=("Consolas", 9), bg="#282828", fg=TEXT_WHITE, insertbackground=TEXT_WHITE, relief="flat", justify="center")
            ent_x.pack(side="left", padx=(0, 8))

            lbl_y = tk.Label(row_frame, text="Y:", font=("Segoe UI", 8, "bold"), fg=TEXT_MUTED, bg=CARD_BG)
            lbl_y.pack(side="left", padx=(0, 2))

            ent_y = tk.Entry(row_frame, textvariable=y_var, width=6, font=("Consolas", 9), bg="#282828", fg=TEXT_WHITE, insertbackground=TEXT_WHITE, relief="flat", justify="center")
            ent_y.pack(side="left", padx=(0, 10))

            btn_pick = tk.Button(row_frame, text="📍 Pick (3s)", font=("Segoe UI", 8), bg="#333333", fg=TEXT_MUTED, activebackground="#444444", relief="flat", padx=6, command=lambda k=key: self.pick_single_coord(k))
            btn_pick.pack(side="left")

        # 5. Action Buttons Frame
        btn_frame = tk.Frame(self.scrollable_frame, bg=BG_DARK)
        btn_frame.pack(fill="x", padx=20, pady=(0, 10))

        self.btn_start = tk.Button(btn_frame, text="▶  START 8-STEP ROBOT", font=("Segoe UI", 11, "bold"), bg=SPOTIFY_GREEN, fg="#000000", activebackground=SPOTIFY_GREEN_HOVER, relief="flat", pady=9, cursor="hand2", command=self.start_automation)
        self.btn_start.pack(side="left", fill="x", expand=True, padx=(0, 10))

        self.btn_stop = tk.Button(btn_frame, text="⏹  STOP", font=("Segoe UI", 10, "bold"), bg="#333333", fg=TEXT_MUTED, relief="flat", pady=9, state="disabled", command=self.stop_automation)
        self.btn_stop.pack(side="left")

        # 6. Progress and Log Console
        log_card = tk.Frame(self.scrollable_frame, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1, padx=15, pady=8)
        log_card.pack(fill="both", expand=True, padx=20, pady=(0, 15))

        log_hdr = tk.Frame(log_card, bg=CARD_BG)
        log_hdr.pack(fill="x", pady=(0, 4))

        lbl_log = tk.Label(log_hdr, text="Status & Live Logs:", font=("Segoe UI", 8, "bold"), fg=TEXT_MUTED, bg=CARD_BG)
        lbl_log.pack(side="left")

        lbl_failsafe = tk.Label(log_hdr, text="⚠️ Fail-Safe: Flick mouse to corner or press [ESC]", font=("Segoe UI", 8), fg="#FF8800", bg=CARD_BG)
        lbl_failsafe.pack(side="right")

        self.progress_bar = ttk.Progressbar(log_card, style="Horizontal.TProgressbar", mode="determinate")
        self.progress_bar.pack(fill="x", pady=(0, 6))

        log_box = tk.Frame(log_card, bg=CARD_BG)
        log_box.pack(fill="both", expand=True)

        self.log_text = tk.Text(log_box, bg="#0d0d0d", fg="#e0e0e0", font=("Consolas", 9), wrap="word", relief="flat", height=7, padx=6, pady=4)

        scrollbar = ttk.Scrollbar(log_box, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.log_text.pack(side="left", fill="both", expand=True)

        self.log_message(f"Spotify Automation Robot v{app_data.VERSION} (Exact 8-Step Flow) Ready.")
        self.log_message("All 6 coordinate fields are available above for direct typing or picking!")

    def on_speed_slider_change(self, val):
        self.update_speed_label(round(float(val), 1))

    def set_speed_preset(self, val):
        self.speed_var.set(val)
        self.update_speed_label(val)

    def update_speed_label(self, speed):
        self.config_data["settings"]["speed_multiplier"] = speed # Also changes the speed of a running robot
        if speed <= 1.1:
            desc = "Normal (Paced)"
        elif speed <= 1.6:
            desc = "Fast (Recommended)"
        elif speed <= 2.2:
            desc = "Turbo (Rapid)"
        elif speed <= 2.8:
            desc = "Super Fast"
        else:
            desc = "Ultra Fast"
        self.speed_val_lbl.config(text=f"⚡ {speed:.1f}x — {desc}")
        for p_val, btn in self.preset_buttons.items():
            if abs(p_val - speed) < 0.05:
                btn.config(bg=SPOTIFY_GREEN, fg="#000000", font=("Segoe UI", 8, "bold"))
            else:
                btn.config(bg="#282828", fg=TEXT_MUTED, font=("Segoe UI", 8))

    def pick_single_coord(self, key, seconds=3):
        """Gives the user 3 seconds to hover over a target in Spotify, then saves the position."""
        if self.pick_job:
            self.after_cancel(self.pick_job)
            self.pick_job = None
        if seconds > 0:
            self.log_message(f"[*] Hover mouse over {key} in Spotify! Capturing in {seconds}s...")
            self.pick_job = self.after(1000, self.pick_single_coord, key, seconds - 1)
            return
        x, y = pyautogui.position()
        if self.apply_coordinates({key: (x, y)}):
            self.log_message(f"[CAPTURED] {key} -> X: {x}, Y: {y}")

    def switch_input_mode(self, mode):
        self.input_mode = mode
        if mode == "direct":
            self.btn_tab_direct.config(bg=SPOTIFY_GREEN, fg="#000000", font=("Segoe UI", 9, "bold"))
            self.btn_tab_file.config(bg="#282828", fg=TEXT_MUTED, font=("Segoe UI", 9))
            self.frame_file_input.pack_forget()
            self.frame_direct_input.pack(fill="x")
            self.update_direct_track_count()
        else:
            self.btn_tab_file.config(bg=SPOTIFY_GREEN, fg="#000000", font=("Segoe UI", 9, "bold"))
            self.btn_tab_direct.config(bg="#282828", fg=TEXT_MUTED, font=("Segoe UI", 9))
            self.frame_direct_input.pack_forget()
            self.frame_file_input.pack(fill="x")
            self.update_file_track_count()

    def paste_to_textbox(self):
        try:
            content = pyperclip.paste()
            if content:
                self.track_textbox.delete("1.0", tk.END)
                self.track_textbox.insert(tk.END, content.strip())
                self.update_direct_track_count()
                self.log_message("[*] Pasted tracks list from clipboard.")
            else:
                messagebox.showinfo("Clipboard", "Clipboard is empty.")
        except Exception as e:
            messagebox.showerror("Error", f"Could not paste: {e}")

    def clear_textbox(self):
        self.track_textbox.delete("1.0", tk.END)
        self.update_direct_track_count()

    def load_default_tracks(self):
        try:
            content = app_data.read_text_file(app_data.DEFAULT_TRACKS_PATH).strip()
        except OSError as e:
            self.log_message(f"[!] Error loading tracks: {e}")
            return
        self.track_textbox.delete("1.0", tk.END)
        self.track_textbox.insert(tk.END, content)
        self.update_direct_track_count()
        self.update_file_track_count()
        self.log_message(f"[*] {len(app_data.parse_tracks(content))}-Song Masterlist loaded.")

    def update_direct_track_count(self):
        tracks = app_data.parse_tracks(self.track_textbox.get("1.0", tk.END))
        self.direct_count_lbl.config(text=f"Tracks: {len(tracks)}")

    def update_file_track_count(self):
        path = self.track_file_var.get().strip()
        if not os.path.isfile(path):
            self.file_count_lbl.config(text="File not found.")
            return
        try:
            self.file_count_lbl.config(text=f"Tracks in File: {len(app_data.read_tracks_file(path))}")
        except OSError:
            self.file_count_lbl.config(text="Error reading file.")

    def browse_tracks(self):
        f = filedialog.askopenfilename(title="Select Tracks List File", filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")])
        if f:
            self.track_file_var.set(f)
            self.update_file_track_count()

    def log_message(self, msg):
        self.log_text.insert(tk.END, msg + "\n")
        self.log_text.see(tk.END)

    def launch_calibrator(self):
        if self.is_running():
            messagebox.showwarning("Robot Is Running", "Stop the robot before calibrating.")
        elif self.calibration_window and self.calibration_window.winfo_exists():
            self.calibration_window.lift()
        else:
            self.calibration_window = CalibrationWindow(self)

    def get_tracks_to_process(self):
        if self.input_mode == "direct":
            return app_data.parse_tracks(self.track_textbox.get("1.0", tk.END))
        path = self.track_file_var.get().strip()
        try:
            return app_data.read_tracks_file(path)
        except OSError as e:
            self.log_message(f"[!] Could not read the track list file: {e}")
            return []

    def start_automation(self):
        if self.is_running():
            return
        if self.calibration_window and self.calibration_window.winfo_exists():
            messagebox.showwarning("Calibration Is Open", "Finish or close the 6-step walkthrough first.")
            return

        playlist = self.playlist_var.get().strip()
        if not playlist:
            messagebox.showwarning("Missing Playlist", "Please enter the Target Playlist Name.")
            return

        tracks = self.get_tracks_to_process()
        if not tracks:
            messagebox.showwarning("Empty Track List", "No songs found. Check the text box or the selected file.")
            return

        mode = self.mode_var.get()
        dry_run = self.dry_run_var.get()
        points, invalid = self.read_coordinates()
        coords = {key: {"x": x, "y": y} for key, (x, y) in points.items()}

        if mode == MODE_MOUSE and invalid:
            messagebox.showerror("Check the Numbers", "X and Y must be whole numbers for:\n\n" + "\n".join(invalid))
            return
        if mode == MODE_MOUSE and not dry_run and not app_data.is_calibrated(coords):
            messagebox.showwarning("Set the Positions First", "Some of the 6 screen positions are still the example numbers, so the robot would click in the wrong places.\n\nClick '6-Step Walkthrough' to set them.")
            return

        self.btn_start.config(state="disabled", bg="#333333", fg=TEXT_MUTED)
        self.btn_stop.config(state="normal", bg=RED_DANGER, fg=TEXT_WHITE)
        self.stop_requested = False
        self.progress_bar["maximum"] = len(tracks)
        self.progress_bar["value"] = 0

        self.log_message("\n" + "=" * 55)
        self.log_message(f"Starting Robot Mode {mode} (Speed: {self.speed_var.get():.1f}x) | Playlist: '{playlist}' | {len(tracks)} tracks")
        if dry_run:
            self.log_message("[DRY-RUN ACTIVE] Simulating without mouse movement. Progress is not saved.")
        self.log_message("=" * 55)

        self.robot = Robot(
            self.config_data["settings"], coords,
            log=lambda msg: self.on_ui(self.log_message, msg),
            should_stop=lambda: self.stop_requested,
            dry_run=dry_run,
        )
        self.running_thread = threading.Thread(target=self.run_worker, args=(mode, tracks, playlist), daemon=True)
        self.running_thread.start()

    def stop_automation(self):
        self.stop_requested = True
        self.log_message("\n[!] User clicked STOP. Halting process...")

    def run_worker(self, mode, tracks, playlist):
        """Runs in its own thread. Everything that touches the window goes through on_ui."""
        def on_progress(done):
            self.on_ui(self.progress_bar.config, value=done)
            self.on_ui(self.update_playlist_memory_badge)

        try:
            self.robot.run(mode, tracks, playlist, on_progress)
            outcome = ("[✓] ALL TRACKS PROCESSED!", messagebox.showinfo, "Done", f"Finished processing {len(tracks)} tracks for '{playlist}'!")
        except RobotStopped:
            outcome = ("[!] Robot stopped.", None, None, None)
        except pyautogui.FailSafeException:
            outcome = ("[!] FailSafe triggered: the mouse moved to a corner.", messagebox.showwarning, "FailSafe", "FailSafe Triggered! Robot stopped immediately.")
        except SpotifyNotReady as e:
            outcome = (f"[!] {e}", messagebox.showwarning, "Spotify Is Not Ready", str(e))
        except Exception as e:
            outcome = (f"[!] Unexpected Error: {e}", messagebox.showerror, "Unexpected Error", str(e))
        self.on_ui(self.finish_run, *outcome)

    def finish_run(self, log_line, show_dialog, title, text):
        self.log_message("\n" + log_line)
        self.btn_start.config(state="normal", bg=SPOTIFY_GREEN, fg="#000000")
        self.btn_stop.config(state="disabled", bg="#333333", fg=TEXT_MUTED)
        self.update_playlist_memory_badge()
        if show_dialog:
            show_dialog(title, text)

    def on_press_enter_toggle(self):
        val = bool(self.press_enter_var.get())
        self.config_data["settings"]["press_enter_after_search"] = val
        if self.store_settings():
            status_txt = "ENABLED (کلید اینتر فشرده خواهد شد)" if val else "DISABLED (سرچ زنده بدون اینتر)"
            self.log_message(f"[*] Press ENTER setting: {status_txt}")

    def refresh_saved_playlists_menu(self):
        if not hasattr(self, "saved_menu"):
            return
        self.saved_menu.delete(0, tk.END)
        playlists = playlist_manager.list_playlists()
        if not playlists:
            self.saved_menu.add_command(label="(No saved playlists)", state="disabled")
            return

        for pl_name in playlists:
            self.saved_menu.add_command(
                label=f"🎵 {pl_name}",
                command=lambda name=pl_name: self.select_saved_playlist(name)
            )
        self.saved_menu.add_separator()
        self.saved_menu.add_command(
            label="📚 Open Playlist Library Manager...",
            command=self.open_library_manager
        )

    def select_saved_playlist(self, name):
        pl_data = playlist_manager.get_playlist(name)
        if not pl_data:
            messagebox.showwarning("Not Found", f"Playlist '{name}' not found in memory.")
            return

        self.playlist_var.set(name)
        tracks = pl_data.get("tracks", [])
        self.track_textbox.delete("1.0", tk.END)
        if tracks:
            self.track_textbox.insert(tk.END, "\n".join(tracks))
        self.switch_input_mode("direct")
        self.update_direct_track_count()
        self.update_playlist_memory_badge()
        self.log_message(f"[📚 MEMORY] Loaded playlist '{name}' ({len(tracks)} tracks).")

    def update_playlist_memory_badge(self):
        if not hasattr(self, "playlist_memory_badge"):
            return
        name = self.playlist_var.get().strip()
        pl_data = playlist_manager.get_playlist(name)
        if pl_data:
            tracks_count = len(pl_data.get("tracks", []))
            last_idx = pl_data.get("last_processed_index", 0)
            status_txt = f"💾 Memory: {tracks_count} tracks | Processed: #{last_idx}/{tracks_count}"
            self.playlist_memory_badge.config(text=status_txt, fg=SPOTIFY_GREEN)
            if hasattr(self, "btn_resume_tracks"):
                if last_idx < tracks_count:
                    next_num = last_idx + 1
                    self.btn_resume_tracks.config(text=f"⏩ Resume (#{next_num}+)", state="normal", fg=TEXT_WHITE)
                else:
                    self.btn_resume_tracks.config(text="✓ All Processed", state="normal", fg=TEXT_MUTED)
        else:
            self.playlist_memory_badge.config(text="💾 Memory: New Playlist (Not saved yet)", fg=TEXT_MUTED)
            if hasattr(self, "btn_resume_tracks"):
                self.btn_resume_tracks.config(text="⏩ Resume (#1+)", state="disabled", fg=TEXT_MUTED)

    def save_current_to_memory(self):
        playlist_name = self.playlist_var.get().strip()
        if not playlist_name:
            messagebox.showwarning("Missing Name", "Please enter a Playlist Name to save.")
            return

        tracks = self.get_tracks_to_process()
        if not tracks:
            messagebox.showwarning("Empty Tracks", "Please add some tracks into the text box first.")
            return

        # Saving a shorter list (for example after Resume) would delete songs from the saved playlist
        append = False
        saved = playlist_manager.get_playlist(playlist_name)
        missing = [t for t in saved["tracks"] if t not in tracks] if saved else []
        if missing:
            answer = messagebox.askyesnocancel(
                "Playlist Already Saved",
                f"'{playlist_name}' is already saved with {len(saved['tracks'])} songs. {len(missing)} of them are not in this list.\n\n"
                "Yes: keep them and add the new songs\nNo: replace the saved playlist with this list")
            if answer is None:
                return
            append = answer

        pl_entry = playlist_manager.save_playlist(playlist_name, tracks, append=append)
        self.refresh_saved_playlists_menu()
        self.update_playlist_memory_badge()
        action_verb = "Appended to" if append else "Saved"
        self.log_message(f"[💾 MEMORY] {action_verb} '{playlist_name}' ({len(pl_entry.get('tracks', []))} total tracks).")
        messagebox.showinfo("Saved to Memory", f"Playlist '{playlist_name}' saved to memory successfully!\nTotal songs: {len(pl_entry.get('tracks', []))}")

    def copy_all_tracks_to_clipboard(self):
        tracks = self.get_tracks_to_process()
        if not tracks:
            messagebox.showwarning("Empty List", "No tracks found to copy.")
            return
        text = "\n".join(tracks)
        try:
            pyperclip.copy(text)
            self.log_message(f"[📋 CLIPBOARD] Copied {len(tracks)} songs to clipboard!")
            messagebox.showinfo("Copied", f"Copied {len(tracks)} songs from '{self.playlist_var.get()}' to your clipboard!")
        except Exception as e:
            messagebox.showerror("Clipboard Error", f"Could not copy to clipboard: {e}")

    def resume_unprocessed_tracks(self):
        name = self.playlist_var.get().strip()
        unprocessed = playlist_manager.get_unprocessed_tracks(name)
        pl_data = playlist_manager.get_playlist(name)
        if not pl_data:
            messagebox.showinfo("Resume", f"Playlist '{name}' is not saved in memory yet. Please save it first.")
            return

        total = len(pl_data.get("tracks", []))
        last_idx = pl_data.get("last_processed_index", 0)

        if not unprocessed:
            if messagebox.askyesno("All Tracks Done", f"All {total} tracks in '{name}' were already processed!\nDo you want to reset the progress to start over from track #1?"):
                playlist_manager.update_processed_index(name, 0)
                self.update_playlist_memory_badge()
                self.log_message(f"[RESUME] Reset progress counter for '{name}' to #0.")
            return

        self.track_textbox.delete("1.0", tk.END)
        self.track_textbox.insert(tk.END, "\n".join(unprocessed))
        self.switch_input_mode("direct")
        self.update_direct_track_count()
        next_track_num = last_idx + 1
        self.log_message(f"[⏩ RESUME] Loaded remaining {len(unprocessed)} tracks (resuming from track #{next_track_num} of {total}).")
        messagebox.showinfo("Resuming Automation", f"Loaded {len(unprocessed)} unprocessed tracks for '{name}'.\nRobot will resume from song #{next_track_num}!")

    def open_library_manager(self):
        PlaylistLibraryWindow(self)


# ==============================================================================
# PLAYLIST LIBRARY & MEMORY MANAGER WINDOW
# ==============================================================================
class PlaylistLibraryWindow(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("📚 Playlist Library & Memory Manager — Spotify Robot")
        self.geometry("820x620")
        self.minsize(740, 520)
        self.configure(bg=BG_DARK)
        self.transient(parent)
        self.grab_set()

        if os.path.exists(ICON_ICO_PATH):
            try:
                self.iconbitmap(ICON_ICO_PATH)
            except Exception:
                pass

        self.selected_playlist = None
        self.build_ui()
        self.fit_window_to_screen()
        self.load_playlist_list()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def fit_window_to_screen(self):
        """Text and buttons grow with the Windows display scale, so the window has to grow too."""
        self.update_idletasks()
        width = min(max(820, self.winfo_reqwidth()), self.winfo_screenwidth() - 40)
        height = min(max(620, self.winfo_reqheight()), self.winfo_screenheight() - 90)
        self.geometry(f"{width}x{height}")

    def build_ui(self):
        # Header
        hdr = tk.Frame(self, bg=BG_DARK, pady=10, padx=16)
        hdr.pack(fill="x")

        lbl_t = tk.Label(hdr, text="📚 Playlist Library & Persistent Memory", font=("Segoe UI", 13, "bold"), fg=TEXT_WHITE, bg=BG_DARK)
        lbl_t.pack(anchor="w")

        lbl_s = tk.Label(hdr, text="Review saved playlists, inspect tracks, append new songs, copy full tracklists, or resume automation.", font=("Segoe UI", 8), fg=TEXT_MUTED, bg=BG_DARK)
        lbl_s.pack(anchor="w")

        # Main splitter (2 columns)
        content_frame = tk.Frame(self, bg=BG_DARK, padx=16, pady=4)
        content_frame.pack(fill="both", expand=True)

        # Left Column: Playlist list and playlist-level actions
        left_col = tk.Frame(content_frame, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1, width=250, padx=10, pady=10)
        left_col.pack(side="left", fill="y", padx=(0, 10))
        left_col.pack_propagate(False)

        lbl_pl_hdr = tk.Label(left_col, text="Saved Playlists:", font=("Segoe UI", 9, "bold"), fg=TEXT_WHITE, bg=CARD_BG)
        lbl_pl_hdr.pack(anchor="w", pady=(0, 6))

        # The buttons are packed first, so on a small screen the list gets shorter and not the buttons
        left_btn_frame = tk.Frame(left_col, bg=CARD_BG, pady=8)
        left_btn_frame.pack(side="bottom", fill="x")

        # Listbox with scrollbar
        lb_frame = tk.Frame(left_col, bg=CARD_BG)
        lb_frame.pack(fill="both", expand=True)

        self.pl_listbox = tk.Listbox(lb_frame, bg="#0d0d0d", fg=TEXT_WHITE, font=("Segoe UI", 9), selectbackground=SPOTIFY_GREEN, selectforeground="#000000", relief="flat", highlightthickness=1, highlightbackground="#3e3e3e")
        self.pl_listbox.pack(side="left", fill="both", expand=True)
        self.pl_listbox.bind("<<ListboxSelect>>", self.on_playlist_select)

        lb_scroll = ttk.Scrollbar(lb_frame, command=self.pl_listbox.yview)
        self.pl_listbox.configure(yscrollcommand=lb_scroll.set)
        lb_scroll.pack(side="right", fill="y")

        # Left Column Buttons
        btn_new = tk.Button(left_btn_frame, text="➕ New Playlist", font=("Segoe UI", 8, "bold"), bg="#282828", fg=SPOTIFY_GREEN, activebackground="#383838", relief="flat", pady=4, cursor="hand2", command=self.create_new_playlist)
        btn_new.pack(fill="x", pady=2)

        btn_del = tk.Button(left_btn_frame, text="🗑 Delete Playlist", font=("Segoe UI", 8), bg="#282828", fg=RED_DANGER, activebackground="#383838", relief="flat", pady=4, cursor="hand2", command=self.delete_selected_playlist)
        btn_del.pack(fill="x", pady=2)

        # Right Column: Track inspection, editing, copy & resume
        right_col = tk.Frame(content_frame, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1, padx=12, pady=10)
        right_col.pack(side="left", fill="both", expand=True)

        # Details Header
        self.det_hdr = tk.Frame(right_col, bg=CARD_BG)
        self.det_hdr.pack(fill="x", pady=(0, 4))

        self.lbl_selected_title = tk.Label(self.det_hdr, text="Select a playlist from the left", font=("Segoe UI", 11, "bold"), fg=TEXT_WHITE, bg=CARD_BG)
        self.lbl_selected_title.pack(side="left")

        self.lbl_meta = tk.Label(self.det_hdr, text="", font=("Segoe UI", 8), fg=TEXT_MUTED, bg=CARD_BG)
        self.lbl_meta.pack(side="right")

        # Sub-status row
        self.sub_status_frame = tk.Frame(right_col, bg=CARD_BG)
        self.sub_status_frame.pack(fill="x", pady=(0, 6))

        self.lbl_track_count = tk.Label(self.sub_status_frame, text="Total Tracks: 0", font=("Segoe UI", 8, "bold"), fg=SPOTIFY_GREEN, bg=CARD_BG)
        self.lbl_track_count.pack(side="left")

        self.lbl_processed_info = tk.Label(self.sub_status_frame, text="", font=("Segoe UI", 8), fg=TEXT_WHITE, bg=CARD_BG)
        self.lbl_processed_info.pack(side="right")

        # Actions Toolbar (Copy full song list, Load into Robot, Resume Unprocessed, Append, Save, Reset Progress)
        act_bar = tk.Frame(right_col, bg=CARD_BG, pady=8)
        act_bar.pack(side="bottom", fill="x")

        # Songs Textbox
        txt_frame = tk.Frame(right_col, bg=CARD_BG)
        txt_frame.pack(fill="both", expand=True)

        self.tracks_textbox = tk.Text(txt_frame, bg="#0d0d0d", fg="#ffffff", font=("Consolas", 9), wrap="none", relief="flat", padx=6, pady=4, insertbackground="#ffffff", highlightthickness=1, highlightbackground="#3e3e3e")
        self.tracks_textbox.pack(side="left", fill="both", expand=True)
        self.tracks_textbox.bind("<KeyRelease>", lambda e: self.update_textbox_track_count())

        txt_scroll = ttk.Scrollbar(txt_frame, command=self.tracks_textbox.yview)
        self.tracks_textbox.configure(yscrollcommand=txt_scroll.set)
        txt_scroll.pack(side="right", fill="y")

        # Row 1: Copy, Load All, Resume
        r1 = tk.Frame(act_bar, bg=CARD_BG)
        r1.pack(fill="x", pady=2)

        self.btn_copy_full = tk.Button(r1, text="📋 Copy Full Song List", font=("Segoe UI", 8, "bold"), bg=SPOTIFY_GREEN, fg="#000000", activebackground=SPOTIFY_GREEN_HOVER, relief="flat", padx=10, pady=4, cursor="hand2", command=self.copy_full_list)
        self.btn_copy_full.pack(side="left", padx=(0, 6))

        self.btn_load_robot = tk.Button(r1, text="▶ Load All into Robot", font=("Segoe UI", 8, "bold"), bg="#333333", fg=TEXT_WHITE, activebackground="#444444", relief="flat", padx=10, pady=4, cursor="hand2", command=self.load_all_to_robot)
        self.btn_load_robot.pack(side="left", padx=(0, 6))

        self.btn_resume_robot = tk.Button(r1, text="⏩ Resume / Only New", font=("Segoe UI", 8, "bold"), bg="#282828", fg=SPOTIFY_GREEN, activebackground="#383838", relief="flat", padx=10, pady=4, cursor="hand2", command=self.resume_to_robot)
        self.btn_resume_robot.pack(side="left")

        # Row 2: Append New Songs, Save Changes, Reset Progress
        r2 = tk.Frame(act_bar, bg=CARD_BG)
        r2.pack(fill="x", pady=(4, 0))

        btn_append = tk.Button(r2, text="➕ Append from Clipboard", font=("Segoe UI", 8), bg="#282828", fg=TEXT_WHITE, activebackground="#383838", relief="flat", padx=8, pady=3, cursor="hand2", command=self.append_clipboard)
        btn_append.pack(side="left", padx=(0, 6))

        btn_save = tk.Button(r2, text="💾 Save Changes", font=("Segoe UI", 8), bg="#282828", fg=TEXT_WHITE, activebackground="#383838", relief="flat", padx=8, pady=3, cursor="hand2", command=self.save_changes)
        btn_save.pack(side="left", padx=(0, 6))

        btn_reset = tk.Button(r2, text="🔄 Reset Progress", font=("Segoe UI", 8), bg="#282828", fg=TEXT_MUTED, activebackground="#383838", relief="flat", padx=8, pady=3, cursor="hand2", command=self.reset_progress)
        btn_reset.pack(side="right")

    def on_close(self):
        if self.keep_typed_changes():
            self.destroy()

    def keep_typed_changes(self):
        """Offers to save a list that was changed but not saved. Returns False if the user cancels."""
        saved = playlist_manager.get_playlist(self.selected_playlist)
        shown = app_data.parse_tracks(self.tracks_textbox.get("1.0", tk.END))
        if saved is None or shown == app_data.parse_tracks("\n".join(saved["tracks"])):
            return True
        answer = messagebox.askyesnocancel("Unsaved Changes", f"The song list of '{self.selected_playlist}' was changed but not saved.\n\nSave the changes first?", parent=self)
        if answer:
            playlist_manager.save_playlist(self.selected_playlist, shown)
            self.parent.update_playlist_memory_badge()
        return answer is not None

    def load_playlist_list(self):
        self.pl_listbox.delete(0, tk.END)
        playlists = playlist_manager.list_playlists()
        for pl in playlists:
            self.pl_listbox.insert(tk.END, pl)

        if playlists:
            if self.selected_playlist in playlists:
                idx = playlists.index(self.selected_playlist)
            else:
                idx = 0
            self.pl_listbox.selection_set(idx)
            self.pl_listbox.see(idx)
            self.select_playlist_by_name(playlists[idx])
        else:
            self.lbl_selected_title.config(text="No saved playlists yet")
            for label in (self.lbl_meta, self.lbl_track_count, self.lbl_processed_info):
                label.config(text="")
            self.tracks_textbox.delete("1.0", tk.END)

    def on_playlist_select(self, event=None):
        selection = self.pl_listbox.curselection()
        pl_name = self.pl_listbox.get(selection[0]) if selection else self.selected_playlist
        if pl_name == self.selected_playlist:
            return
        if self.keep_typed_changes():
            self.select_playlist_by_name(pl_name)
        else:
            self.pl_listbox.selection_clear(0, tk.END)
            self.pl_listbox.selection_set(self.pl_listbox.get(0, tk.END).index(self.selected_playlist))

    def select_playlist_by_name(self, name):
        self.selected_playlist = name
        pl_data = playlist_manager.get_playlist(name)
        if not pl_data:
            return

        self.lbl_selected_title.config(text=f"🎵 {name}")
        updated_at = pl_data.get("last_updated", "")
        self.lbl_meta.config(text=f"Updated: {updated_at}")

        tracks = pl_data.get("tracks", [])
        last_idx = pl_data.get("last_processed_index", 0)

        self.lbl_track_count.config(text=f"Total Tracks: {len(tracks)}")
        self.lbl_processed_info.config(text=f"Progress: #{last_idx} of {len(tracks)} processed")

        self.tracks_textbox.delete("1.0", tk.END)
        if tracks:
            self.tracks_textbox.insert(tk.END, "\n".join(tracks))

    def update_textbox_track_count(self):
        raw = self.tracks_textbox.get("1.0", tk.END).strip()
        lines = app_data.parse_tracks(raw)
        self.lbl_track_count.config(text=f"Total Tracks: {len(lines)}")

    def copy_full_list(self):
        raw = self.tracks_textbox.get("1.0", tk.END).strip()
        if not raw:
            messagebox.showwarning("Empty", "No tracks to copy.")
            return
        try:
            pyperclip.copy(raw)
            lines = app_data.parse_tracks(raw)
            messagebox.showinfo("Copied", f"Copied all {len(lines)} songs from '{self.selected_playlist}' to clipboard!")
        except Exception as e:
            messagebox.showerror("Error", f"Could not copy: {e}")

    def load_all_to_robot(self):
        if not self.selected_playlist or not self.keep_typed_changes():
            return
        raw = self.tracks_textbox.get("1.0", tk.END).strip()
        lines = app_data.parse_tracks(raw)
        self.parent.playlist_var.set(self.selected_playlist)
        self.parent.track_textbox.delete("1.0", tk.END)
        self.parent.track_textbox.insert(tk.END, "\n".join(lines))
        self.parent.switch_input_mode("direct")
        self.parent.update_direct_track_count()
        self.parent.update_playlist_memory_badge()
        self.parent.log_message(f"[📚 LIBRARY] Loaded all {len(lines)} songs for '{self.selected_playlist}' into Robot.")
        self.destroy()

    def resume_to_robot(self):
        if not self.selected_playlist or not self.keep_typed_changes():
            return
        unprocessed = playlist_manager.get_unprocessed_tracks(self.selected_playlist)
        pl_data = playlist_manager.get_playlist(self.selected_playlist)
        total = len(pl_data.get("tracks", [])) if pl_data else 0
        last_idx = pl_data.get("last_processed_index", 0) if pl_data else 0

        if not unprocessed:
            if messagebox.askyesno("All Processed", f"All {total} tracks in '{self.selected_playlist}' were already processed!\nReset progress to track #1?"):
                self.reset_progress()
                return
            return

        self.parent.playlist_var.set(self.selected_playlist)
        self.parent.track_textbox.delete("1.0", tk.END)
        self.parent.track_textbox.insert(tk.END, "\n".join(unprocessed))
        self.parent.switch_input_mode("direct")
        self.parent.update_direct_track_count()
        self.parent.update_playlist_memory_badge()
        next_track = last_idx + 1
        self.parent.log_message(f"[⏩ RESUME] Loaded remaining {len(unprocessed)} songs (resuming from #{next_track} of {total}).")
        self.destroy()

    def append_clipboard(self):
        if not self.selected_playlist or not self.keep_typed_changes():
            return
        try:
            content = pyperclip.paste()
            if not content:
                messagebox.showwarning("Clipboard", "Clipboard is empty.")
                return
            new_lines = app_data.parse_tracks(content)
            if not new_lines:
                messagebox.showwarning("Empty", "No valid song lines found on clipboard.")
                return
            before = playlist_manager.get_playlist(self.selected_playlist)
            pl_entry = playlist_manager.save_playlist(self.selected_playlist, new_lines, append=True)
            total = len(pl_entry["tracks"])
            added = total - (len(before["tracks"]) if before else 0)
            self.select_playlist_by_name(self.selected_playlist)
            self.parent.refresh_saved_playlists_menu()
            self.parent.update_playlist_memory_badge()
            messagebox.showinfo("Appended", f"Added {added} new songs ({len(new_lines) - added} were already in the list).\nTotal songs now: {total}")
        except Exception as e:
            messagebox.showerror("Error", f"Could not append: {e}")

    def save_changes(self):
        if not self.selected_playlist:
            return
        raw = self.tracks_textbox.get("1.0", tk.END).strip()
        lines = app_data.parse_tracks(raw)
        if not lines and not messagebox.askyesno("Remove All Songs", f"The list is empty. Remove every song from '{self.selected_playlist}'?", parent=self):
            return
        pl_entry = playlist_manager.save_playlist(self.selected_playlist, lines, append=False)
        self.select_playlist_by_name(self.selected_playlist)
        self.parent.refresh_saved_playlists_menu()
        self.parent.update_playlist_memory_badge()
        messagebox.showinfo("Saved", f"Changes saved! Total songs: {len(pl_entry.get('tracks', []))}")

    def reset_progress(self):
        if not self.selected_playlist or not self.keep_typed_changes():
            return
        playlist_manager.update_processed_index(self.selected_playlist, 0)
        self.select_playlist_by_name(self.selected_playlist)
        self.parent.update_playlist_memory_badge()
        messagebox.showinfo("Reset", f"Progress reset for '{self.selected_playlist}'. Next run will start at track #1.")

    def create_new_playlist(self):
        if not self.keep_typed_changes():
            return
        name = simpledialog.askstring("New Playlist", "Enter new playlist name:", parent=self)
        if name and name.strip():
            clean_name = name.strip()
            if clean_name in playlist_manager.list_playlists():
                messagebox.showinfo("Already Saved", f"'{clean_name}' already exists, so it was opened instead.", parent=self)
            else:
                playlist_manager.save_playlist(clean_name, [])
            self.selected_playlist = clean_name
            self.load_playlist_list()
            self.parent.refresh_saved_playlists_menu()
            self.parent.update_playlist_memory_badge()

    def delete_selected_playlist(self):
        if not self.selected_playlist:
            return
        if messagebox.askyesno("Delete Playlist", f"Are you sure you want to delete '{self.selected_playlist}' from memory?"):
            playlist_manager.delete_playlist(self.selected_playlist)
            self.selected_playlist = None
            self.load_playlist_list()
            self.parent.refresh_saved_playlists_menu()
            self.parent.update_playlist_memory_badge()


# ==============================================================================
# 6-STEP CALIBRATION WALKTHROUGH
# ==============================================================================
class CalibrationWindow(tk.Toplevel):
    """Stays on top of Spotify and saves the mouse position each time F8 is pressed."""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.captured = {}
        self.poll_job = None
        self.key_was_down = True # Wait for a release first, so one press never counts twice
        self.title("🎯 6-Step Walkthrough")
        self.configure(bg=BG_DARK, padx=18, pady=14)
        self.resizable(False, False)
        self.attributes("-topmost", True)
        if os.path.exists(ICON_ICO_PATH):
            try:
                self.iconbitmap(ICON_ICO_PATH)
            except Exception:
                pass

        self.lbl_step = tk.Label(self, font=("Segoe UI", 9, "bold"), fg=SPOTIFY_GREEN, bg=BG_DARK)
        self.lbl_step.pack(anchor="w")
        self.lbl_title = tk.Label(self, font=("Segoe UI", 13, "bold"), fg=TEXT_WHITE, bg=BG_DARK)
        self.lbl_title.pack(anchor="w", pady=(0, 6))
        self.lbl_help = tk.Label(self, font=("Segoe UI", 10), fg=TEXT_WHITE, bg=BG_DARK, justify="left", anchor="nw", width=52, height=3)
        self.lbl_help.pack(anchor="w")
        self.lbl_mouse = tk.Label(self, font=("Consolas", 10), fg=TEXT_MUTED, bg=BG_DARK)
        self.lbl_mouse.pack(anchor="w", pady=(6, 10))
        tk.Button(self, text="Cancel", font=("Segoe UI", 9), bg="#333333", fg=TEXT_WHITE, relief="flat", padx=14, pady=3, command=self.destroy).pack(anchor="e")

        self.show_step()
        self.update_idletasks()
        self.geometry(f"+{self.winfo_screenwidth() - self.winfo_reqwidth() - 30}+{self.winfo_screenheight() - self.winfo_reqheight() - 110}")
        self.poll()

    def show_step(self):
        _, title, instructions = CALIBRATION_STEPS[len(self.captured)]
        self.lbl_step.config(text=f"STEP {len(self.captured) + 1} OF {len(CALIBRATION_STEPS)}")
        self.lbl_title.config(text=title)
        self.lbl_help.config(text="\n".join(instructions + ["Then press F8."]))

    def poll(self):
        x, y = pyautogui.position()
        self.lbl_mouse.config(text=f"Mouse: X {x}, Y {y}")
        key_down = is_key_down(VK_F8)
        if key_down and not self.key_was_down:
            self.capture(x, y)
            if len(self.captured) == len(CALIBRATION_STEPS):
                return
        self.key_was_down = key_down
        self.poll_job = self.after(30, self.poll)

    def destroy(self):
        if self.poll_job:
            self.after_cancel(self.poll_job)
            self.poll_job = None
        super().destroy()

    def capture(self, x, y):
        key = CALIBRATION_STEPS[len(self.captured)][0]
        self.captured[key] = (x, y)
        self.parent.log_message(f"[CAPTURED] {key} -> X: {x}, Y: {y}")
        if len(self.captured) < len(CALIBRATION_STEPS):
            self.show_step()
            return
        self.destroy()
        if self.parent.apply_coordinates(self.captured):
            self.parent.log_message("[OK] All 6 positions saved.")
            messagebox.showinfo("Calibrated", "All 6 positions are saved. The robot is ready!", parent=self.parent)


if __name__ == "__main__":
    app = SpotifyBotGUI()
    app.mainloop()
