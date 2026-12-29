"""
================================================================================
  PLAYLIST MEMORY & LIBRARY MANAGER
  Handles persistent storage of playlists, track lists, append operations
  and resume progress.
================================================================================
"""

import os
from collections import Counter
from datetime import datetime

import app_data

DEFAULT_PLAYLIST_NAME = "Late Night Intimacy"


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _new_entry(tracks):
    now = _now()
    return {
        "created_at": now,
        "last_updated": now,
        "last_processed_index": 0,
        "tracks": tracks
    }


def _clean_entry(entry):
    """Makes sure a playlist read from disk has a usable track list and progress."""
    if not isinstance(entry, dict):
        entry = {}
    tracks = entry.get("tracks")
    entry["tracks"] = [app_data.clean_line(t) for t in tracks if isinstance(t, str)] if isinstance(tracks, list) else []
    index = entry.get("last_processed_index")
    index = index if isinstance(index, int) else 0
    entry["last_processed_index"] = min(max(0, index), len(entry["tracks"]))
    return entry


def init_default_db():
    tracks = []
    if os.path.exists(app_data.DEFAULT_TRACKS_PATH):
        tracks = app_data.read_tracks_file(app_data.DEFAULT_TRACKS_PATH)
    db = {DEFAULT_PLAYLIST_NAME: _new_entry(tracks)}
    save_playlists_db(db)
    return db


def load_playlists_db():
    with app_data.FILE_LOCK:
        db = app_data.read_json(app_data.DB_PATH)
        if db is None:
            return init_default_db()
        return {name: _clean_entry(entry) for name, entry in db.items()}


def save_playlists_db(db):
    app_data.write_json(app_data.DB_PATH, db)


def list_playlists():
    return list(load_playlists_db().keys())


def get_playlist(name):
    return load_playlists_db().get(name)


def _progress_after_edit(old_tracks, old_index, new_tracks):
    """
    Keeps progress on the same song when songs before it are removed or added.
    Never moves past a song that was still waiting in the old list.
    """
    finished = Counter(old_tracks[:old_index])
    waiting = set(old_tracks[old_index:])
    index = 0
    for position, track in enumerate(new_tracks, start=1):
        if finished[track] > 0:
            finished[track] -= 1
            index = position
        elif track in waiting:
            break
    return index


def save_playlist(name, tracks, append=False):
    """Creates or updates a playlist. With append=True only songs that are not in it yet are added."""
    clean_tracks = [t.strip() for t in tracks if t and t.strip() and not t.strip().startswith("#")]

    with app_data.FILE_LOCK:
        db = load_playlists_db()
        entry = db.get(name)
        if entry is None:
            entry = db[name] = _new_entry([])

        if append:
            for t in clean_tracks:
                if t not in entry["tracks"]:
                    entry["tracks"].append(t)
        else:
            if clean_tracks != entry["tracks"]:
                entry["last_processed_index"] = _progress_after_edit(
                    entry["tracks"], entry["last_processed_index"], clean_tracks
                )
            entry["tracks"] = clean_tracks

        entry["last_updated"] = _now()
        save_playlists_db(db)
        return entry


def update_processed_index(name, index):
    """Sets the progress directly (used by 'Reset Progress')."""
    with app_data.FILE_LOCK:
        db = load_playlists_db()
        if name in db:
            db[name]["last_processed_index"] = min(max(0, int(index)), len(db[name]["tracks"]))
            db[name]["last_updated"] = _now()
            save_playlists_db(db)


def mark_track_processed(name, track):
    """
    Moves progress forward to this song. Songs that are not in the saved list,
    and songs that were already done, never change the progress.
    """
    with app_data.FILE_LOCK:
        entry = get_playlist(name)
        if not entry:
            return
        index = entry["last_processed_index"]
        finished, waiting = entry["tracks"][:index], entry["tracks"][index:]
        if track in waiting and (track == waiting[0] or track not in finished):
            update_processed_index(name, index + waiting.index(track) + 1)


def delete_playlist(name):
    with app_data.FILE_LOCK:
        db = load_playlists_db()
        if name in db:
            del db[name]
            save_playlists_db(db)
            return True
        return False


def get_unprocessed_tracks(name):
    """Returns tracks that have not yet been processed based on last_processed_index."""
    entry = get_playlist(name)
    return entry["tracks"][entry["last_processed_index"]:] if entry else []
