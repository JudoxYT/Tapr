"""Tapr: links van YouTube, TikTok enz. downloaden als MP3, MP4 en meer."""
import json
import os
import queue
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

# Zorg dat tools uit de eigen omgeving (zoals deno) gevonden worden.
os.environ["PATH"] = os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", "")

import customtkinter as ctk
from tkinter import filedialog

import downloader as dl
import ffmpeg_setup
import updater
from version import APP_NAME, __version__

APP_DIR = Path(__file__).resolve().parent
SETTINGS_FILE = Path(os.getenv("APPDATA") or Path.home() / ".config") / APP_NAME / "settings.json"
UPDATE_INTERVAL = 6 * 60 * 60  # elke 6 uur opnieuw checken

ACCENT = "#8b5cf6"
ACCENT_HOVER = "#7c3aed"
CARD = ("#ececf1", "#1e1b2e")
MUTED = ("#6b7280", "#a1a1b5")
OK = "#22c55e"
ERR = "#ef4444"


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


class JobCard(ctk.CTkFrame):
    def __init__(self, master, app, job):
        super().__init__(master, fg_color=CARD, corner_radius=12)
        self.app, self.job = app, job
        self.grid_columnconfigure(0, weight=1)

        badge = f"{job.fmt} · {job.quality}" + (" · playlist" if job.playlist else "")
        self.title = ctk.CTkLabel(self, text=job.url, anchor="w",
                                  font=ctk.CTkFont(size=14, weight="bold"))
        self.title.grid(row=0, column=0, sticky="ew", padx=(14, 6), pady=(10, 0))
        self.badge = ctk.CTkLabel(self, text=badge, text_color=MUTED, anchor="e",
                                  font=ctk.CTkFont(size=12))
        self.badge.grid(row=0, column=1, sticky="e", padx=6, pady=(10, 0))
        self.button = ctk.CTkButton(self, text="✕", width=34, height=28, fg_color="transparent",
                                    hover_color=("#d4d4dc", "#2e2a44"), text_color=MUTED,
                                    command=self.on_button)
        self.button.grid(row=0, column=2, rowspan=2, padx=(0, 10), pady=(10, 0))

        self.status = ctk.CTkLabel(self, text="In de wachtrij", text_color=MUTED, anchor="w",
                                   font=ctk.CTkFont(size=12))
        self.status.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14)
        self.bar = ctk.CTkProgressBar(self, height=6, progress_color=ACCENT)
        self.bar.set(0)
        self.bar.grid(row=2, column=0, columnspan=3, sticky="ew", padx=14, pady=(4, 12))

    def update_from(self, upd):
        if upd.get("title"):
            t = upd["title"]
            self.title.configure(text=t if len(t) <= 70 else t[:67] + "…")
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
        if state == "klaar":
            self.button.configure(text="📂", text_color=OK)
            self.bar.configure(progress_color=OK)
        elif state in ("fout", "geannuleerd"):
            self.button.configure(text="↻", text_color=MUTED)
            self.bar.configure(progress_color=ERR if state == "fout" else MUTED)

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


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title(f"{APP_NAME} {__version__}")
        self.geometry("820x640")
        self.minsize(680, 500)
        icon = APP_DIR / "assets" / "icon.ico"
        if os.name == "nt" and icon.exists():
            try:
                self.iconbitmap(str(icon))
            except Exception:
                pass

        self.settings = load_settings()
        self.jobs = []          # alle jobs, in volgorde
        self.cards = {}
        self.events = queue.Queue()
        self.wake = threading.Event()
        self.ffmpeg_dir = ffmpeg_setup.find_ffmpeg()
        self.ffmpeg_ready = threading.Event()
        if self.ffmpeg_dir:
            self.ffmpeg_ready.set()
        self.update_info = None
        self.updating = False

        self.build_ui()
        self.apply_kind()
        self.bind("<Return>", lambda e: self.add_from_entry())
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        threading.Thread(target=self.worker, daemon=True).start()
        self.after(100, self.poll_events)
        self.after(300, self.ensure_ffmpeg)
        self.after(1500, lambda: self.check_updates(manual=False))

    # ---------- UI ----------
    def build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)
        pad = {"padx": 20}

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(16, 4), **pad)
        ctk.CTkLabel(header, text=APP_NAME, font=ctk.CTkFont(size=26, weight="bold"),
                     text_color=ACCENT).pack(side="left")
        ctk.CTkLabel(header, text=f"  v{__version__}", text_color=MUTED).pack(side="left", pady=(8, 0))

        # Update-melding (verborgen tot er een update is)
        self.banner = ctk.CTkFrame(self, fg_color=("#ede9fe", "#2b2350"), corner_radius=10)
        self.banner.grid_columnconfigure(0, weight=1)
        self.banner_label = ctk.CTkLabel(self.banner, text="", anchor="w",
                                         font=ctk.CTkFont(size=13, weight="bold"))
        self.banner_label.grid(row=0, column=0, sticky="ew", padx=14, pady=10)
        self.banner_notes = ctk.CTkButton(self.banner, text="Wat is nieuw", width=100,
                                          fg_color="transparent", border_width=1,
                                          border_color=ACCENT, text_color=("#4c1d95", "#ddd6fe"),
                                          command=lambda: webbrowser.open(self.update_info["page"]))
        self.banner_notes.grid(row=0, column=1, padx=4)
        self.banner_go = ctk.CTkButton(self.banner, text="Nu updaten", width=110,
                                       fg_color=ACCENT, hover_color=ACCENT_HOVER,
                                       command=self.start_update)
        self.banner_go.grid(row=0, column=2, padx=4)
        self.banner_later = ctk.CTkButton(self.banner, text="Later", width=60, fg_color="transparent",
                                          text_color=MUTED, hover_color=("#ddd6fe", "#3b3266"),
                                          command=lambda: self.banner.grid_remove())
        self.banner_later.grid(row=0, column=3, padx=(4, 10))

        # Link invoeren
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.grid(row=2, column=0, sticky="ew", pady=(8, 6), **pad)
        row.grid_columnconfigure(0, weight=1)
        self.entry = ctk.CTkEntry(row, height=42, corner_radius=10,
                                  placeholder_text="Plak hier een link (YouTube, TikTok, Twitch, SoundCloud…)")
        self.entry.grid(row=0, column=0, sticky="ew")
        ctk.CTkButton(row, text="Plakken", width=90, height=42, corner_radius=10,
                      fg_color=("#d4d4dc", "#2e2a44"), text_color=("#111", "#eee"),
                      hover_color=("#c4c4cc", "#3b3658"),
                      command=self.paste).grid(row=0, column=1, padx=(8, 0))
        ctk.CTkButton(row, text="Downloaden", width=130, height=42, corner_radius=10,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=ctk.CTkFont(size=14, weight="bold"),
                      command=self.add_from_entry).grid(row=0, column=2, padx=(8, 0))

        # Opties
        opts = ctk.CTkFrame(self, fg_color=CARD, corner_radius=12)
        opts.grid(row=3, column=0, sticky="ew", pady=6, **pad)
        self.kind_var = ctk.StringVar(value="Audio" if self.settings["kind"] == "audio" else "Video")
        ctk.CTkSegmentedButton(opts, values=["Audio", "Video"], variable=self.kind_var,
                               selected_color=ACCENT, selected_hover_color=ACCENT_HOVER,
                               command=lambda _: self.apply_kind()).grid(row=0, column=0, padx=12, pady=12)
        self.fmt_var = ctk.StringVar()
        self.fmt_menu = ctk.CTkOptionMenu(opts, variable=self.fmt_var, width=100, fg_color=ACCENT,
                                          button_color=ACCENT_HOVER, command=lambda _: self.save_choice())
        self.fmt_menu.grid(row=0, column=1, padx=6)
        self.q_var = ctk.StringVar()
        self.q_menu = ctk.CTkOptionMenu(opts, variable=self.q_var, width=130, fg_color=ACCENT,
                                        button_color=ACCENT_HOVER, command=lambda _: self.save_choice())
        self.q_menu.grid(row=0, column=2, padx=6)
        self.playlist_var = ctk.BooleanVar(value=self.settings["playlist"])
        ctk.CTkCheckBox(opts, text="Hele playlist", variable=self.playlist_var, fg_color=ACCENT,
                        hover_color=ACCENT_HOVER, command=self.save_choice).grid(row=0, column=3, padx=10)
        self.extra_var = ctk.BooleanVar()
        self.extra_box = ctk.CTkCheckBox(opts, text="", variable=self.extra_var, fg_color=ACCENT,
                                         hover_color=ACCENT_HOVER, command=self.save_choice)
        self.extra_box.grid(row=0, column=4, padx=(4, 12))

        folder = ctk.CTkFrame(opts, fg_color="transparent")
        folder.grid(row=1, column=0, columnspan=5, sticky="ew", padx=12, pady=(0, 12))
        folder.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(folder, text="Opslaan in:", text_color=MUTED).grid(row=0, column=0, padx=(0, 8))
        self.folder_label = ctk.CTkLabel(folder, text=self.settings["outdir"], anchor="w")
        self.folder_label.grid(row=0, column=1, sticky="ew")
        ctk.CTkButton(folder, text="Wijzigen", width=80, fg_color="transparent", border_width=1,
                      border_color=ACCENT, command=self.choose_folder).grid(row=0, column=2, padx=4)
        ctk.CTkButton(folder, text="Open map", width=80, fg_color="transparent", border_width=1,
                      border_color=ACCENT,
                      command=lambda: open_path(self.settings["outdir"])).grid(row=0, column=3, padx=(4, 0))

        # Wachtrij
        self.list = ctk.CTkScrollableFrame(self, fg_color="transparent", label_text="")
        self.list.grid(row=4, column=0, sticky="nsew", pady=(6, 0), padx=12)
        self.list.grid_columnconfigure(0, weight=1)
        self.empty = ctk.CTkLabel(self.list, text="Nog niets in de wachtrij.\nPlak een link en klik op Downloaden.",
                                  text_color=MUTED, font=ctk.CTkFont(size=14))
        self.empty.grid(row=0, column=0, pady=60)

        # Footer
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.grid(row=5, column=0, sticky="ew", pady=(6, 12), **pad)
        foot.grid_columnconfigure(0, weight=1)
        self.foot_label = ctk.CTkLabel(foot, text="", text_color=MUTED, anchor="w",
                                       font=ctk.CTkFont(size=12))
        self.foot_label.grid(row=0, column=0, sticky="ew")
        self.auto_var = ctk.BooleanVar(value=self.settings["auto_update"])
        ctk.CTkCheckBox(foot, text="Automatisch updaten", variable=self.auto_var, fg_color=ACCENT,
                        hover_color=ACCENT_HOVER, font=ctk.CTkFont(size=12),
                        command=self.save_choice).grid(row=0, column=1, padx=10)
        ctk.CTkButton(foot, text="Zoek naar updates", width=130, height=26, fg_color="transparent",
                      border_width=1, border_color=MUTED[1], text_color=MUTED,
                      font=ctk.CTkFont(size=12),
                      command=lambda: self.check_updates(manual=True)).grid(row=0, column=2)

    def apply_kind(self):
        audio = self.kind_var.get() == "Audio"
        s = self.settings
        if audio:
            self.fmt_menu.configure(values=dl.AUDIO_FORMATS)
            self.q_menu.configure(values=dl.AUDIO_QUALITIES)
            self.fmt_var.set(s["audio_fmt"])
            self.q_var.set(s["audio_q"])
            self.extra_box.configure(text="Cover + info toevoegen")
            self.extra_var.set(s["meta"])
        else:
            self.fmt_menu.configure(values=dl.VIDEO_FORMATS)
            self.q_menu.configure(values=dl.VIDEO_QUALITIES)
            self.fmt_var.set(s["video_fmt"])
            self.q_var.set(s["video_q"])
            self.extra_box.configure(text="H.264 (werkt overal, ook Premiere)")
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

    def choose_folder(self):
        d = filedialog.askdirectory(initialdir=self.settings["outdir"])
        if d:
            self.settings["outdir"] = d
            self.folder_label.configure(text=d)
            self.save_choice()

    def paste(self):
        try:
            text = self.clipboard_get()
        except Exception:
            return
        self.entry.delete(0, "end")
        self.entry.insert(0, text.strip())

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
            job = dl.Job(url=url, kind=s["kind"],
                         fmt=s["audio_fmt"] if audio else s["video_fmt"],
                         quality=s["audio_q"] if audio else s["video_q"],
                         outdir=s["outdir"], playlist=s["playlist"],
                         meta=s["meta"], compat=s["compat"])
            self.add_job(job)

    def add_job(self, job):
        self.empty.grid_remove()
        self.jobs.append(job)
        card = JobCard(self.list, self, job)
        self.cards[job.id] = card
        self.relayout()
        self.wake.set()

    def relayout(self):
        for i, job in enumerate(reversed(self.jobs)):  # nieuwste bovenaan
            self.cards[job.id].grid(row=i, column=0, sticky="ew", pady=4, padx=4)
        if not self.jobs:
            self.empty.grid()

    def remove(self, job):
        if job in self.jobs:
            self.jobs.remove(job)
            self.cards.pop(job.id).destroy()
            self.relayout()

    def retry(self, job):
        self.remove(job)
        new = dl.Job(url=job.url, kind=job.kind, fmt=job.fmt, quality=job.quality,
                     outdir=job.outdir, playlist=job.playlist, meta=job.meta, compat=job.compat)
        self.add_job(new)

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
                name = os.path.basename(job.filepath) if job.filepath else "Klaar"
                self.events.put((job.id, {"status": f"Klaar · {name}", "progress": 1.0, "color": OK}))
            except dl.DownloadCancelled:
                job.state = "geannuleerd"
                self.events.put((job.id, {"status": "Geannuleerd", "progress": 0}))
            except Exception as e:
                job.state = "fout"
                msg = job.error or dl.friendly_error(str(e))
                self.events.put((job.id, {"status": f"Mislukt · {msg}", "progress": 0, "color": ERR}))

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

    # ---------- updates ----------
    def check_updates(self, manual):
        if not updater.repo_configured():
            if manual:
                self.set_footer("Updates staan uit: er is nog geen GitHub-repo ingesteld in version.py.")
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
            self.show_banner(f"Bijwerken naar v{info['version']}…", buttons=False)
            self.start_update()
        else:
            self.show_banner(f"Nieuwe versie beschikbaar: v{info['version']}  (jij hebt v{__version__})")

    def show_banner(self, text, buttons=True):
        self.banner_label.configure(text=text)
        for b in (self.banner_notes, self.banner_go, self.banner_later):
            b.grid() if buttons else b.grid_remove()
        self.banner.grid(row=1, column=0, sticky="ew", padx=20, pady=(4, 4))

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
                updater.install_update(info, lambda p: self.ui(
                    lambda: self.banner_label.configure(text=f"Bijwerken naar v{info['version']}… {p * 100:.0f}%")))
            except Exception as e:
                def fail(err=e):
                    self.updating = False
                    self.show_banner(f"Update mislukt: {err}")
                self.ui(fail)
                return

            def done():
                self.banner_label.configure(text="Update geïnstalleerd! Herstarten…")
                self.after(1200, self.restart)
            self.ui(done)

        threading.Thread(target=run, daemon=True).start()

    def restart(self):
        self.save_choice()
        updater.restart_app()
        self.destroy()

    def on_close(self):
        for j in self.jobs:
            j.cancel = True
        self.save_choice()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
