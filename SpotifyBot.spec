# -*- mode: python ; coding: utf-8 -*-
# Build the desktop app:  python -m PyInstaller SpotifyBot.spec
# Only shared files are packed. Personal playlists and settings are never included.
import os

here = SPECPATH

a = Analysis(
    [os.path.join(here, 'gui_app.py')],
    pathex=[here],
    datas=[(os.path.join(here, name), '.') for name in ('icon.ico', 'icon.png', 'tracks.txt', 'LICENSE')],
    # PyAutoGUI can use these for image search, which this robot doesn't do
    excludes=['cv2', 'numpy', 'pytest', 'setuptools'],
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name='SpotifyBot',
    console=False,
    upx=False,
    icon=[os.path.join(here, 'icon.ico')],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    upx=False,
    name='SpotifyBot',
)
