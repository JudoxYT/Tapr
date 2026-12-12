"""Houdt yt-dlp up-to-date in de geïnstalleerde versie.

Sites zoals YouTube veranderen vaak, en dan heeft yt-dlp een update nodig. De .exe kan
niet via pip bijwerken, dus downloadt Tapr nieuwe versies van yt-dlp zelf (van PyPI)
naar %LOCALAPPDATA%\\Tapr\\lib. Bij de volgende start worden die gebruikt.
"""
import hashlib
import json
import shutil
import sys
import urllib.request
import zipfile

from paths import DATA_DIR, FROZEN, RES_DIR

LIB = DATA_DIR / "lib"
STATE = LIB / "state.json"
PACKAGES = {"yt-dlp": "yt_dlp", "yt-dlp-ejs": "yt_dlp_ejs"}


def _v(s):
    out = []
    for part in str(s).split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        out.append(int(digits) if digits else 0)
    return tuple(out)


def _load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_state(state):
    LIB.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def bundled_versions():
    return _load(RES_DIR / "bundled_versions.json")


def activate():
    """Roep aan vóór 'import yt_dlp'. Zet nieuwere gedownloade versies voorrang."""
    if not FROZEN:
        return {}
    state, bundled, active = _load(STATE), bundled_versions(), {}
    for pkg in PACKAGES:
        entry = state.get(pkg)
        if entry and _v(entry["version"]) > _v(bundled.get(pkg, "0")) and (LIB / entry["dir"]).exists():
            sys.path.insert(0, str(LIB / entry["dir"]))
            active[pkg] = entry["version"]
    if active:
        try:
            import yt_dlp  # noqa: F401  (testen of de nieuwe versie werkt)
        except Exception:
            # Kapotte update: terug naar de meegeleverde versie.
            for pkg in active:
                path = str(LIB / state[pkg]["dir"])
                if path in sys.path:
                    sys.path.remove(path)
                state.pop(pkg, None)
            for mod in [m for m in sys.modules if m.split(".")[0] in PACKAGES.values()]:
                del sys.modules[mod]
            _save_state(state)
            return {}
    return active


def check_and_download():
    """Downloadt nieuwere versies. Geeft een lijst van (pakket, versie) terug."""
    if not FROZEN:
        return []
    bundled, state, updated = bundled_versions(), _load(STATE), []
    for pkg in PACKAGES:
        req = urllib.request.Request(f"https://pypi.org/pypi/{pkg}/json", headers={"User-Agent": "Tapr"})
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.load(r)
        latest = data["info"]["version"]
        have = max(bundled.get(pkg, "0"), state.get(pkg, {}).get("version", "0"), key=_v)
        if _v(latest) <= _v(have):
            continue
        wheel = next((u for u in data["urls"] if u["packagetype"] == "bdist_wheel"
                      and u["filename"].endswith("py3-none-any.whl")), None)
        if not wheel:
            continue
        with urllib.request.urlopen(wheel["url"], timeout=60) as r:
            blob = r.read()
        if hashlib.sha256(blob).hexdigest() != wheel["digests"]["sha256"]:
            raise RuntimeError(f"Controle van {pkg} mislukt.")
        target = LIB / f"{pkg}-{latest}"
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True)
        tmp = LIB / f"{pkg}.whl"
        tmp.write_bytes(blob)
        with zipfile.ZipFile(tmp) as z:
            z.extractall(target)
        tmp.unlink()
        state[pkg] = {"version": latest, "dir": target.name}
        updated.append((pkg, latest))
    if updated:
        _save_state(state)
        keep = {e["dir"] for e in state.values()}
        for d in LIB.iterdir():
            if d.is_dir() and d.name not in keep:
                shutil.rmtree(d, ignore_errors=True)
    return updated
