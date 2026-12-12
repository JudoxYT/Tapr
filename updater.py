"""Updates checken en installeren via GitHub Releases."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from paths import APP_DIR, FROZEN
from version import APP_NAME, GITHUB_REPO, __version__

# Deze mappen worden bij een update nooit overschreven.
KEEP = {".venv", "ffmpeg", ".git", "__pycache__", ".github"}


def parse_version(v: str) -> tuple:
    parts = []
    for p in v.strip().lstrip("vV").split("-")[0].split("."):
        digits = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def repo_configured() -> bool:
    return "JOUW-GITHUB-NAAM" not in GITHUB_REPO and "/" in GITHUB_REPO


def _open(url: str, timeout: int = 15):
    req = urllib.request.Request(url, headers={
        "User-Agent": f"{APP_NAME}/{__version__}",
        "Accept": "application/vnd.github+json",
    })
    return urllib.request.urlopen(req, timeout=timeout)


def check_for_update():
    """Geeft info over een nieuwere release terug, of None als je up-to-date bent."""
    if not repo_configured():
        return None
    with _open(f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest") as r:
        data = json.load(r)
    tag = data.get("tag_name") or ""
    if parse_version(tag) <= parse_version(__version__):
        return None
    asset = None
    for a in data.get("assets", []):
        name = a.get("name", "").lower()
        if FROZEN and name.endswith(".exe") and "setup" in name:
            asset = a["browser_download_url"]  # geïnstalleerde versie: nieuwe installer
        elif not FROZEN and name.endswith(".zip"):
            asset = a["browser_download_url"]  # broncode-versie: zip met de bestanden
    if FROZEN and not asset:
        return None
    return {
        "version": tag.lstrip("vV"),
        "notes": data.get("body") or "",
        "page": data.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases",
        "download_url": asset or data.get("zipball_url"),
    }


def _download(url, dest, progress=None):
    with _open(url, timeout=60) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while chunk := r.read(1 << 16):
            f.write(chunk)
            done += len(chunk)
            if progress and total:
                progress(done / total)


def install_update(info: dict, progress=None):
    """Broncode: zet de nieuwe bestanden over de huidige heen en geeft None terug.
    Geïnstalleerd: downloadt de nieuwe Setup.exe en geeft het pad terug."""
    if FROZEN:
        dest = Path(tempfile.mkdtemp(prefix="tapr_setup_")) / f"Tapr-Setup-v{info['version']}.exe"
        _download(info["download_url"], dest, progress)
        return str(dest)

    tmp = Path(tempfile.mkdtemp(prefix="tapr_update_"))
    try:
        zpath = tmp / "update.zip"
        _download(info["download_url"], zpath, progress)

        extract = (tmp / "x").resolve()
        with zipfile.ZipFile(zpath) as z:
            for name in z.namelist():  # bescherming tegen kwaadaardige paden
                if not str((extract / name).resolve()).startswith(str(extract)):
                    raise RuntimeError("Ongeldig updatebestand.")
            z.extractall(extract)

        candidates = [p.parent for p in extract.rglob("app.py")
                      if (p.parent / "version.py").exists()]
        if not candidates:
            raise RuntimeError("De update bevat geen geldige versie van de app.")
        root = min(candidates, key=lambda p: len(p.parts))

        for item in root.iterdir():
            if item.name in KEEP:
                continue
            dest = APP_DIR / item.name
            if item.is_dir():
                shutil.copytree(item, dest, dirs_exist_ok=True)
            else:
                shutil.copy2(item, dest)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return None


def restart_app(installer=None) -> None:
    """Geïnstalleerd: draait de nieuwe installer stil (die start Tapr daarna weer).
    Broncode: start de app opnieuw via start.bat (die ook nieuwe dependencies installeert)."""
    if installer:
        subprocess.Popen([installer, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-"])
        return
    bat = APP_DIR / "start.bat"
    if os.name == "nt" and bat.exists():
        subprocess.Popen(["cmd", "/c", "start", "/min", "", str(bat)], cwd=APP_DIR,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    else:
        subprocess.Popen([sys.executable, str(APP_DIR / "app.py")], cwd=APP_DIR)
