"""Downloadlogica rond yt-dlp."""
import os
import re
import shutil
from dataclasses import dataclass, field

import yt_dlp
from yt_dlp.utils import DownloadCancelled

AUDIO_FORMATS = ["MP3", "M4A", "WAV", "FLAC", "OPUS"]
VIDEO_FORMATS = ["MP4", "WEBM", "MKV"]
AUDIO_QUALITIES = ["320 kbps", "256 kbps", "192 kbps", "128 kbps"]
VIDEO_QUALITIES = ["Beste", "2160p (4K)", "1440p", "1080p", "720p", "480p", "360p"]

_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_ids = iter(range(1, 10**9))


@dataclass
class Job:
    url: str
    kind: str            # "audio" of "video"
    fmt: str             # bv. "MP3"
    quality: str
    outdir: str
    playlist: bool = False
    meta: bool = True    # audio: cover + info toevoegen
    compat: bool = True  # video: H.264 voorkeur
    id: int = field(default_factory=lambda: next(_ids))
    state: str = "wacht"
    cancel: bool = False
    filepath: str = ""
    error: str = ""


def friendly_error(msg: str) -> str:
    m = _ANSI.sub("", msg or "").replace("ERROR: ", "").strip()
    low = m.lower()
    if "unsupported url" in low:
        return "Deze link wordt niet ondersteund."
    if "private video" in low:
        return "Deze video is privé."
    if "sign in to confirm" in low and "age" in low:
        return "Deze video heeft een leeftijdsgrens en vraagt om in te loggen."
    if "sign in to confirm" in low:
        return "YouTube vraagt om een bot-check. Probeer het later opnieuw."
    if "video unavailable" in low or "not available" in low:
        return "Deze video is niet (meer) beschikbaar."
    if "ffmpeg" in low and ("not found" in low or "not installed" in low):
        return "ffmpeg ontbreekt, dus omzetten lukt niet."
    if "unable to download" in low or "timed out" in low or "getaddrinfo" in low:
        return "Netwerkfout. Check je internetverbinding."
    return m[:220] or "Onbekende fout."


def _find_deno():
    from paths import APP_DIR, RES_DIR
    for d in (RES_DIR, APP_DIR):  # meegeleverd in de installer
        exe = d / ("deno.exe" if os.name == "nt" else "deno")
        if exe.exists():
            return str(exe)
    try:  # geïnstalleerd via pip (broncode-versie)
        from deno import find_deno_bin
        return find_deno_bin()
    except Exception:
        return shutil.which("deno")


def _js_runtimes():
    runtimes = {}
    deno = _find_deno()
    if deno:
        runtimes["deno"] = {"path": deno}
    if shutil.which("node"):
        runtimes["node"] = {}
    return runtimes or None


class _Logger:
    def __init__(self, job):
        self.job = job

    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        self.job.error = friendly_error(msg)


def _height(quality: str):
    m = re.match(r"(\d+)p", quality)
    return int(m.group(1)) if m else None


def build_options(job: Job, ffmpeg_dir, progress_hook, pp_hook) -> dict:
    fmt = job.fmt.lower()
    if job.playlist:
        tmpl = "%(playlist_title|Playlist)s/%(playlist_index|0)03d - %(title).150B.%(ext)s"
    else:
        tmpl = "%(title).150B.%(ext)s"

    opts = {
        "outtmpl": os.path.join(job.outdir, tmpl),
        "noplaylist": not job.playlist,
        "ignoreerrors": "only_download" if job.playlist else False,
        "progress_hooks": [progress_hook],
        "postprocessor_hooks": [pp_hook],
        "logger": _Logger(job),
        "quiet": True,
        "noprogress": True,
        "windowsfilenames": True,
        "retries": 5,
        "fragment_retries": 5,
        "concurrent_fragment_downloads": 4,
    }
    if ffmpeg_dir:
        opts["ffmpeg_location"] = ffmpeg_dir
    runtimes = _js_runtimes()
    if runtimes:
        opts["js_runtimes"] = runtimes

    if job.kind == "audio":
        pp = {"key": "FFmpegExtractAudio", "preferredcodec": fmt}
        if fmt in ("mp3", "m4a", "opus"):
            pp["preferredquality"] = job.quality.split()[0]
        opts["format"] = "bestaudio/best"
        pps = [pp]
        if job.meta and fmt in ("mp3", "m4a", "flac"):
            opts["writethumbnail"] = True
            pps = [{"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"},
                   pp,
                   {"key": "FFmpegMetadata", "add_metadata": True},
                   {"key": "EmbedThumbnail"}]
        opts["postprocessors"] = pps
    else:
        h = _height(job.quality)
        sort = [f"res:{h}"] if h else []
        if job.compat and fmt == "mp4":
            sort += ["vcodec:h264", "acodec:aac"]
        elif fmt == "webm":
            sort += ["vcodec:vp9", "acodec:opus"]
        opts["format"] = "bv*+ba/b"
        if sort:
            opts["format_sort"] = sort
        opts["merge_output_format"] = fmt
        # Zorg dat het eindbestand altijd het gekozen formaat heeft
        container = ({"key": "FFmpegVideoConvertor", "preferedformat": "webm"} if fmt == "webm"
                     else {"key": "FFmpegVideoRemuxer", "preferedformat": fmt})
        opts["postprocessors"] = [container, {"key": "FFmpegMetadata", "add_metadata": True}]
    return opts


def run_job(job: Job, ffmpeg_dir, on_update) -> None:
    """Voert een download uit. on_update(dict) krijgt statusupdates."""

    def prefix(info):
        i, n = info.get("playlist_index"), info.get("n_entries") or info.get("playlist_count")
        return f"[{i}/{n}] " if job.playlist and i and n else ""

    def progress_hook(d):
        if job.cancel:
            raise DownloadCancelled("Geannuleerd")
        info = d.get("info_dict") or {}
        upd = {"title": info.get("title"), "thumb": info.get("thumbnail"),
               "channel": info.get("uploader") or info.get("channel")}
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            frac = (d.get("downloaded_bytes") or 0) / total if total else None
            bits = [f"{frac * 100:.0f}%" if frac is not None else "Bezig"]
            if d.get("speed"):
                bits.append(f"{d['speed'] / 1048576:.1f} MB/s")
            if d.get("eta") is not None:
                bits.append(f"nog {int(d['eta'])}s")
            upd.update(progress=frac, status=prefix(info) + "Downloaden · " + " · ".join(bits))
        elif d["status"] == "finished":
            upd.update(progress=1.0, status=prefix(info) + "Omzetten…")
        on_update(upd)

    def pp_hook(d):
        if job.cancel:
            raise DownloadCancelled("Geannuleerd")
        info = d.get("info_dict") or {}
        if d["status"] == "finished" and info.get("filepath"):
            job.filepath = info["filepath"]

    opts = build_options(job, ffmpeg_dir, progress_hook, pp_hook)
    with yt_dlp.YoutubeDL(opts) as ydl:
        code = ydl.download([job.url])
    if code and not job.filepath:
        raise RuntimeError(job.error or "Download mislukt.")
