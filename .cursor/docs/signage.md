# systopic/signage — Stand und Bedienung

Stand 2026-12-08. Konzept, Phasen und offene Entscheidungen:
[../plans/signage.plan.md](../plans/signage.plan.md).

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
    Version, **Deliver** schickt sie an die Server des Packages; die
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
- Server (`server/`, eigene README): Agent (Python), `install.sh` (Debian 12),
  Caddyfile, systemd-Units. Über Centrifugo: der Agent sieht, welche Player
  verbunden sind und was sie zeigen, und gibt Befehle an sie weiter
  (`reload`, `identify`, `screenOff`, `screenOn`); `reboot` und `restart`
  führt er selbst aus (sudo-Regel aus `install.sh`).
- Importer für Hotfolder des Altstands (`src/Import/`, `bin/import-hotfolder.php`).
- Noch nicht: Netz des Servers (WAN/LAN, DHCP), WireGuard und Hub `server`
  (Plan §10 ab Phase 6); Bildschirm wirklich aus (HDMI/CEC) — *Screen off*
  legt heute Schwarz über die Seite.

Projektbezogener Stand (Inhalte, Geräte) steht im jeweiligen Projekt, nicht
hier.

## Projekt einrichten

- Eine Installation = ein Projekt (Sites sind seit 2026-12-08 verworfen,
  Plan, „Entschieden“). Ein Projekt kann mehrere Packages haben (Teilbäume).
- `composer require systopic/signage` (auf DEV per Path-Repo eine Junction auf
  `packages/signage`).
- `var/signage/` darf nicht gesynct werden (Versionen, Store: GB-Bereich).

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
   Ordner `server/` ausführen (`server/README.md`). Auf DEV mit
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

### DEV-Server auf diesem Rechner (ohne Gerät)

Ablauf mit Diagrammen, Ordnerinhalten, Prozessen und Kanälen:
[signage-dev-ablauf.md](signage-dev-ablauf.md).

Der Rechner des CMS spielt den Server: derselbe Agent wie auf dem NanoPi und
ein eigener Centrifugo, Apache liefert die aktive Version aus. Die Zeile
dafür steht in Devices → Server → *Setup* → *On this machine (DEV)*
(nur bei Hub `local`, `src/Gui/DevServer.php`):

```
cd <projekt>
python vendor/systopic/signage/server/dev/signage-dev.py --hub <hub> --key <server key>
  --data var/signage-dev/<server> --link public/var/signage/<server>
  --centrifugo C:/laragon/bin/centrifugo/centrifugo.exe [--insecure]
```

- `<server>` = Name des Servers als Slug (`dekarium-01`), ohne Namen
  `server-<id>`. Umbenennen fängt einen neuen Ordner an (der alte kann weg);
  zwei Server gleichen Namens teilten sich einen — also eindeutig benennen.
- Der Hub hat keinen eigenen Ordner: Hub `local` ist das CMS selbst
  (`<site>/signage/hub/v1/`, PHP), es liefert aus seinem Build-Ordner
  `var/signage/<package id>/<nummer>/` + `var/signage/store/`.
- `var/signage-dev/<server>/`: Store, Versionen, `centrifugo.json`
  (mit API-Schlüssel), Log — nicht öffentlich, nicht gesynct.
- `public/var/signage/<server>/`: die aktive Version (unter Windows ein
  Ordner aus Hardlinks, siehe Fallen). `public/var` ist weder gesynct
  noch in Git.
- Das Projekt braucht in `public/.htaccess` im Block `# >>> project`:
  `RewriteRule ^var/signage/ - [END]` (sonst verbietet die Vorlage unter
  `var/` HTML und Ordner).
- Player: ein Browser auf demselben Rechner, am besten einer, der nicht
  am CMS angemeldet ist. Adresse unter *Setup* bzw. beim Player (*DEV URL*):
  `<site>/var/signage/<server>/player/?key=<key>&ws=ws://127.0.0.1:8400/connection/websocket`.
  `ws=` sagt dem Player, wo Centrifugo läuft (auf dem Gerät reicht Caddy
  `/connection/` am selben Host weiter). Von einer https-Seite aus geht
  `ws://127.0.0.1` (Loopback ist von Mixed Content ausgenommen).
- Ctrl+C beendet Agent und Centrifugo. Bleibt Centrifugo nach einem harten
  Abbruch stehen, nimmt der nächste Start ihn weiter.
- Getestet 2026-12-09 mit headless Edge ohne Anmeldung: Deliver, Activate,
  Wechsel auf v3 und zurück (Reload), Identify, Reload all, Screen off/on,
  Status und Presence in CMS und Overview.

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
| DEV-Server: Apache antwortet 403, Log `AH00038 … doesn't point to a file or directory` | Apache (Laragon, Windows) folgt keiner Junction, auch nicht einer mit `mklink /J` | der Agent legt `current` unter Windows als Ordner aus Hardlinks an (`switch_folder`), die Nummer in `<data>/active` |
| DEV-Server: `structure.json` geht, `/player/` 403 | die Vorlage der `.htaccess` lässt unter `var/` nur bestimmte Dateitypen zu | Projektregel `RewriteRule ^var/signage/ - [END]` im Block `# >>> project` |
| DEV-Player reagiert nach dem Wechsel auf eine alte Version auf keinen Befehl mehr | `player.js` vor v4 (2026-12-09) kennt `ws=` nicht und verbindet sich unter einem Pfad nicht | Version neu bauen; einmal von Hand neu laden |
| `__pycache__/` im Paket nach `signage-dev.py` | `importlib` schreibt Bytecode neben das geladene Modul | `sys.dont_write_bytecode = True` vor dem Laden (drin) |
