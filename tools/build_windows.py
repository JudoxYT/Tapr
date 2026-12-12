"""Bouwt Tapr.exe (PyInstaller) en de installer Tapr-Setup-vX.Y.Z.exe (Inno Setup).

Gebruik (Windows):
    pip install -r requirements.txt pyinstaller deno
    python tools/build_windows.py

Inno Setup 6 moet geïnstalleerd zijn (winget install JRSoftware.InnoSetup).
GitHub Actions draait dit automatisch bij elke nieuwe versietag.
"""
import importlib.metadata as md
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
DIST = ROOT / "dist"


def version():
    text = (ROOT / "version.py").read_text(encoding="utf-8")
    return re.search(r'__version__\s*=\s*"([^"]+)"', text).group(1)


def find_iscc():
    candidates = [shutil.which("iscc"),
                  r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
                  r"C:\Program Files\Inno Setup 6\ISCC.exe",
                  os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe")]
    return next((c for c in candidates if c and Path(c).exists()), None)


def main():
    ver = version()
    print(f"== Tapr {ver} bouwen ==")
    os.chdir(ROOT)
    shutil.rmtree(BUILD, ignore_errors=True)
    shutil.rmtree(DIST / "Tapr", ignore_errors=True)
    BUILD.mkdir()

    # Welke yt-dlp-versie zit erin? (zodat de app weet wanneer een download nieuwer is)
    bundled = {p: md.version(p) for p in ("yt-dlp", "yt-dlp-ejs")}
    (BUILD / "bundled_versions.json").write_text(json.dumps(bundled), encoding="utf-8")
    print("yt-dlp:", bundled)

    from deno import find_deno_bin
    deno = find_deno_bin()
    sep = os.pathsep
    args = [
        str(ROOT / "app.py"), "--noconfirm", "--clean", "--windowed",
        "--name", "Tapr", "--icon", str(ROOT / "assets" / "icon.ico"),
        "--distpath", str(DIST), "--workpath", str(BUILD / "work"), "--specpath", str(BUILD),
        "--add-data", f"{ROOT / 'assets'}{sep}assets",
        "--add-data", f"{BUILD / 'bundled_versions.json'}{sep}.",
        "--add-binary", f"{deno}{sep}.",
        "--collect-all", "customtkinter",
        "--collect-all", "yt_dlp",
        "--collect-all", "yt_dlp_ejs",
        "--hidden-import", "PIL._tkinter_finder",
    ]
    import PyInstaller.__main__
    PyInstaller.__main__.run(args)

    if os.name != "nt":
        print("Geen Windows: installer wordt overgeslagen.")
        return
    iscc = find_iscc()
    if not iscc:
        sys.exit("Inno Setup niet gevonden. Installeer het met: winget install JRSoftware.InnoSetup")
    subprocess.run([iscc, f"/DMyAppVersion={ver}", str(ROOT / "installer" / "Tapr.iss")], check=True)
    print(f"Klaar: {DIST / f'Tapr-Setup-v{ver}.exe'}")


if __name__ == "__main__":
    main()
