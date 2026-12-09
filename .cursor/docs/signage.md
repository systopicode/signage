# systopic/signage — Stand und Bedienung

Stand 9. Dezember 2026. Aktuell sind fluxo SERVER 0.1.19 und die
optionale Android-App fluxo PLAYER 0.1.25. Konzept und offene
Entscheidungen stehen im [Signage-Plan](../plans/signage.plan.md).

## Was es gibt

- Tabellen `signage_hubs`, `signage_servers`, `signage_players`,
  `signage_packages`, `signage_versions`, `signage_commands`,
  `signage_events` (`src/Tables/`, ORM; der Provisioner legt sie beim
  ersten Lesen an). Abfragen in `src/Queries/` (`Devices`, `Packages`,
  `PageChoice`, `Activity`).
- Hauptpanel **Signage** (`panels/admin/015_signage/`, nach Pages):
  - *Overview* (`cmsAdmin`, `cmsEditor`): was einen Blick braucht (Server
    offline oder mit Fehler, nicht auf der neuesten Version, Player
    offline, neue Player), alle Server, letzte Events
    (`src/Gui/Problems.php`, `src/Gui/Activity.php`). Dazu das
    Dashboard-Widget *Signage* (`005_overview/dashboard.tpl.php`).
  - *Devices* (`cmsAdmin`): Baum Hub ▸ Server ▸ Player im Pylon, Editor des
    gewählten Geräts in main (`?hub=`, `?server=`, `?player=`, `?all=1`).
    Felder speichern bei Änderung (`saveField`, `src/Gui/Field.php`).
  - *Packages* (`cmsAdmin`, `cmsEditor`): Name, Quelle (Knoten oder alle
    Seiten), Aktivierung, Server, Versionen mit *Changes* (`+neu ~geändert
    −entfernt`), *To fetch* (Bytes ab der Vorversion) und *Open* (Vorschau
    im neuen Tab, als Start-Seite oder als Player). **Build** baut eine
    Version. Im DEV-Aufbau schickt **Deliver** sie an die Server des Packages. Die
    Server-Tabelle zeigt *Plays*, *Holds*, *Wanted* bzw. den Transfer.
  - Am Server (Devices): *Restart services*, *Reboot*; *Versions* (Stand
    laut Meldung, *Activate*, *Roll back*), *Setup* (Befehl für
    `server/install.sh`), Player mit der gemeldeten Seite, *Identify all*,
    *Reload all*, *New players* (Schlüssel, die sich beim Server gemeldet
    haben, mit *Add as player*), *Commands* und *Events*.
  - Am Player: *Screen* mit *Identify*, *Reload*, *Screen off/on* und dem
    gemeldeten Stand (Seite, Bildschirm, Skriptfehler).
  - Befehle (`signage_commands`) gehen mit jeder Antwort an den Agent, bis
    er sie als erledigt meldet; Events (`signage_events`) entstehen aus den
    Meldungen (`src/Hub/Intake.php`) und aus den Aktionen im CMS (mit
    Benutzer).
  - Player hängt an einer Seite (`signage_player_node_id`); die Auswahl ist
    auf die Quelle des Packages seines Servers beschränkt, die Start-URL
    wird angezeigt.
- Export (`src/Export/`, Plan §3): Seiten per HTTP rendern, nach
  `var/signage/<package>/<number>/` schreiben, Dateien als Hardlinks aus
  `var/signage/store/`. Player-Renderer in `public/player/` (Plan §4).
- Vorschau `signage/preview/<package>/<number>/` (`src/Preview/`, Einstieg
  `Frontend::early()` → `preview.php`; Plan §4).
- Hub-Protokoll v1 für Hubs vom Typ `local`: `signage/hub/v1/`
  (`src/Hub/Endpoint.php`, Einstieg `hub.php`; Plan §7). Das CMS ist der Hub.
- [CMS-Server auf DEV](../../server/CMS-AGENT.md): Agent (Python),
  `server/install.sh` (Debian 12),
  Caddyfile, systemd-Units. Über Centrifugo: der Agent sieht, welche Player
  verbunden sind und was sie zeigen, und gibt Befehle an sie weiter
  (`reload`, `identify`, `screenOff`, `screenOn`); `reboot` und `restart`
  führt er selbst aus (sudo-Regel aus `install.sh`).
- [fluxo SERVER auf dem NanoPi](../../server/README.md): geführte Einrichtung
  für Debian 13 mit getrenntem WAN und LAN, DHCP und mDNS im isolierten
  Player-LAN, WireGuard für Fernwartung und lokalem HTTPS. CMS-Exporte
  werden als Version geprüft und vor Ort aktiviert.
- Importer für Hotfolder des Altstands (`src/Import/`, `bin/import-hotfolder.php`).
- Offen für den NanoPi sind automatische CMS-Auslieferung, A/B-Recovery
  und die Abnahme auf frisch installiertem Gerät. Im CMS-DEV-Aufbau
  blendet *Screen off* die Ausspielung schwarz aus. HDMI/CEC ist offen.

Projektbezogener Stand (Inhalte, Geräte) steht im jeweiligen Projekt, nicht
hier.

## Projekt einrichten

- Eine Installation = ein Projekt (Sites sind seit 2026-12-08 verworfen,
  Plan, „Entschieden“). Ein Projekt kann mehrere Packages haben (Teilbäume).
- `composer require systopic/signage` (auf DEV per Path-Repo eine Junction auf
  `packages/signage`).
- `var/signage/` darf nicht gesynct werden (Versionen, Store: GB-Bereich).

### CMS-Export am NanoPi und im Browser prüfen

1. Im CMS unter **Signage → Packages** eine Version bauen und einer
   Player-Zuordnung eine Seite geben.
2. Den vollständigen Versionsordner auf den NanoPi übertragen. Mit
   `sudo fluxo-server publish --cms-export /pfad/zur/version paket-24-v3`
   prüft der fluxo SERVER Manifest und Player-Struktur und aktiviert die
   Version atomar.
3. Am Player-Gerät die Standort-CA einrichten und die Kiosk-URL im
   Browser öffnen, etwa `https://fluxo-1001.local/player/?key=CMS_PLAYER_KEY`.
   Den Key aus **Signage → Devices → Player → Kiosk** übernehmen. Der
   veröffentlichte Export bestimmt die zugewiesene Seite.
4. Unter `/status.html` die aktive Version prüfen. Mit abgezogenem WAN
   die Kiosk-URL und ihre lokalen Medien erneut laden. Nach der
   Aktivierung einer neuen Version die Kiosk-URL vollständig neu laden.
5. Wer die Android-App nutzt, übernimmt dieselbe Kiosk-URL in die App.
   Die vierstellige Geräte-ID steht im Geräteverzeichnis. Die App meldet
   diese ID zusätzlich an die lokale Statusseite.

Der vollständige Weg für automatische Lieferungen aus **Deliver** auf den
NanoPi und die authentifizierte Steuerung der Android-App bleiben Teil
der [Integration](../../server/CMS-AGENT.md). Dort ist der bestehende
DEV-Agent beschrieben. Vor automatischen Produktionslieferungen muss der
CMS-Export beim Abruf der gerenderten CMS-Seiten TLS und das Weiterleitungsziel
prüfen.

Die lokale Abnahme gehört auf einen Player mit abgezogenem WAN und einem
repräsentativen Export. Externe Dienste und erst zur Laufzeit geladene
Dateien sind nur offline verfügbar, wenn die Ausspielung sie lokal
bereitstellt. Die signierte App 0.1.25 benötigt die Standort-CA im
Android-Systemvertrauensspeicher.

### Version bauen und ansehen

Der erste Bau kopiert alle Medien und erzeugt fehlende Bildformate (Dekarium:
2,9 GB, ~1 min) — dafür die Kommandozeile, danach reicht *Build* im Panel
(Folgebau: Sekunden).

```
cd <project>
php vendor/systopic/signage/bin/build.php <package id> <site url>
php vendor/systopic/signage/bin/build.php 1 https://192.168.10.157/projects.signage/dekarium.screens/public/
```

Ansehen: *Open* in der Versionsliste (angemeldet als Editor/Admin). Ohne CMS,
genau wie der Server sie spielt:

```
php -S 127.0.0.1:8090 -t var/signage/<package>/<number>
http://127.0.0.1:8090/player/?key=<player-key>
```

Die Site-URL ist die, unter der die Seiten anonym abrufbar sind; ihr Pfad
ist die Wurzel, die beim Export nach `/` wandert.

### Server anbinden (Hub `local`)

1. Devices: Hub vom Typ `local` (das CMS selbst), darunter den Server, ihm
   das Package geben.
2. Am Server unter *Setup* die Zeile kopieren, auf dem Gerät als root im
   Ordner `server/` ausführen ([Anleitung für den CMS-Agenten](../../server/CMS-AGENT.md)). Auf DEV mit
   `--insecure` (eigenes Zertifikat).
3. Packages: *Build*, dann *Deliver*. Ohne *Activate* (auto) holt der Server
   die Version nur; *Activate* am Server spielt sie.

Testen ohne Gerät und ohne root (WSL): `bash server/install.sh --prefix ~/sigtest
--hub … --key … --insecure`, Ports in `~/sigtest/etc/signage/centrifugo.json`
ggf. ändern (der nächste Lauf übernimmt sie in `agent.json`), dann
`python3 ~/sigtest/usr/local/lib/signage/signage-agent.py --config
~/sigtest/etc/signage/agent.json --once`. Centrifugo dazu im Hintergrund:
`~/sigtest/usr/local/bin/centrifugo -c ~/sigtest/etc/signage/centrifugo.json`.

Einen echten Player ohne Caddy testen: ein kleiner Node-Server liefert den
Ordner der Version an `/` aus und reicht `/connection/websocket` an
Centrifugo weiter (WSL-Ports sind unter Windows auf `127.0.0.1` erreichbar);
headless Edge mit `--remote-debugging-port` öffnet
`/player/?key=<player-key>`, Screenshots über das DevTools-Protokoll.
Befehle im CMS geben, eine Runde des Agents (`--once`), dann nachsehen.

### HZD-Altstand (Hotfolder-Import, Plan Anhang A)

Der Importer stammt aus der Site-Phase und nimmt noch eine Site als Ziel;
beim nächsten Einsatz auf einen Knoten umstellen.

- `config/config.json`: Mediengruppen `slides`, `video`, `document`,
  `background` (`packages.cms.media.groups`).
- Templates liegen im Projekt:
  `templates/pages/{100_signage_start,200_signage_topic,300_signage_section,400_signage_playlist}`
  und `templates/document/body.tpl.php` mit `$this->withSelected('main')`.

### Inhaltsmodell

| Template | Felder | Mediengruppen |
|---|---|---|
| `signage_start` | `text01` Überschrift, `html01` Zeilen, `text02` Countdown `Y-m-d H:i:s` | `background` |
| `signage_topic` | Label = Titel, `text02` Rasterplatz `4x2`, `text03` Flags (`A` Autoplay, `H` hervorgehoben) | `document` (PDF), `video` (MP4), `slides` (Bilder) |
| `signage_section` | wie Topic, Kinder = Kacheln | — |
| `signage_playlist` | `text02` Schlüssel (`signage.player.screensaverFolder`) | — |

Site-Meta `signage.player`: `screensaverTimeout`, `screensaverFolder`,
`screensaverShowMessage`, `secondsPerSlide`, `secondsPerImage` (aus `config.txt`).

## Hotfolder übernehmen

```bash
cd <projekt>
php vendor/systopic/signage/bin/import-hotfolder.php <altstand>/var/media <site> --dry
php vendor/systopic/signage/bin/import-hotfolder.php <altstand>/var/media <site>
```

- Hotfolder-Format: `4x2A_Titel.pdf` (Rasterplatz + Flags `R` Rubrik,
  `A` Autoplay, `H` hervorgehoben), Bildordner = Galerie, `screensaver_*` =
  Playlist, `Welcome.txt` (cp1252), `config.txt`.
- Nimmt nur eine Site ohne Seiten (sonst doppelt). Kopiert die Dateien, der
  Hotfolder bleibt unverändert. Große PDFs brauchen für die Vorschaubilder
  Minuten.
- Datenbank und `public/var/` reisen nicht mit Git: auf einem anderen
  Arbeitsplatz Backup/Restore im CMS oder den Import erneut laufen lassen.

## Fallen

| Symptom | Ursache | Lösung |
|---|---|---|
| `index.php '<json>' <callable> …` tut nichts, Ausgabe JSON | `AgentCli` fügt alle Argumente zum JSON zusammen, die alte CLI-Strecke von `loader.php` ist nie erreichbar | Skript startet `public/index.php` mit sich selbst als `auto_prepend_file` und hängt sich an `afterConnect` (`bin/import-hotfolder.php`) |
| `Please run "composer install"` aus einem eigenen Skript | `index.php` nimmt die **erste** eingebundene Datei als Einstieg des Projekts | `public/index.php` muss das Hauptskript sein (`auto_prepend_file`) |
| Import bricht nach 60 s ab (`fsFileOperator_imagick`) | `max_execution_time` aus der Config, unter Windows Wanduhrzeit | `set_time_limit(0)` im CLI-Werkzeug |
| Seite rendert, `<body>` leer | Projekt ohne `templates/document/body.tpl.php` | Body mit `$this->withSelected('main')` |
| Default-Site ohne Seiten: leere 200 | „no pages yet“ kommt nur, solange gar keine Seite existiert | offen (cms) |
| Menü-Symbol ist ein Fragezeichen, Log „unknown icon key“ | `Ui\Icons::classes()` kennt nur Schlüssel aus `outline` der `icon-map.json`; `display` gibt es nur als Duotone | einen `outline`-Schlüssel nehmen (`tv`, `desktop`, `tablet-screen`) |
| CLI-Aktion (`"put"`) liefert 0 Bytes | `output: json` ohne Diff gibt nichts aus | Wirkung in der DB prüfen, danach mit `output: html` rendern |
| Build schreibt nach `V:\V\www\…` | `\fs::$projectRoot`/`$siteRoot` sind unter Windows in der internen Form `/V/www/…` | `\fs::toNative()` vor jedem Dateizugriff (`Builder::native`) |
| Player bleibt weiß, Bilder fehlen | Bildformate (`var/formats/`) entstehen erst beim ersten Abruf | Builder holt fehlende Formate per HTTP |
| Datei mit Leerzeichen im Namen fehlt (`Missing (403)`) | Adresse endete am Leerzeichen | `Rebase::paths` prüft zusätzlich bis zum schließenden Anführungszeichen |
| Build aus der CLI-Anfrage: alle Seiten `Left out (301)` | Site-URL der CLI ist `http://`, Apache leitet auf https um | Builder folgt Umleitungen auf denselben Pfad |
| *Open* einer frühen Version bleibt schwarz, `/player/player.js` 404 | vor 2026-12-08 (Phase 3) lud der Player sich absolut von `/` | Version neu bauen |
| Projekt-JS in der Vorschau kaputt, auf dem Server nicht | `Readdress` hält ein Regex-Literal wie `.test(/js/)` für eine Adresse (`js` ist ein Name an der Wurzel der Version) | Regex anders schreiben (`new RegExp('js')`); mit `php -S` gegenprüfen |
| `Unknown column 'signage_server_…'` beim Speichern nach neuem Feld im Model | Der Provisioner ergänzt Spalten nur bei einer **Abfrage**, die sie nennt; `save()` und `SELECT tabelle.*` lösen nichts aus | Spalte in der SQL-Datei der Abfrage namentlich aufführen (`Devices.sql`) — die Abfrage läuft vor jedem Speichern; wo ohne Lesen gespeichert wird (Events, Befehle), vorher `Activity::prepare($scope)` |
| `__pycache__/` im Paket nach einer Syntaxprüfung | `python3 -m py_compile` schreibt neben die Datei | danach löschen, oder `python3 -c 'import ast,sys; ast.parse(open(sys.argv[1]).read())' datei` |
| `wsl.exe -- bash /mnt/c/…` aus Git Bash: „No such file“ unter `C:/Program Files/Git/mnt/…` | Git Bash wandelt Pfade in Argumenten um | aus PowerShell aufrufen, oder `MSYS_NO_PATHCONV=1` |
| Regex/`\fs::` kaputt nach Schreiben per Bash-Heredoc | `\\` wird zu `\`, `\f` zum Seitenvorschub | Code mit Backslashes mit Write/Edit schreiben, nicht per Heredoc |
| Zeiten im CLI-Test eine Stunde „zu früh“ | ohne Cookie `cmsTimezone` zeigt `LocalTime` die Server-Zone (CLI: UTC) | kein Fehler; im Browser stimmt es |
| `pkill -f <muster>` in `wsl.exe -- bash -c '…'` beendet die eigene Shell (Exit 15) | das Muster steht auch in der Befehlszeile der Shell | `pgrep -x centrifugo`/`pkill -x centrifugo`, oder das Muster in einem Skript |
| Headless Edge mit neuem `--user-data-dir` lädt Erweiterungen und meldet sich an | Edge meldet sich implizit mit dem Windows-Konto an und synchronisiert | `--no-first-run --disable-sync --disable-extensions --disable-features=msImplicitSignin,msEdgeSync`; Profil danach löschen |
