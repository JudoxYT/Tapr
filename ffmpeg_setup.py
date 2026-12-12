"""ffmpeg vinden, of automatisch downloaden op Windows."""
import os
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from paths import APP_DIR, DATA_DIR

BIN_DIR = DATA_DIR / "ffmpeg" / "bin"
LEGACY_BIN = APP_DIR / "ffmpeg" / "bin"  # oudere versies zetten ffmpeg naast de app
FFMPEG_URL = ("https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/"
              "ffmpeg-master-latest-win64-gpl.zip")
EXE = ".exe" if os.name == "nt" else ""


def find_ffmpeg():
    """Map met ffmpeg erin, of None."""
    for d in (BIN_DIR, LEGACY_BIN):
        if (d / f"ffmpeg{EXE}").exists():
            return str(d)
    found = shutil.which("ffmpeg")
    return str(Path(found).parent) if found else None


def can_auto_install() -> bool:
    return os.name == "nt"


def install_ffmpeg(progress=None) -> str:
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="tapr_ffmpeg_"))
    try:
        zpath = tmp / "ffmpeg.zip"
        req = urllib.request.Request(FFMPEG_URL, headers={"User-Agent": "Tapr"})
        with urllib.request.urlopen(req, timeout=60) as r, open(zpath, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while chunk := r.read(1 << 18):
                f.write(chunk)
                done += len(chunk)
                if progress and total:
                    progress(done / total)
        with zipfile.ZipFile(zpath) as z:
            for name in z.namelist():
                base = name.rsplit("/", 1)[-1]
                if name.endswith(f"/bin/{base}") and base in (f"ffmpeg{EXE}", f"ffprobe{EXE}"):
                    with z.open(name) as src, open(BIN_DIR / base, "wb") as dst:
                        shutil.copyfileobj(src, dst)
        if not (BIN_DIR / f"ffmpeg{EXE}").exists():
            raise RuntimeError("ffmpeg niet gevonden in de download.")
        return str(BIN_DIR)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
