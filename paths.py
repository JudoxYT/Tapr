"""Centrale paden. Werkt zowel vanuit de broncode als vanuit de geïnstalleerde .exe."""
import os
import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)  # True in de geïnstalleerde versie (PyInstaller)

# Map met Tapr.exe (geïnstalleerd) of met app.py (broncode)
APP_DIR = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent
# Map met meegeleverde bestanden (assets, deno.exe)
RES_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
# Schrijfbare map voor ffmpeg en yt-dlp-updates
DATA_DIR = Path(os.getenv("LOCALAPPDATA") or Path.home() / ".local" / "share") / "Tapr"
