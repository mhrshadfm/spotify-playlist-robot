# Changelog

## 3.1.2 — 2026-12-27

- First public release. Updated credits.

## 3.1.1 — 2026-12-27

- New icon: a pixelated version of the original furry artwork.

## 3.1.0 — 2026-12-27

Fixes the bugs found in a full review of version 3.0.

### Your data is safe now

- Playlists, progress and calibrated positions moved to `C:\Users\<you>\.spotify-playlist-robot`. Before, they were inside the program folder and every update erased them.
- A crash or a read at the wrong moment could replace the whole playlist library with the default list. Files are now written completely or not at all, and a damaged file is kept instead of overwritten.
- **New Playlist** with a name that already exists no longer empties that playlist.
- Saving the short list you get after **Resume** no longer silently deletes the finished songs. The app asks first.

### Progress and Resume

- A dry run no longer marks songs as done.
- Adding songs that aren't in the saved playlist no longer resets its progress, and progress never jumps backwards.
- Editing a playlist keeps your place on the same song.

### Safer robot

- **STOP** and **ESC** work within a moment, also in the middle of a song. Before, the robot first finished the whole song.
- The robot brings Spotify to the front itself, and stops before typing if another window is in front. Before, it could clear text in that window.
- The robot's own ESC key press can no longer trigger the emergency stop.
- It doesn't start clicking until the 6 positions have been set.

### Other fixes

- Playlist names with emoji are typed correctly.
- The 6-Step Walkthrough is built into the app and works without Python. It uses **F8** instead of Space, which was also captured while typing a song name. The new positions are used right away.
- Track files saved in any Notepad encoding work. Before, some did nothing when you pressed START.
- The speed setting now also scales the short pause after each click.
- Command line: `--dry-run` also works together with the menu, `--enter` also works in Mode 2, and Spotify is found while music is playing.
- The window fits smaller screens, scrolls with the mouse wheel, and shows more of the log.
