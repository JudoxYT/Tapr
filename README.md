# Tapr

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
- yt-dlp wordt bij elke start bijgewerkt, zodat downloads blijven werken als sites iets veranderen

## Installeren (Windows)

1. Installeer [Python 3.10 of nieuwer](https://www.python.org/downloads/). Vink **"Add python.exe to PATH"** aan.
   Of in een terminal: `winget install Python.Python.3.12`
2. Download de nieuwste **Tapr-vX.X.X.zip** bij [Releases](https://github.com/JudoxYT/Tapr/releases/latest) en pak hem uit
   in een vaste map, bijvoorbeeld `Documenten\Tapr`.
3. Dubbelklik op **start.bat**.

De eerste keer duurt het ongeveer een minuut: Tapr installeert wat hij nodig heeft en
downloadt ffmpeg (voor het omzetten). Daarna staat er een snelkoppeling op je bureaublad.

## Updates

Tapr kijkt bij het opstarten (en daarna elke 6 uur) of er een nieuwe versie op GitHub staat.

- **Standaard:** je krijgt bovenin een melding met *Nu updaten*.
- **Automatisch updaten** aangevinkt (rechtsonder): de update wordt meteen geïnstalleerd
  zodra er niets aan het downloaden is, en de app herstart vanzelf.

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

GitHub Actions maakt dan automatisch een Release met de zip erin. Alle gebruikers krijgen de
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
