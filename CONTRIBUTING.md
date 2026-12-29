# Contributing to Spotify Playlist Robot

Thank you for helping. Bug reports, ideas and pull requests are all welcome.

## What helps most

- Reports of full runs in the real Spotify app, good or bad.
- Steps that broke after a Spotify update.
- Corrections to the Persian guide, [README.fa.md](README.fa.md).

## Report a problem or share an idea

[Open an issue](https://github.com/mhrshadfm/spotify-playlist-robot/issues/new/choose) and say what you did, what you expected and what happened instead. A screenshot often helps.

For questions, use [Discussions](https://github.com/mhrshadfm/spotify-playlist-robot/discussions).

## Run it from source

```bash
git clone https://github.com/mhrshadfm/spotify-playlist-robot.git
cd spotify-playlist-robot
pip install -r requirements.txt
python gui_app.py
```

You need Windows, Python 3.10 or newer and the Spotify desktop app.

## Test your change

```bash
python -m unittest test_bot
```

The tests never move the mouse or touch Spotify. For a try without clicks, use `python spotify_bot.py --mode 1 --dry-run`.

## Please keep

- The emergency stop must always work.
- Saved playlists and progress must survive an update.

## Send a pull request

1. Fork the repository and make a branch.
2. Keep it to one topic. For something big, open an issue first.
3. Say what changed and how you tested it.

By contributing, you agree that your work is shared under the [MIT License](LICENSE).
