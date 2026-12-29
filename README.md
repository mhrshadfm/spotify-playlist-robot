<div align="center">

<img src="docs/images/icon.png" alt="Spotify Playlist Robot Logo" width="110" height="110" />

# Spotify Playlist Robot

**Paste a list of songs and let the robot add them to your Spotify playlist, one by one**  
Created & Owned by **[@mhrshadfm](https://www.instagram.com/mhrshadfm/)**

[![Windows App](https://img.shields.io/badge/Windows-Desktop_App-4285F4?style=for-the-badge&logo=windows&logoColor=white)](#installation)
[![Creator](https://img.shields.io/badge/Created_by-%40mhrshadfm-E4405F?style=for-the-badge&logo=instagram&logoColor=white)](https://www.instagram.com/mhrshadfm/)
[![No API Key](https://img.shields.io/badge/Spotify_API-Not_Needed-0F9D58?style=for-the-badge&logo=spotify&logoColor=white)](#how-it-works)
[![License: MIT](https://img.shields.io/badge/License-MIT-f59e0b?style=for-the-badge)](LICENSE)

<br />

<img src="docs/images/social-preview.png" alt="Spotify Playlist Robot by @mhrshadfm Banner" width="100%" />

</div>

---

## Overview

**Spotify Playlist Robot** is a Windows app for anyone with a long list of songs and no wish to search for them one at a time. You paste the song names, enter the playlist's name, and the robot does the clicking and typing in the normal Spotify desktop app.

It needs no API key, no developer account and no password. It uses the Spotify window you already have open.

راهنمای فارسی: [README.fa.md](README.fa.md)

> [!NOTE]
> Version 3.1.2 was checked with automated tests on Windows 11. A full run in the real Spotify app hasn't been repeated since the latest fixes, so start with 2 or 3 songs. If something doesn't work, please [open an issue](https://github.com/mhrshadfm/spotify-playlist-robot/issues).

---

## Key Features

- **Paste or load a list** — Type or paste songs, one per line, or open a `.txt` file. A 110-song starter list is included.
- **Playlist library** — Save several playlists, edit them, and add new songs without duplicates.
- **Resume** — The app remembers how far it got. Stop at song 52 and continue at 53, even days later.
- **Two ways to work** — The *Mouse Robot* follows 8 exact steps at positions you choose. *Keyboard Shortcuts* works without positions.
- **6-Step Walkthrough** — Point at each button in Spotify and press **F8**. That's the whole setup.
- **Speed from 1.0x to 3.5x** — You can change it while the robot is running.
- **Emergency stop** — Press **ESC**, click **STOP**, or push the mouse into a corner of the screen.
- **Won't type in the wrong window** — If another program is in front of Spotify, the robot stops first.
- **Dry run** — Try everything without moving the mouse or touching Spotify.
- **Any language** — Persian, accents and emoji are typed correctly with any keyboard layout.

---

## Screenshots

<table>
  <tr>
    <th align="center" width="50%">Main window</th>
    <th align="center" width="50%">Playlist library and walkthrough</th>
  </tr>
  <tr>
    <td align="center" valign="top"><img src="docs/images/main.png" alt="Main window with song list, speed, positions and log" width="100%" /></td>
    <td align="center" valign="top"><img src="docs/images/library.png" alt="Playlist library with progress" width="100%" /><br /><br /><img src="docs/images/calibrate.png" alt="First step of the 6-Step Walkthrough" width="80%" /></td>
  </tr>
</table>

---

## Installation

Needs Windows 10 or 11 and the [Spotify desktop app](https://www.spotify.com/download/windows/).

### Option A: Download the App (Easiest)

1. Download **`Spotify-Playlist-Robot-v3.1.2-windows.zip`** from [Releases](https://github.com/mhrshadfm/spotify-playlist-robot/releases/latest).
2. Extract the whole ZIP to a folder.
3. Open **`SpotifyBot.exe`**.

The app isn't code-signed, so Windows may show "Windows protected your PC". Click **More info → Run anyway** if you trust it, or use Option B.

### Option B: Run from Source

Needs [Python](https://www.python.org/downloads/) 3.10 or newer.

```bash
git clone https://github.com/mhrshadfm/spotify-playlist-robot.git
cd spotify-playlist-robot
pip install -r requirements.txt
python gui_app.py
```

---

## How to Use

### 1. Set the Positions (Once)

1. Open Spotify and put its window where you want it. Create your playlist there if it doesn't exist yet.
2. In the robot, click **🎯 6-Step Walkthrough**.
3. For each step, put the mouse on the button it names and press **F8**.

If you move or resize the Spotify window later, repeat this.

### 2. Add Your Songs

1. Enter the playlist's name exactly as it is in Spotify.
2. Paste your songs, one per line. `Artist - Title` gives the best results.
3. Click **💾 Save to Memory** if you want to be able to resume later.
4. Click **▶ START** and leave the mouse alone until it's done.

### 3. Stop and Continue

Press **ESC** at any time. Next time, choose your playlist under **📚 Saved** and click **⏩ Resume**.

---

## How It Works

For every song, the Mouse Robot does what you would do:

| Step | Action |
| :---: | :--- |
| 1 | Click Spotify's search bar |
| 2 | Type the song's name |
| 3 | Click the three dots of the first result |
| 4 | Click **Add to playlist** |
| 5 | Click **Find a playlist** |
| 6 | Type the playlist's name |
| 7 | Click the playlist |
| 8 | Clear the search for the next song |

The robot always takes Spotify's **first** search result and can't see whether it was the right song, so have a quick look at the playlist afterwards.

---

## Command Line

```bash
python spotify_bot.py                                   # menu
python spotify_bot.py --calibrate                       # set the 6 positions
python spotify_bot.py --mode 2 --playlist "My Mix" --tracks songs.txt
python spotify_bot.py --mode 1 --dry-run                # simulate only
```

| Option | Meaning |
| :--- | :--- |
| `--mode 1` / `--mode 2` | Keyboard shortcuts / Mouse robot |
| `--playlist "Name"` | Playlist in Spotify |
| `--tracks file.txt` | Song list, one per line. Lines starting with `#` are skipped |
| `--speed 2.0` | Speed |
| `--enter` / `--no-enter` | Press Enter after typing a song, or not |
| `--dry-run` | Simulate without touching the mouse or Spotify |
| `--config file.json` | Use another settings and positions file, also with `--calibrate` |

---

## Your Data

Playlists, progress and positions are saved in `C:\Users\<you>\.spotify-playlist-robot` and stay there when you update the app. Nothing is sent anywhere. The app itself makes no internet connections.

---

## Build and Test

```bash
python -m unittest test_bot                 # never moves the mouse or touches Spotify

pip install pyinstaller
python -m PyInstaller SpotifyBot.spec       # the app is created in dist/SpotifyBot
```

<details>
<summary><strong>Project structure</strong></summary>

```text
spotify-playlist-robot/
├── gui_app.py             # Desktop window, playlist library and walkthrough
├── spotify_bot.py         # The robot itself, and the command line
├── playlist_manager.py    # Saved playlists and progress
├── app_data.py            # Settings, safe file storage and song lists
├── calibrator.py          # Position calibrator for the terminal
├── test_bot.py            # Automated tests
├── tracks.txt             # 110-song starter list
├── SpotifyBot.spec        # Build settings
├── requirements.txt
├── docs/images/           # Images used in this README
├── README.fa.md           # Persian guide
├── CHANGELOG.md
└── LICENSE
```

</details>

---

## Disclaimer

Spotify Playlist Robot is an independent project. It is not affiliated with, endorsed by or sponsored by Spotify. Spotify is a trademark of Spotify AB. Automating the app may go against Spotify's terms, so use it for your own playlists and at your own risk.

---

## Contributing

Found a bug or have an idea? [CONTRIBUTING.md](CONTRIBUTING.md) explains how to report it, run the project from source and send a change.

---

## Author & License

- **Creator & Owner:** [@mhrshadfm](https://www.instagram.com/mhrshadfm/)
- **License:** Distributed under the [MIT License](LICENSE).
