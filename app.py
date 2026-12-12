"""Tapr: links van YouTube, TikTok enz. downloaden als MP3, MP4 en meer."""
import io
import json
import os
import queue
import subprocess
import sys
import threading
import urllib.request
import webbrowser
from pathlib import Path

from paths import APP_DIR, FROZEN, RES_DIR

# Zonder consolevenster (pythonw / .exe) bestaan stdout en stderr niet; yt-dlp verwacht ze wel.
for _name in ("stdout", "stderr"):
    if getattr(sys, _name) is None:
        setattr(sys, _name, open(os.devnull, "w", encoding="utf-8"))

# Zorg dat tools uit de eigen omgeving (zoals deno) gevonden worden.
os.environ["PATH"] = os.pathsep.join([os.path.dirname(sys.executable), str(RES_DIR),
                                      os.environ.get("PATH", "")])

# In de geïnstalleerde versie: een nieuwere, gedownloade yt-dlp voorrang geven.
import ytdlp_update
YTDLP_ACTIVE = ytdlp_update.activate()

if os.name == "nt":
    # Eigen app-ID, zodat Windows het Tapr-logo in de taakbalk toont (niet dat van Python).
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("JudoxYT.Tapr")
    except Exception:
        pass

import customtkinter as ctk
from PIL import Image, ImageDraw
from tkinter import filedialog, PhotoImage

import downloader as dl
import ffmpeg_setup
import updater
from version import APP_NAME, GITHUB_REPO, __version__

ASSETS = RES_DIR / "assets"
SETTINGS_FILE = Path(os.getenv("APPDATA") or Path.home() / ".config") / APP_NAME / "settings.json"
UPDATE_INTERVAL = 6 * 60 * 60  # elke 6 uur opnieuw checken

# ---------- stijl ----------
BG = "#0f0e17"
SURFACE = "#181624"
SURFACE_2 = "#221f33"
BORDER = "#2a2740"
TEXT = "#ecebf5"
MUTED = "#8b88a3"
ACCENT = "#8b5cf6"
ACCENT_HOVER = "#7c3aed"
ACCENT_SOFT = "#c4b5fd"
OK = "#22c55e"
ERR = "#f05252"
FAMILY = "Segoe UI" if os.name == "nt" else None


def font(size=13, weight="normal"):
    return ctk.CTkFont(family=FAMILY, size=size, weight=weight) if FAMILY else \
        ctk.CTkFont(size=size, weight=weight)


_icon_cache = {}


def icon(name, size=18):
    key = (name, size)
    if key not in _icon_cache:
        path = ASSETS / "icons" / f"{name}.png"
        img = Image.open(path) if path.exists() else Image.new("RGBA", (40, 40))
        _icon_cache[key] = ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))
    return _icon_cache[key]


def logo_image(size, alpha=1.0):
    path = ASSETS / "logo-256.png"
    img = Image.open(path).convert("RGBA") if path.exists() else Image.new("RGBA", (256, 256))
    if alpha < 1:
        a = img.getchannel("A").point(lambda v: int(v * alpha))
        img.putalpha(a)
    return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))


def rounded(img, radius):
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, *img.size), radius=radius, fill=255)
    img = img.convert("RGBA")
    img.putalpha(mask)
    return img


THUMB = (104, 58)


def placeholder_thumb(kind):
    w, h = THUMB[0] * 2, THUMB[1] * 2
    tile = Image.new("RGBA", (w, h), SURFACE_2)
    ic_path = ASSETS / "icons" / ("music_muted.png" if kind == "audio" else "video_muted.png")
    if ic_path.exists():
        ic = Image.open(ic_path).resize((40, 40))
        tile.paste(ic, ((w - 40) // 2, (h - 40) // 2), ic)
    tile = rounded(tile, 16)
    return ctk.CTkImage(light_image=tile, dark_image=tile, size=THUMB)


def thumb_from_url(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        img = Image.open(io.BytesIO(r.read())).convert("RGB")
    tw, th = THUMB[0] * 2, THUMB[1] * 2
    scale = max(tw / img.width, th / img.height)
    img = img.resize((max(tw, int(img.width * scale)), max(th, int(img.height * scale))), Image.LANCZOS)
    left, top = (img.width - tw) // 2, (img.height - th) // 2
    return rounded(img.crop((left, top, left + tw, top + th)), 16)


def default_settings():
    downloads = Path.home() / "Downloads"
    return {
        "outdir": str(downloads if downloads.exists() else Path.home()),
        "kind": "audio",
        "audio_fmt": "MP3", "audio_q": "320 kbps",
        "video_fmt": "MP4", "video_q": "1080p",
        "meta": True, "compat": True, "playlist": False,
        "auto_update": False,
    }


def load_settings():
    s = default_settings()
    try:
        s.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
    except Exception:
        pass
    return s


def open_path(path):
    try:
        if os.name == "nt":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass


def reveal_file(path):
    if os.name == "nt" and path and os.path.exists(path):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    else:
        open_path(os.path.dirname(path) if path else "")


def set_window_icon(win):
    ico = ASSETS / "icon.ico"
    if os.name == "nt" and ico.exists():
        try:
            win.iconbitmap(str(ico))
            # CustomTkinter zet na ~200 ms zijn eigen icoon; daarna het onze terugzetten.
            win.after(300, lambda: win.iconbitmap(str(ico)))
        except Exception:
            pass
    else:
        png = ASSETS / "logo-256.png"
        if png.exists():
            try:
                win._tapr_icon = PhotoImage(file=str(png))
                win.iconphoto(True, win._tapr_icon)
            except Exception:
                pass


def icon_button(master, name, command, size=18, width=36, **kw):
    return ctk.CTkButton(master, text="", image=icon(name, size), width=width, height=width,
                         corner_radius=10, fg_color="transparent", hover_color=SURFACE_2,
                         command=command, **kw)


# ---------- downloadkaart ----------
class JobCard(ctk.CTkFrame):
    def __init__(self, master, app, job):
        super().__init__(master, fg_color=SURFACE, corner_radius=14, border_width=1, border_color=BORDER)
        self.app, self.job = app, job
        self.thumb_loaded = False
        self.grid_columnconfigure(1, weight=1)

        self.thumb = ctk.CTkLabel(self, text="", image=placeholder_thumb(job.kind))
        self.thumb.grid(row=0, column=0, rowspan=3, padx=(12, 12), pady=12)

        self.title = ctk.CTkLabel(self, text=job.url, anchor="w", font=font(14, "bold"), text_color=TEXT)
        self.title.grid(row=0, column=1, sticky="ew", pady=(12, 0))

        meta = ctk.CTkFrame(self, fg_color="transparent")
        meta.grid(row=1, column=1, sticky="ew", pady=(2, 0))
        badge = f"{job.fmt} · {job.quality.replace(' kbps', 'k').replace(' (4K)', '')}"
        if job.playlist:
            badge += " · playlist"
        ctk.CTkLabel(meta, text=badge, fg_color=SURFACE_2, corner_radius=6, height=20,
                     text_color=ACCENT_SOFT, font=font(11, "bold")).pack(side="left", ipadx=6)
        self.status = ctk.CTkLabel(meta, text="In de wachtrij", text_color=MUTED, anchor="w", font=font(12))
        self.status.pack(side="left", padx=(8, 0), fill="x", expand=True)

        self.bar = ctk.CTkProgressBar(self, height=4, corner_radius=2, fg_color=SURFACE_2,
                                      progress_color=SURFACE_2)
        self.bar.set(0)
        self.bar.grid(row=2, column=1, sticky="ew", pady=(8, 12))

        self.button = icon_button(self, "close_muted", self.on_button)
        self.button.grid(row=0, column=2, rowspan=3, padx=(8, 12))

        for w in (self, self.thumb, self.title):
            w.bind("<Double-Button-1>", lambda e: self.job.state == "klaar" and reveal_file(self.job.filepath))

    def update_from(self, upd):
        if upd.get("title"):
            t = upd["title"]
            self.title.configure(text=t if len(t) <= 58 else t[:55] + "…")
        if upd.get("thumb") and not self.thumb_loaded:
            self.thumb_loaded = True
            url = upd["thumb"]

            def load():
                try:
                    img = thumb_from_url(url)
                    self.app.ui(lambda: self.winfo_exists() and self.thumb.configure(
                        image=ctk.CTkImage(light_image=img, dark_image=img, size=THUMB)))
                except Exception:
                    pass
            threading.Thread(target=load, daemon=True).start()
        if "status" in upd:
            self.status.configure(text=upd["status"], text_color=upd.get("color", MUTED))
        if "progress" in upd:
            p = upd["progress"]
            if p is None:
                if self.bar.cget("mode") != "indeterminate":
                    self.bar.configure(mode="indeterminate")
                    self.bar.start()
            else:
                if self.bar.cget("mode") != "determinate":
                    self.bar.stop()
                    self.bar.configure(mode="determinate")
                self.bar.set(p)

        state = self.job.state
        if state == "wacht":
            self.bar.configure(progress_color=SURFACE_2)
        elif state == "bezig":
            self.bar.configure(progress_color=ACCENT)
        elif state == "klaar":
            self.button.configure(image=icon("folder", 18))
            self.bar.configure(progress_color=OK)
        elif state == "fout":
            self.button.configure(image=icon("retry", 18))
            self.bar.configure(progress_color=ERR)
        elif state == "geannuleerd":
            self.button.configure(image=icon("retry", 18))
            self.bar.configure(progress_color=MUTED)

    def on_button(self):
        state = self.job.state
        if state == "klaar":
            reveal_file(self.job.filepath)
        elif state == "bezig":
            self.job.cancel = True
            self.status.configure(text="Annuleren…")
        elif state in ("fout", "geannuleerd"):
            self.app.retry(self.job)
        else:  # nog in de wachtrij
            self.app.remove(self.job)


# ---------- instellingen ----------
class SettingsWindow(ctk.CTkToplevel):
    def __init__(self, app):
        super().__init__(app, fg_color=BG)
        self.app = app
        self.title("Instellingen")
        self.geometry("460x420")
        self.resizable(False, False)
        self.transient(app)
        set_window_icon(self)
        self.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self, text="Instellingen", font=font(20, "bold"), text_color=TEXT,
                     anchor="w").grid(row=0, column=0, sticky="ew", padx=24, pady=(22, 14))

        # Downloadmap
        sec = self.section(1, "Downloadmap")
        sec.grid_columnconfigure(0, weight=1)
        self.folder = ctk.CTkLabel(sec, text=app.settings["outdir"], anchor="w", text_color=TEXT, font=font(12))
        self.folder.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 14))
        ctk.CTkButton(sec, text="Wijzigen", width=90, height=32, corner_radius=8, fg_color=SURFACE_2,
                      hover_color=BORDER, text_color=TEXT, font=font(12),
                      command=self.choose).grid(row=1, column=1, padx=(8, 16), pady=(0, 14))

        # Updates
        sec = self.section(2, "Updates")
        sec.grid_columnconfigure(0, weight=1)
        self.auto = ctk.CTkSwitch(sec, text="Automatisch updaten", font=font(13), text_color=TEXT,
                                  progress_color=ACCENT, variable=app.auto_var, command=app.save_choice)
        self.auto.grid(row=1, column=0, columnspan=2, sticky="w", padx=16)
        ctk.CTkLabel(sec, text="Nieuwe versies worden vanzelf geïnstalleerd zodra er niets aan het\n"
                               "downloaden is. Uit: je krijgt alleen een melding.",
                     font=font(11), text_color=MUTED, justify="left", anchor="w").grid(
            row=2, column=0, columnspan=2, sticky="w", padx=16, pady=(4, 10))
        self.status = ctk.CTkLabel(sec, text=f"Je gebruikt v{__version__}", font=font(12),
                                   text_color=MUTED, anchor="w")
        self.status.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 14))
        ctk.CTkButton(sec, text="Zoek naar updates", width=140, height=32, corner_radius=8,
                      fg_color=SURFACE_2, hover_color=BORDER, text_color=TEXT, font=font(12),
                      command=lambda: app.check_updates(manual=True)).grid(row=3, column=1, padx=(8, 16), pady=(0, 14))

        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.grid(row=3, column=0, sticky="ew", padx=24, pady=(8, 16))
        ctk.CTkLabel(foot, text="", image=logo_image(22)).pack(side="left")
        ctk.CTkLabel(foot, text=f"  {APP_NAME} v{__version__} · open source", font=font(12),
                     text_color=MUTED).pack(side="left")
        ctk.CTkButton(foot, text="GitHub", image=icon("open_muted", 14), compound="right", width=80,
                      height=28, fg_color="transparent", hover_color=SURFACE_2, text_color=MUTED,
                      font=font(12), command=lambda: webbrowser.open(f"https://github.com/{GITHUB_REPO}")
                      ).pack(side="right")
        self.after(50, self.focus_force)

    def section(self, row, title):
        f = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=14, border_width=1, border_color=BORDER)
        f.grid(row=row, column=0, sticky="ew", padx=24, pady=6)
        ctk.CTkLabel(f, text=title.upper(), font=font(11, "bold"), text_color=MUTED, anchor="w").grid(
            row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(12, 6))
        return f

    def choose(self):
        self.app.choose_folder()
        self.folder.configure(text=self.app.settings["outdir"])


# ---------- hoofdvenster ----------
class App(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("dark")
        super().__init__(fg_color=BG)
        self.title(APP_NAME)
        self.geometry("880x700")
        self.minsize(760, 560)
        set_window_icon(self)

        self.settings = load_settings()
        self.jobs = []
        self.cards = {}
        self.events = queue.Queue()
        self.wake = threading.Event()
        self.ffmpeg_dir = ffmpeg_setup.find_ffmpeg()
        self.ffmpeg_ready = threading.Event()
        if self.ffmpeg_dir:
            self.ffmpeg_ready.set()
        self.update_info = None
        self.updating = False
        self.settings_win = None

        self.build_ui()
        self.apply_kind()
        self.bind("<Return>", lambda e: self.add_from_entry())
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        threading.Thread(target=self.worker, daemon=True).start()
        self.after(100, self.poll_events)
        self.after(300, self.ensure_ffmpeg)
        self.after(1500, lambda: self.check_updates(manual=False))
        if FROZEN:
            self.after(4000, self.update_ytdlp)

    # ---------- UI ----------
    def build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(6, weight=1)
        px = 24

        # Kop
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=px, pady=(20, 12))
        ctk.CTkLabel(header, text="", image=logo_image(36)).pack(side="left")
        ctk.CTkLabel(header, text="  Tapr", font=font(24, "bold"), text_color=TEXT).pack(side="left")
        ctk.CTkLabel(header, text=f"v{__version__}", font=font(11, "bold"), text_color=MUTED,
                     fg_color=SURFACE, corner_radius=6, height=20).pack(side="left", padx=(10, 0), ipadx=6, pady=(4, 0))
        icon_button(header, "settings", self.open_settings, size=20, width=38).pack(side="right")

        # Update-melding (verborgen tot er een update is)
        self.banner = ctk.CTkFrame(self, fg_color="#211a3a", corner_radius=12, border_width=1, border_color=ACCENT)
        self.banner.grid_columnconfigure(0, weight=1)
        self.banner_label = ctk.CTkLabel(self.banner, text="", anchor="w", font=font(13, "bold"), text_color=TEXT)
        self.banner_label.grid(row=0, column=0, sticky="ew", padx=16, pady=10)
        self.banner_notes = ctk.CTkButton(self.banner, text="Wat is nieuw", width=100, height=30, corner_radius=8,
                                          fg_color="transparent", hover_color=SURFACE_2, text_color=ACCENT_SOFT,
                                          font=font(12), command=lambda: webbrowser.open(self.update_info["page"]))
        self.banner_notes.grid(row=0, column=1, padx=2)
        self.banner_go = ctk.CTkButton(self.banner, text="Nu updaten", width=110, height=30, corner_radius=8,
                                       fg_color=ACCENT, hover_color=ACCENT_HOVER, font=font(12, "bold"),
                                       command=self.start_update)
        self.banner_go.grid(row=0, column=2, padx=4)
        self.banner_later = icon_button(self.banner, "close_muted", lambda: self.banner.grid_remove(), size=16, width=30)
        self.banner_later.grid(row=0, column=3, padx=(2, 10))

        # Link invoeren
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.grid(row=2, column=0, sticky="ew", padx=px, pady=(0, 12))
        row.grid_columnconfigure(0, weight=1)
        self.input_box = ctk.CTkFrame(row, fg_color=SURFACE, corner_radius=14, border_width=1,
                                      border_color=BORDER, height=54)
        self.input_box.grid(row=0, column=0, sticky="ew")
        self.input_box.grid_columnconfigure(0, weight=1)
        self.entry = ctk.CTkEntry(self.input_box, height=40, border_width=0, fg_color=SURFACE,
                                  text_color=TEXT, font=font(14), placeholder_text_color=MUTED,
                                  placeholder_text="Plak een link van YouTube, TikTok, Twitch, SoundCloud…")
        self.entry.grid(row=0, column=0, sticky="ew", padx=(14, 4), pady=6)
        self.entry.bind("<FocusIn>", lambda e: self.input_box.configure(border_color=ACCENT))
        self.entry.bind("<FocusOut>", lambda e: self.input_box.configure(border_color=BORDER))
        paste = ctk.CTkButton(self.input_box, text="Plakken", image=icon("paste_muted", 16), compound="left",
                              width=96, height=36, corner_radius=10, fg_color=SURFACE_2, hover_color=BORDER,
                              text_color=MUTED, font=font(12), command=self.paste)
        paste.grid(row=0, column=1, padx=(0, 9))
        ctk.CTkButton(row, text="Downloaden", width=150, height=54, corner_radius=14,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER, font=font(15, "bold"),
                      command=self.add_from_entry).grid(row=0, column=1, padx=(10, 0))

        # Opties
        opts = ctk.CTkFrame(self, fg_color="transparent")
        opts.grid(row=3, column=0, sticky="ew", padx=px)
        opts.grid_columnconfigure(3, weight=1)
        self.kind_var = ctk.StringVar(value="Audio" if self.settings["kind"] == "audio" else "Video")
        ctk.CTkSegmentedButton(opts, values=["Audio", "Video"], variable=self.kind_var, height=36,
                               corner_radius=10, font=font(13, "bold"), fg_color=SURFACE,
                               unselected_color=SURFACE, unselected_hover_color=SURFACE_2,
                               selected_color=ACCENT, selected_hover_color=ACCENT_HOVER, text_color=TEXT,
                               command=lambda _: self.apply_kind()).grid(row=0, column=0)
        menu_style = dict(height=36, corner_radius=10, fg_color=SURFACE, button_color=SURFACE,
                          button_hover_color=SURFACE_2, text_color=TEXT, font=font(13),
                          dropdown_fg_color=SURFACE, dropdown_hover_color=SURFACE_2,
                          dropdown_text_color=TEXT, dropdown_font=font(13),
                          command=lambda _: self.save_choice())
        self.fmt_var = ctk.StringVar()
        self.fmt_menu = ctk.CTkOptionMenu(opts, variable=self.fmt_var, width=100, **menu_style)
        self.fmt_menu.grid(row=0, column=1, padx=(10, 0))
        self.q_var = ctk.StringVar()
        self.q_menu = ctk.CTkOptionMenu(opts, variable=self.q_var, width=136, **menu_style)
        self.q_menu.grid(row=0, column=2, padx=(10, 0))

        self.folder_btn = ctk.CTkButton(opts, text="", image=icon("folder_muted", 16), compound="left",
                                        height=36, corner_radius=10, fg_color=SURFACE, hover_color=SURFACE_2,
                                        text_color=TEXT, font=font(13), command=self.choose_folder)
        self.folder_btn.grid(row=0, column=4, sticky="e")
        icon_button(opts, "open_muted", lambda: open_path(self.settings["outdir"]), size=16).grid(
            row=0, column=5, padx=(6, 0))
        self.update_folder_btn()

        switches = ctk.CTkFrame(self, fg_color="transparent")
        switches.grid(row=4, column=0, sticky="ew", padx=px, pady=(12, 4))
        sw_style = dict(font=font(13), text_color=MUTED, progress_color=ACCENT, button_color=TEXT,
                        button_hover_color="#ffffff", fg_color=SURFACE_2, command=self.save_choice)
        self.playlist_var = ctk.BooleanVar(value=self.settings["playlist"])
        ctk.CTkSwitch(switches, text="Hele playlist", variable=self.playlist_var, **sw_style).pack(side="left")
        self.extra_var = ctk.BooleanVar()
        self.extra_switch = ctk.CTkSwitch(switches, text="", variable=self.extra_var, **sw_style)
        self.extra_switch.pack(side="left", padx=(18, 0))
        self.auto_var = ctk.BooleanVar(value=self.settings["auto_update"])

        # Wachtrij-kop
        qhead = ctk.CTkFrame(self, fg_color="transparent")
        qhead.grid(row=5, column=0, sticky="ew", padx=px, pady=(16, 4))
        ctk.CTkLabel(qhead, text="Wachtrij", font=font(15, "bold"), text_color=TEXT).pack(side="left")
        self.count_label = ctk.CTkLabel(qhead, text="", font=font(12), text_color=MUTED)
        self.count_label.pack(side="left", padx=(8, 0))
        self.clear_btn = ctk.CTkButton(qhead, text="Voltooide wissen", width=10, height=26,
                                       fg_color="transparent", hover_color=SURFACE, text_color=MUTED,
                                       font=font(12), command=self.clear_done)

        # Wachtrij
        self.list = ctk.CTkScrollableFrame(self, fg_color="transparent", scrollbar_button_color=BORDER,
                                           scrollbar_button_hover_color=SURFACE_2)
        self.list.grid(row=6, column=0, sticky="nsew", padx=(px - 6, px - 10), pady=(0, 4))
        self.list.grid_columnconfigure(0, weight=1)
        self.empty = ctk.CTkFrame(self.list, fg_color="transparent")
        ctk.CTkLabel(self.empty, text="", image=logo_image(64, alpha=0.35)).pack(pady=(50, 12))
        ctk.CTkLabel(self.empty, text="Nog niets in de wachtrij", font=font(15, "bold"), text_color=TEXT).pack()
        ctk.CTkLabel(self.empty, text="Plak een link hierboven en klik op Downloaden.",
                     font=font(13), text_color=MUTED).pack(pady=(2, 0))
        self.empty.grid(row=0, column=0)

        # Statusregel
        self.foot_label = ctk.CTkLabel(self, text="", text_color=MUTED, anchor="w", font=font(12))
        self.foot_label.grid(row=7, column=0, sticky="ew", padx=px, pady=(2, 12))

    def update_folder_btn(self):
        name = os.path.basename(os.path.normpath(self.settings["outdir"])) or self.settings["outdir"]
        self.folder_btn.configure(text=f" {name[:24]}")

    def update_counts(self):
        active = sum(j.state in ("wacht", "bezig") for j in self.jobs)
        done = sum(j.state == "klaar" for j in self.jobs)
        parts = []
        if active:
            parts.append(f"{active} bezig")
        if done:
            parts.append(f"{done} klaar")
        self.count_label.configure(text=" · ".join(parts))
        if any(j.state in ("klaar", "fout", "geannuleerd") for j in self.jobs):
            self.clear_btn.pack(side="right")
        else:
            self.clear_btn.pack_forget()

    def apply_kind(self):
        audio = self.kind_var.get() == "Audio"
        s = self.settings
        if audio:
            self.fmt_menu.configure(values=dl.AUDIO_FORMATS)
            self.q_menu.configure(values=dl.AUDIO_QUALITIES)
            self.fmt_var.set(s["audio_fmt"])
            self.q_var.set(s["audio_q"])
            self.extra_switch.configure(text="Cover en titel toevoegen")
            self.extra_var.set(s["meta"])
        else:
            self.fmt_menu.configure(values=dl.VIDEO_FORMATS)
            self.q_menu.configure(values=dl.VIDEO_QUALITIES)
            self.fmt_var.set(s["video_fmt"])
            self.q_var.set(s["video_q"])
            self.extra_switch.configure(text="H.264 (werkt overal, ook in Premiere)")
            self.extra_var.set(s["compat"])
        self.save_choice()

    def save_choice(self):
        s = self.settings
        audio = self.kind_var.get() == "Audio"
        s["kind"] = "audio" if audio else "video"
        if audio:
            s["audio_fmt"], s["audio_q"], s["meta"] = self.fmt_var.get(), self.q_var.get(), self.extra_var.get()
        else:
            s["video_fmt"], s["video_q"], s["compat"] = self.fmt_var.get(), self.q_var.get(), self.extra_var.get()
        s["playlist"] = self.playlist_var.get()
        s["auto_update"] = self.auto_var.get()
        try:
            SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
            SETTINGS_FILE.write_text(json.dumps(s, indent=2), encoding="utf-8")
        except Exception:
            pass

    def set_footer(self, text, color=None):
        self.foot_label.configure(text=text, text_color=color or MUTED)
        if self.settings_win is not None and self.settings_win.winfo_exists():
            self.settings_win.status.configure(text=text, text_color=color or MUTED)

    def open_settings(self):
        if self.settings_win is not None and self.settings_win.winfo_exists():
            self.settings_win.focus_force()
            return
        self.settings_win = SettingsWindow(self)

    def choose_folder(self):
        d = filedialog.askdirectory(initialdir=self.settings["outdir"])
        if d:
            self.settings["outdir"] = d
            self.update_folder_btn()
            self.save_choice()

    def paste(self):
        try:
            text = self.clipboard_get()
        except Exception:
            return
        self.entry.delete(0, "end")
        self.entry.insert(0, text.strip())
        self.entry.focus_set()

    # ---------- wachtrij ----------
    def add_from_entry(self):
        text = self.entry.get().strip()
        urls = [u for u in text.split() if u.startswith(("http://", "https://"))]
        if not urls:
            self.set_footer("Dat lijkt geen geldige link. Een link begint met https://", ERR)
            return
        self.entry.delete(0, "end")
        s = self.settings
        audio = s["kind"] == "audio"
        for url in urls:
            self.add_job(dl.Job(url=url, kind=s["kind"],
                                fmt=s["audio_fmt"] if audio else s["video_fmt"],
                                quality=s["audio_q"] if audio else s["video_q"],
                                outdir=s["outdir"], playlist=s["playlist"],
                                meta=s["meta"], compat=s["compat"]))

    def add_job(self, job):
        self.empty.grid_remove()
        self.jobs.append(job)
        self.cards[job.id] = JobCard(self.list, self, job)
        self.relayout()
        self.wake.set()

    def relayout(self):
        for i, job in enumerate(reversed(self.jobs)):  # nieuwste bovenaan
            self.cards[job.id].grid(row=i, column=0, sticky="ew", pady=5, padx=(6, 6))
        if not self.jobs:
            self.empty.grid()
        self.update_counts()

    def remove(self, job):
        if job in self.jobs:
            self.jobs.remove(job)
            self.cards.pop(job.id).destroy()
            self.relayout()

    def clear_done(self):
        for job in [j for j in self.jobs if j.state in ("klaar", "fout", "geannuleerd")]:
            self.jobs.remove(job)
            self.cards.pop(job.id).destroy()
        self.relayout()

    def retry(self, job):
        self.remove(job)
        self.add_job(dl.Job(url=job.url, kind=job.kind, fmt=job.fmt, quality=job.quality,
                            outdir=job.outdir, playlist=job.playlist, meta=job.meta, compat=job.compat))

    def busy(self):
        return any(j.state in ("wacht", "bezig") for j in self.jobs)

    def worker(self):
        while True:
            job = next((j for j in list(self.jobs) if j.state == "wacht"), None)
            if job is None or self.updating:
                self.wake.wait(1)
                self.wake.clear()
                continue
            if not self.ffmpeg_ready.is_set():
                self.events.put((job.id, {"status": "Wachten tot ffmpeg klaar is…", "progress": None}))
                self.ffmpeg_ready.wait()
            job.state = "bezig"
            self.events.put((job.id, {"status": "Link ophalen…", "progress": None}))
            try:
                dl.run_job(job, self.ffmpeg_dir, lambda upd, j=job: self.events.put((j.id, upd)))
                job.state = "klaar"
                name = os.path.basename(job.filepath) if job.filepath else ""
                self.events.put((job.id, {"status": f"Opgeslagen · {name}" if name else "Klaar",
                                          "progress": 1.0, "color": OK}))
            except dl.DownloadCancelled:
                job.state = "geannuleerd"
                self.events.put((job.id, {"status": "Geannuleerd", "progress": 0}))
            except Exception as e:
                job.state = "fout"
                msg = job.error or dl.friendly_error(str(e))
                self.events.put((job.id, {"status": msg, "progress": 0, "color": ERR}))
            self.events.put(("ui", self.update_counts))

    def poll_events(self):
        try:
            while True:
                job_id, upd = self.events.get_nowait()
                if job_id == "ui":
                    upd()
                elif job_id in self.cards:
                    self.cards[job_id].update_from(upd)
        except queue.Empty:
            pass
        self.after(100, self.poll_events)

    def ui(self, fn):
        """Voer fn uit op de UI-thread."""
        self.events.put(("ui", fn))

    # ---------- ffmpeg ----------
    def ensure_ffmpeg(self):
        if self.ffmpeg_dir:
            self.set_footer("Klaar voor gebruik.")
            return
        if not ffmpeg_setup.can_auto_install():
            self.set_footer("ffmpeg niet gevonden. Installeer ffmpeg om te kunnen omzetten.", ERR)
            self.ffmpeg_ready.set()
            return

        def run():
            try:
                path = ffmpeg_setup.install_ffmpeg(
                    lambda p: self.ui(lambda: self.set_footer(f"ffmpeg installeren (eenmalig)… {p * 100:.0f}%")))
                self.ffmpeg_dir = path
                self.ui(lambda: self.set_footer("ffmpeg geïnstalleerd. Klaar voor gebruik.", OK))
            except Exception as e:
                self.ui(lambda: self.set_footer(f"ffmpeg installeren mislukt: {e}", ERR))
            finally:
                self.ffmpeg_ready.set()

        self.set_footer("ffmpeg installeren (eenmalig)…")
        threading.Thread(target=run, daemon=True).start()

    # ---------- yt-dlp bijwerken (geïnstalleerde versie) ----------
    def update_ytdlp(self):
        def run():
            try:
                updated = ytdlp_update.check_and_download()
            except Exception:
                return
            if updated:
                v = dict(updated).get("yt-dlp")
                if v:
                    self.ui(lambda: self.set_footer(
                        f"yt-dlp bijgewerkt naar {v}. Actief na de volgende start van Tapr.", ACCENT_SOFT))
        threading.Thread(target=run, daemon=True).start()
        self.after(UPDATE_INTERVAL * 1000, self.update_ytdlp)

    # ---------- updates ----------
    def check_updates(self, manual):
        if not updater.repo_configured():
            if manual:
                self.set_footer("Updates staan uit: er is geen GitHub-repo ingesteld in version.py.")
            return
        if manual:
            self.set_footer("Zoeken naar updates…")

        def run():
            try:
                info = updater.check_for_update()
            except Exception:
                if manual:
                    self.ui(lambda: self.set_footer("Kon niet naar updates zoeken (geen verbinding?).", ERR))
                return
            self.ui(lambda: self.on_update_result(info, manual))

        threading.Thread(target=run, daemon=True).start()
        if not manual:
            self.after(UPDATE_INTERVAL * 1000, lambda: self.check_updates(manual=False))

    def on_update_result(self, info, manual):
        if not info:
            if manual:
                self.set_footer(f"Je hebt de nieuwste versie (v{__version__}).", OK)
            return
        self.update_info = info
        if self.settings["auto_update"] and not self.busy():
            self.start_update()
        else:
            self.show_banner(f"Nieuwe versie beschikbaar: v{info['version']}")
            if manual:
                self.set_footer(f"Versie {info['version']} is beschikbaar.", ACCENT_SOFT)

    def show_banner(self, text, buttons=True):
        self.banner_label.configure(text=text)
        for b in (self.banner_notes, self.banner_go, self.banner_later):
            b.grid() if buttons else b.grid_remove()
        self.banner.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 12))

    def start_update(self):
        if not self.update_info or self.updating:
            return
        if any(j.state == "bezig" for j in self.jobs):
            self.set_footer("Wacht tot je downloads klaar zijn en klik dan op Nu updaten.", ERR)
            return
        self.updating = True
        info = self.update_info
        self.show_banner(f"Bijwerken naar v{info['version']}…", buttons=False)

        def run():
            try:
                installer = updater.install_update(info, lambda p: self.ui(
                    lambda: self.banner_label.configure(text=f"Bijwerken naar v{info['version']}… {p * 100:.0f}%")))
            except Exception as e:
                def fail(err=e):
                    self.updating = False
                    self.show_banner(f"Update mislukt: {err}")
                self.ui(fail)
                return

            def done():
                self.banner_label.configure(text="Update wordt geïnstalleerd. Tapr start zo opnieuw op…")
                self.after(1200, lambda: self.restart(installer))
            self.ui(done)

        threading.Thread(target=run, daemon=True).start()

    def restart(self, installer=None):
        self.save_choice()
        updater.restart_app(installer)
        self.destroy()

    def on_close(self):
        for j in self.jobs:
            j.cancel = True
        self.save_choice()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
