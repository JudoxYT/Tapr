<p align="center"><img src="assets/logo-256.png" width="112" alt="Tapr logo"></p>

<h1 align="center">Tapr</h1>

Download video's en audio van YouTube, TikTok, Twitch, SoundCloud, Instagram, X en
[honderden andere sites](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md),
en zet ze om naar **MP3, M4A, WAV, FLAC, OPUS, MP4, WEBM of MKV**.

Geen sketchy websites, geen pop-ups, geen nep-downloadknoppen. Alles draait lokaal op je eigen PC.

## Functies

- Link plakken, formaat en kwaliteit kiezen, downloaden
- Audio tot 320 kbps, met cover en titel/artiest in het bestand
- Video tot 4K, of H.264 voor maximale compatibiliteit (Premiere, telefoon, Discord)
- Hele playlists in één keer
- Wachtrij: plak meerdere links tegelijk
- Updates automatisch of met een melding (instelbaar)
- Echte Windows-installer, met Startmenu, snelkoppeling en uninstaller
- yt-dlp houdt zichzelf up-to-date, zodat downloads blijven werken als sites iets veranderen

## Installeren (Windows)

1. Download **Tapr-Setup-vX.X.X.exe** bij [Releases](https://github.com/JudoxYT/Tapr/releases/latest).
2. Dubbelklik erop en volg de stappen. Je hebt geen beheerdersrechten nodig.
3. Start Tapr via het Startmenu of de snelkoppeling op je bureaublad.

Bij de eerste start downloadt Tapr ffmpeg (eenmalig, voor het omzetten).

> **"Windows heeft uw pc beschermd"?** Tapr is open source maar niet betaald ondertekend,
> dus Windows kent hem nog niet. Klik op **Meer informatie** en dan **Toch uitvoeren**.

Verwijderen gaat via *Instellingen → Apps*, net als bij elk ander programma.

<details>
<summary>Liever vanuit de broncode draaien?</summary>

1. Installeer [Python 3.10+](https://www.python.org/downloads/) (vink "Add python.exe to PATH" aan).
2. Download **Tapr-vX.X.X.zip** bij Releases en pak hem uit.
3. Dubbelklik op **start.bat**.
</details>

## Updates

Tapr kijkt bij het opstarten (en daarna elke 6 uur) of er een nieuwe versie op GitHub staat.

- **Standaard:** je krijgt bovenin een melding met *Nu updaten*.
- **Automatisch updaten** aan (via het instellingen-icoon rechtsboven): de update wordt meteen
  geïnstalleerd zodra er niets aan het downloaden is, en Tapr herstart vanzelf.

yt-dlp (het onderdeel dat de downloads doet) houdt zichzelf ook up-to-date, zodat downloads
blijven werken als YouTube of TikTok iets verandert.

Je instellingen, ffmpeg en de geïnstalleerde onderdelen blijven bij een update gewoon staan.

---

## Voor de maintainer: een nieuwe versie uitbrengen

1. Pas het versienummer aan in `version.py`, bijvoorbeeld `__version__ = "1.1.0"`.
2. Commit en push je wijzigingen.
3. Maak een tag met hetzelfde nummer en push hem:
   ```
   git tag v1.1.0
   git push origin v1.1.0
   ```

GitHub Actions bouwt dan automatisch de installer (`Tapr-Setup-vX.X.X.exe`) en de
broncode-zip, en zet ze in een nieuwe Release. Alle gebruikers krijgen de
update daarna binnen 6 uur (of bij hun volgende opstart).
Klopt de tag niet met `version.py`, dan stopt de workflow met een foutmelding, zodat
je nooit een release uitbrengt die zichzelf blijft "updaten".

> **Eenmalig:** zet in `version.py` bij `GITHUB_REPO` je eigen repo, bijvoorbeeld `jouwnaam/Tapr`.
> Zolang daar nog `JOUW-GITHUB-NAAM` staat, zoekt de app niet naar updates.

## Opmerking

Download alleen content waar je de rechten voor hebt of die je voor eigen gebruik bewaart.
Het downloaden van YouTube-video's is volgens de voorwaarden van YouTube niet toegestaan.

## Gemaakt met

[yt-dlp](https://github.com/yt-dlp/yt-dlp) · [ffmpeg](https://ffmpeg.org) ·
[CustomTkinter](https://github.com/TomSchimansky/CustomTkinter)

Licentie: MIT
