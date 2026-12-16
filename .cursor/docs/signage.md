# systopic/signage — Stand und Bedienung

Stand 2026-12-13. Konzept, Phasen und offene Entscheidungen:
[../plans/signage.plan.md](../plans/signage.plan.md).

## Was es gibt

- Tabellen `signage_hubs`, `signage_servers`, `signage_players`,
  `signage_versions`, `signage_commands`, `signage_events` (`src/Tables/`,
  ORM; der Provisioner legt sie beim ersten Lesen an, Datenumzüge in
  `src/Migrations/`). Abfragen in `src/Queries/` (`Devices`, `Versions`,
  `PageChoice`, `Activity`).
- **Der Server ist das Paket** (Plan §12, E7, 2026-12-09): seine Versionen
  enthalten die Seiten seiner Player. `signage_packages` und die Spalten
  `…_package_id` sind nur noch Altlast — die Migrationen `VersionServer`
  und `ServerAutoActivate` haben sie übernommen, `db audit` räumt sie ab.
- Hauptpanel **Signage** (`panels/admin/015_signage/`, nach Pages):
  - *Overview* (`cmsAdmin`, `cmsEditor`): was einen Blick braucht (Server
    offline oder mit Fehler, nicht auf der neuesten Version, Player
    offline, neue Player), alle Server, letzte Events
    (`src/Gui/Problems.php`, `src/Gui/Activity.php`). Dazu das
    Dashboard-Widget *Signage* (`005_overview/dashboard.tpl.php`).
  - *Devices* (`cmsAdmin`): Baum Hub ▸ Server ▸ Player im Pylon, Editor des
    gewählten Geräts in main (`?hub=`, `?server=`, `?player=`, `?all=1`).
    Felder speichern bei Änderung (`saveField`, `src/Gui/Field.php`).
  - Am Server (Devices): *Restart services*, *Reboot*; Feld *Activate*
    (*On command* / *As soon as staged*); *Versions*: Stand laut Meldung
    (*Plays*, *Holds*, *Wanted*, Transfer), **Build** (neue Version aus den
    Seiten seiner Player), *Activate*, *Roll back*, dazu die Liste der
    Versionen mit *Changes* (`+neu ~geändert −entfernt`), *To fetch*
    (Bytes ab der Vorversion), *Open* (Vorschau im neuen Tab, als
    Start-Seite oder als Player) und **Deliver**; *Setup* (Befehl für
    `server/install.sh`), Player mit der gemeldeten Seite, *Identify all*,
    *Reload all*, *New players* (Schlüssel, die sich beim Server gemeldet
    haben, mit *Add as player*), *Commands* und *Events*.
  - Am Player: *Screen* mit *Identify*, *Reload*, *Screen off/on* und dem
    gemeldeten Stand (Seite, Bildschirm, Skriptfehler).
  - Befehle (`signage_commands`) gehen mit jeder Antwort an den Agent, bis
    er sie als erledigt meldet; Events (`signage_events`) entstehen aus den
    Meldungen (`src/Hub/Intake.php`) und aus den Aktionen im CMS (mit
    Benutzer).
  - Player hängt an einer Seite (`signage_player_node_id`), die Start-URL
    wird angezeigt. *Navigation* (`signage_player_reach`): `links` (Standard)
    nimmt die Seite, ihre Unterseiten und rekursiv die verlinkten Seiten in
    die Version, `page` nur Seite und Unterseiten — andere Links sperrt der
    Player dann (`structure.json` `players[key].pages`, `player.js`
    `allowed()`); ein gesperrter Klick landet als Fehler beim Player.
- Export (`src/Export/`, Plan §3, §12): Seiten rendern (je Abruf ein
  eigener PHP-Prozess über die CLI-Strecke, `SiteProcess`), nach
  `var/signage/hub/servers/<server>/v<n>/` schreiben (dazu `changes.txt`,
  nicht im Manifest). Ein Versionsordner enthält nur, was mit ihr neu kam;
  die Version adressiert jede Datei in ihrem Ordner (`/v<k>/<pfad>`,
  Manifest Format 2, Plan §12.3). Kein Store, keine Hardlinks.
  Welche Dateien und Seiten eine Seite braucht, schreibt sie beim Rendern
  selbst mit (`Recording`, Header `X-Signage-Record`, Adressen aus
  `systopic/system` `Http\Sources`, Doku dort `.cursor/docs/sources.md`).
  Verlinkte Seiten zählen nur, wenn der Link im Body steht (nicht im Head:
  Breadcrumb-JSON-LD, hreflang). Von Hand gebaute `var/`-Adressen meldet
  der Build als Hinweis. Player-Renderer in `public/player/` (Plan §4).
- Vorschau `signage/preview/<server id>/<number>/` (`src/Preview/`, Einstieg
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

Der [Büroablauf für NanoPi, R1 und Android](../../EINRICHTUNG.md) umfasst Erstinstallation, Fortsetzen und Geräteübergabe.

## Projekt einrichten

- Eine Installation = ein Projekt (Sites sind seit 2026-12-08 verworfen,
  Plan, „Entschieden“). Ein Projekt kann mehrere Server haben, jeder baut
  seine eigenen Versionen.
- `composer require systopic/signage` (auf DEV per Path-Repo eine Junction auf
  `packages/signage`).
- `var/signage/` darf nicht gesynct werden (Versionen: GB-Bereich;
  `.htsync` schließt `var` aus):

```
var/signage/
  hub/                      was dieses CMS als Hub hält (Builder, Hub\Endpoint)
    hashes.json             Cache der sha256 je Quelldatei (Folgebau in Sekunden)
    servers/<server>/v<n>/  was mit Version n neu kam: Dateien unter echtem Pfad,
                            dazu manifest.json, source.json, changes.txt
    .recordings/            Mitschriften während eines Builds (kurzlebig)
  dev/<server>/             der DEV-Server auf diesem Rechner (Agent)
```

`<server>` ist der Name des Servers als Slug (`dekarium-01`), ohne Namen
`server-<id>`. Umbenennen im CMS verschiebt den Hub-Ordner mit; zwei Server
gleichen Slugs lässt das CMS nicht zu.

### CMS-Export am NanoPi und im Browser prüfen

1. Im CMS unter **Signage → Devices** den Server öffnen, den Playern
   eine Seite zuweisen und **Build** wählen. Über **Open** die Vorschau
   des vorgesehenen Players prüfen.
2. Für einen Standort ohne CMS-Anbindung bei Abhängigkeiten von älteren
   Versionen **Consolidate** wählen. Den vollständigen Ordner
   `var/signage/hub/servers/<server>/v<number>/` über den Wartungstunnel
   auf den NanoPi übertragen. Mit
   `sudo fluxo-server publish --cms-export /pfad/zur/version standort-v3`
   prüft der fluxo SERVER Manifest und Player-Struktur und aktiviert die
   Version atomar.
3. Am Player-Gerät die Standort-CA einrichten und die Kiosk-URL im
   Browser öffnen, etwa `https://fluxo-1001.local/player/?key=CMS_PLAYER_KEY`.
   Den Key aus **Signage → Devices → Player → Kiosk** übernehmen. Der
   veröffentlichte Export bestimmt die zugewiesene Seite.
4. Unter `/status` die aktive Version prüfen. Mit abgezogenem WAN
   die Kiosk-URL und ihre lokalen Medien erneut laden. Bei angebundenen
   Servern prüft der Player jede Minute, ob eine neue Version aktiv ist.
5. Wer die Android-App nutzt, übernimmt dieselbe Kiosk-URL in die App.
   Die vierstellige Geräte-ID steht im Geräteverzeichnis. Die App meldet
   diese ID zusätzlich an die lokale Statusseite.

Bei CMS-Anbindung genügen **Build**, **Deliver** und **Activate**.
Die [Anleitung zur CMS-Anbindung](../../server/CMS-AGENT.md) beschreibt
die einmalige Einrichtung und den Rückwechsel zu einer älteren Version.
Die App-Einstellungen lassen sich im lokalen Netz oder im Wartungstunnel
über **Open Player settings** auf der Statusseite öffnen.
Ist die CMS-Zugriffssteuerung aktiv, enthält der Export nur CMS-Medien,
die für anonyme Besucher freigegeben sind. Das gilt auch für direkt in
HTML oder CSS eingetragene Medienpfade. Ausgelassene Dateien stehen in
der Build-Meldung.

Die lokale Abnahme gehört auf einen Player mit abgezogenem WAN und einem
repräsentativen Export. Externe Dienste und erst zur Laufzeit geladene
Dateien sind nur offline verfügbar, wenn die Ausspielung sie lokal
bereitstellt. Die Android-App verwendet die öffentliche Vertrauenskette
oder die CA eines [Standort-Builds](../../player/README.md#build-a-release-for-a-site-with-a-private-ca).

### Version bauen und ansehen

Der erste Bau kopiert die Medien der Seiten und erzeugt fehlende
Bildformate (Dekarium mit nur Insel 01: 87 Dateien, 270 MB; früher der ganze
Baum: 336 Dateien, 2,9 GB) — bei großen Mengen die Kommandozeile, sonst
*Build* am Server (Folgebau: unter einer Sekunde, „Nothing changed“ ohne
Änderung).

```
cd <project>
php vendor/systopic/signage/bin/build.php <server id or name> <site url>
php vendor/systopic/signage/bin/build.php dekarium-01 https://192.168.10.157/projects.signage/dekarium.screens/public/
```

Ansehen: *Open* in der Versionsliste (angemeldet als Editor/Admin; die
Vorschau setzt `current.json` und die Ordner `v<k>` selbst zusammen). Genau
wie der Server sie spielt: der DEV-Server (unten). Ein einzelner
Versionsordner ist seit 2026-12-10 nicht mehr für sich spielbar.

### Versionen, Ordner, Aufräumen

- Eine Datei, die sich seit der letzten Version nicht geändert hat, bleibt
  in deren Ordner; eine neue Version enthält nur Neues. In der Liste:
  ● vollständig (alle Dateien im eigenen Ordner), ↓ inkrementell (Tooltip:
  auf welchen Versionen sie aufbaut). *To fetch* ist zugleich, was ihr
  eigener Ordner belegt. *Deliver* steht nur bei Versionen, die der Server
  nicht hat (sonst „Plays“, „On the server“, „Fetching“).
  Bildvarianten (`<stem>--…`) und eine CSS-Datei mit ihren Schriften und
  SVGs ziehen nur gemeinsam um. Der Server holt nur, was unter
  `/v<k>/<pfad>` noch fehlt (*To fetch*).
- **Consolidate** (Button bei *Versions*, sichtbar, wenn die letzte Version
  Dateien aus älteren Ordnern adressiert): neue Version, Inhalt der
  letzten, alle Dateien im eigenen Ordner. Kopiert, rendert nichts
  (`source.json`). Danach *Deliver*/*Activate*, dann alte Versionen
  entfernen.
- **Entfernen** geht immer nach Ketten, es bleibt nie ein halber Ordner:
  - Eine Version, deren Dateien eine andere benutzt, zeigt statt des
    Papierkorbs ein Ketten-Symbol (ohne Funktion, Tooltip „Used by v…“).
  - Der Papierkorb der neuesten Version einer Kette nimmt alle Versionen
    mit, deren Ordner sie benutzt (die Bestätigung nennt sie).
  - Gesperrt bleiben nur die letzte Version (ihre Nummer darf nicht wieder
    vergeben werden), die aktive und die zu holende/aktivierende.
  - *Remove unused* entfernt alles, was keine dieser Versionen braucht.
- Die Vorversion, die der Server zum Zurückschalten hält, darf weg (der
  Benutzer hat die aktive getestet): Der Hub schickt in seiner Antwort
  `versions` mit, der Agent wirft gehaltene Versionen weg, die dort fehlen.
  *Roll back* bietet nur Versionen an, die der Hub noch hat.

Die Site-URL ist die, unter der die Seiten im Web liegen; ihr Pfad
ist die Wurzel, die beim Export nach `/` wandert. Abgerufen wird dort nichts
mehr (seit 2026-12-14): `SiteProcess` startet je Seite
`php public/index.php -` und gibt der Anfrage Host, Schema, Port und Wurzel
der Site-URL mit. So schreibt die Seite ihre Adressen wie im Web, ohne Netz,
Zertifikat und Umleitung durch Apache. Der Prozess läuft ohne Benutzer und
Session (anonymer Besucher) und ohne Debug-Panel
(`site-process.prepend.php` setzt `DEBUG` auf false und meldet den Status,
den die CLI sonst nirgends hinschickt). Das PHP für die Kommandozeile kommt
aus `SIGNAGE_PHP_CLI`, sonst das neben dem PHP der Anfrage
(`Setup\Scripts::php()`: unter fcgid `php.exe` neben `php-cgi.exe`, unter
FPM `…/bin/php`). Kosten: der Start eines PHP-Prozesses, auf DEV (Windows,
Laragon) etwa 0,2 s je Abruf; ein Server mit 19 Seiten baut in 13 s.

### Server anbinden (Hub `local`)

1. Devices: Hub vom Typ `local` (das CMS selbst), darunter den Server und
   seine Player, jedem Player eine Seite.
2. Am Server unter *Setup* die Zeile kopieren, auf dem Gerät als root im
   Ordner `server/` ausführen ([Anleitung für den CMS-Agenten](../../server/CMS-AGENT.md)). Auf DEV mit
   `--insecure` (eigenes Zertifikat).
3. Am Server: *Build*, dann *Deliver* an der Version. Mit *Activate: On
   command* holt der Server die Version nur; *Activate* spielt sie.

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

Der Rechner des CMS spielt den Server: derselbe Agent wie auf dem NanoPi
und ein kleiner Webserver an Stelle von Caddy, auf dem **Centrifugo des
CMS** (systopic/relay, Laragon). Die Zeile dafür steht in Devices → Server
→ *Setup* → *On this machine (DEV)* (nur bei Hub `local`,
`src/Gui/DevServer.php`):

```
cd <projekt>
python vendor/systopic/signage/server/dev/dev-server-daemon.py --hub <hub> --key <server key>
  --data var/signage/dev/<server> --channels <projekt>.<server>. [--ca-file <PEM>]
```

- **HTTPS:** Der DEV-Daemon prüft Zertifikat und Hostnamen des CMS
  (Hub-Protokoll). Bei einer internen CA `SIGNAGE_CMS_CA_FILE` in der
  Umgebung des CMS setzen (auf DEV in `fcgid.conf`, siehe Fallen). Die
  Datei enthält das CA-Zertifikat im PEM-Format. Der Export braucht sie
  nicht mehr, er rendert ohne Netz.
  Das Daemon-Protokoll hat zwei rotierte Dateien neben der aktuellen
  Datei bei jeweils ungefähr 1 MiB.

- **Ein Centrifugo für beides** (seit 2026-12-10): LIVE haben CMS und
  Server je einen, verbunden über das VPN; auf DEV spielt der des CMS
  beide Rollen. Damit Server mehrerer Projekte sich nicht hören, trägt
  jeder Kanal ein Präfix: `signage:dekarium.screens.dekarium-01.all`
  (`--channels`; der Agent schreibt es als `channels` in `current.json`,
  `player.js` liest es dort). Die Config
  (`C:/laragon/etc/centrifugo/config.json`) braucht einmalig: Namespace
  `signage`, `client.allow_anonymous_connect_without_token`, Origin
  `http://127.0.0.1:8402`, `uni_sse.enabled` — `dev-server-daemon.py` sagt,
  was fehlt. Dazu im Namespace `join_leave` und `force_push_join_leave`
  (seit 2026-12-13, nächster Punkt); ohne sie läuft alles, nur langsamer.
- **Statusänderungen werden gemeldet, nicht abgefragt** (seit 2026-12-13,
  Agent 0.7.0):
  - Der Agent hört auf seiner SSE-Verbindung auch seine Player:
    `join`/`leave` auf `signage:player.<key>`, was einer sagt
    (`signage:status.<key>`), und `signage:hello`. Jedes davon löst sofort
    eine Meldung an den Hub aus. Die Runde alle 10 s bleibt (Befehle,
    Rückfall).
  - Getestet am Centrifugo 6.9.7: sauber geschlossen oder Prozess beendet →
    `leave` sofort; Verbindung stumm weg (Kabel, eingefrorener Tab) →
    `leave` nach 19 bis 25 s (Ping ohne Antwort). Ein Tab im Hintergrund bleibt
    verbunden (knapp 7 min geprüft), ein eingefrorener meldet sich beim Aufwachen
    binnen einer Sekunde wieder an.
  - Der Agent steht selbst in der Presence der Player-Kanäle; „online“
    zählt nur Clients, die nicht `signage-agent` sind.
  - Der Hub speichert eine Meldung nur, wenn sie etwas ändert, was das CMS
    zeigt (`Hub\Intake::shown()`: nicht die Uhrzeit der Meldung, freier
    Platz in Prozent, Player ohne die Uhrzeit ihres letzten Worts). Sonst
    schreibt er nur `last_seen` am ORM vorbei (`Intake::seen()`), ohne
    Relay-Signal. Vorher hat jede Meldung, alle 10 s je Server, jede offene
    Geräteseite neu gezeichnet.
  - Ein Player gilt sofort als offline, wenn sein Server ihn als weg
    gemeldet hat (`Intake::playerOnline()`), nicht erst nach 2 min.
    *Last status* ist die Zeit, zu der er zuletzt etwas Neues gesagt hat.
  - Ein Server, der verstummt, erzeugt kein Ereignis: Er gilt 2 min nach
    der letzten Meldung als offline, sichtbar beim nächsten Zeichnen.
- **Push statt Warten:** *Deliver*, *Activate* und Befehle schicken ein
  „poke“ auf `signage:<präfix>agent` (`Hub\Push`, über Relay). Der Agent
  hört dort per SSE (Token signiert er selbst mit dem Secret des
  Centrifugo), meldet sich sofort und meldet nach getaner Arbeit gleich
  wieder. Jede Meldung schreibt die Server-Zeile, Relay zeichnet offene
  Admin-Seiten neu. Getestet: Deliver und Activate je unter 1 s, Identify
  im selben Augenblick. Ohne Relay oder Verbindung: Runde alle 10 s.
- Ports: der Webserver der Player 8402, Centrifugo 8000 (API 8001).
  Der Webserver liefert `<data>/site` **an der Wurzel seines Hosts** aus
  (mit Range für Videos; `/v<k>/` immutable, der Rest no-cache) und reicht
  `/connection/` per WebSocket an Centrifugo weiter — wie Caddy auf dem
  Gerät. Eine Version adressiert ihre Dateien ab `/` (`/v12/css/…`); unter
  einem Pfad des CMS-Hosts fehlen CSS und Bilder (siehe Fallen).
- Der Hub hat keinen eigenen Prozess: Hub `local` ist das CMS selbst
  (`<site>/signage/hub/v1/`, PHP), es liefert aus `var/signage/hub/`.
- `var/signage/dev/<server>/`: `site/` (`v<k>/`, `current.json`, Loader),
  `manifests/v<n>.json`, `incoming/`, `commands.json` — nicht öffentlich, nicht
  gesynct. Keine Regel in `public/.htaccess` nötig.
- Player: ein Browser auf demselben Rechner, am besten einer, der nicht
  am CMS angemeldet ist. Adresse unter *Setup* bzw. beim Player (*DEV URL*):
  `http://127.0.0.1:8402/player/?key=<key>`. `--bind 0.0.0.0` lässt auch
  Geräte im LAN zu. Beim Player stehen im Kopf von *Screen* zwei Links
  dorthin (Auge: Player, Käfer: mit `&debug=1`), je mit einem Knopf, der die
  Adresse kopiert (für einen anderen Browser).
- **Debug im Player** (seit 2026-12-10): `…/player/?key=<key>&debug=1`.
  Im CMS setzt PHP das Debug-Tool in die Seite (`frontend::render()`), der
  Player bekommt von dort nur Daten — deshalb liefert `dev-server-daemon.py` das
  Tool selbst unter `/_debug/` aus: `sysdebug.js` = die Skripte in der
  Reihenfolge von `SCRIPTS` aus `tools/debug/frontend.php` (gelesen, nicht
  kopiert), dazu `loadStyles` auf `/_debug/css/…` und eine Config für den
  Host. Ordner des Tools: von selbst neben `packages/signage` oder über dem
  Projekt, sonst `--debug-tool`. `player.js` schreibt in den Prompt `js`
  (Version, jede Seite mit ihren Links und wohin sie führen, gesperrte
  Links, Befehle, Socket, Skriptfehler) und zeichnet die Seiten der Version
  als Baum in `panelTreeDebug` (wie der Route-Baum im CMS, gezeigte Seite
  `selected`). `p()` steht auch dem Projekt-JS zur Verfügung. Ein Gerät hat
  kein `/_debug/` (404, Hinweis in der Konsole). `player.js` kommt mit der
  Version: wirkt erst nach Build/Deliver/Activate.
  Noch nicht: der Layer-Baum der Seite (`domLayersClient`) — `Layer`
  entfernt die `<!--cms-layer:…-->`-Marken, und die Layer-Daten (Namen,
  Templates) stehen in den Client-Daten im Head, die der Export weglässt.
- **Start, Restart, Stop im CMS** (Kopf des Servers in Devices, nur bei
  einem DEV-Server; *Reboot* fehlt dort, kein sudo):
  - *Start* (`startDev`, `DevServer::start()`): startet den Daemon unter
    Windows per WMI (`Win32_Process.Create` über PowerShell: kein Kind von
    Apache/php-cgi, überlebt die Anfrage und einen Apache-Neustart) in
    einem eigenen Konsolenfenster „Signage DEV <server>“, sonst
    `setsid nohup`. Ausgabe ins Fenster **und** per `--log` (Tee im
    Daemon) nach `var/signage/dev/<server>/daemon.log` — Start leert die
    Datei, ein Restart schreibt weiter. Fenster schließen = Daemon aus.
    Python: `SIGNAGE_PYTHON`, Laragons `bin/python/python-*` (neben dessen
    PHP) oder der PATH. Die Aktion wartet bis 8 s, ob der Kanal des Agents
    aufgeht; klappt es nicht, zeigt sie die Konsolenzeile und das Ende
    des Logs.
  - *Restart* (Befehl `restart`) und *Stop* (Befehl `stop`,
    `Commands\Model::DEV`, für Geräte abgelehnt) gehen an den Daemon:
    `restart` startet ihn mit denselben Argumenten neu (neuer Code, Ausgabe
    weiter in Konsole bzw. Log), `stop` beendet ihn. Einen Befehl von vor
    seinem Start (`created` in der Antwort des Hubs) meldet er als nicht
    ausgeführt — sonst beendete ein Klick, während er aus war, den
    nächsten Start sofort.
  - Ctrl+C in der Konsole geht weiter. Centrifugo läuft mit Laragon weiter.
- **Status über Relay** (`DevServer::status()`, für Punkt, Kopf, Overview,
  Problems): läuft = der Kanal `signage:<präfix>agent` hat einen
  Abonnenten (`Relay::channelOpen()`, der Agent hört dort per uni_sse).
  Die letzte Meldung vor `stop` trägt `stopped` → „Stopped …“ sofort, per
  Relay neu gezeichnet. Eine Meldung jünger als 20 s zählt als online
  (der Agent meldet sich, bevor er hört). Ohne Relay: wie ein Gerät
  (120 s nach der letzten Meldung). Ein abgeschossener Daemon steht beim
  nächsten Zeichnen auf „Not running“, nicht live. Die Player-Punkte
  folgen weiter ihrer letzten Meldung.
- Bis 2026-12-10 hieß das Skript `signage-dev.py`.
- Getestet 2026-12-09 mit headless Edge ohne Anmeldung: Deliver, Activate,
  Wechsel und zurück (Reload), Identify, Reload all, Screen off/on, Status
  und Presence in CMS und Overview; abends v8 aus dem neuen Ordner mit CSS,
  Bildern und gesperrtem Link auf eine Seite außerhalb der Version.

### Der Client der Website im Player (Phase 8, seit 2026-12-11)

Konzept: [../plans/signage-phase8.md](../plans/signage-phase8.md). Der
Player zeigt eine Seite auf zwei Arten (`public/player/player.js`):

| | body | client |
|---|---|---|
| Was läuft | `player.js` tauscht den Body (`layers/<knoten>.json`) | der Client der Website (dieselben Skripte, Layer, Übergänge), `player.js` beantwortet seine Anfragen |
| Adresse | `/player/?key=…&url=<seite>` | die der Seite: `/insel_02/jakob_goldschmidt/` |
| Wann | Version ohne `client` in `structure.json`, Vorschau im CMS, `&mode=body` | sonst, auf einem Server (Gerät, DEV-Server) |

- **Was der Build dazulegt** (`src/Export/Client.php`, `Builder`): Er ruft
  jede Seite ein zweites Mal als Ajax-Aufruf ab und nimmt die Antwort, wie
  PHP sie dem Browser gibt.
  - `structure.json` `client`: die Skripte der Seite in ihrer Reihenfolge,
    die nachgeladenen Klassen, `settings` ohne Host und Ordner.
  - `_sys/`, `_pkg/<paket>/`: Skripte des Systems und der Pakete (liegen
    nicht in `public/`), alle im selben Versionsordner.
  - Nicht in die Version kommt `systopic/relay` (`Client::NOT_KEPT_PACKAGES`,
    `NOT_KEPT_ROUTES`): weder `relay.js`/`centrifuge.js` noch die Client-Daten
    `singletons.relay`. Die Seiten einer Version ändern sich mit der nächsten
    Version, nicht auf ein Signal; die Daten tragen ein Token des CMS-Hubs,
    und der Client der Website würde sich am Centrifugo des Servers anmelden
    (`/connection/websocket/`, „transport closed“). Die Leitung zum Server
    hat der Player selbst.
  - `pages/<adresse>/<view>.json`: jeder Layer einmal, eigenes HTML ohne
    Kinder. `pages/<adresse>/page.json`: Client-Daten der Seite und ihr
    Layer-Baum als Verweise auf diese Dateien.
  - Hängt das HTML eines Layers an der gezeigten Seite, meldet der Build
    „Layers whose html differs with the page shown“ und behält die Fassung
    der eigenen Seite. Dann das Template ändern.
  - Eine Seite, die den Client nicht lädt oder keine Layer liefert: die
    Version entsteht ohne `client` (Meldung „Without the client of the
    website“), der Player bleibt bei body.
- **Der Pseudo-Server**: `player.js` ersetzt in seinem Fenster
  `XMLHttpRequest`. `server.js` bleibt unverändert und schickt
  `GET <gezeigt>~<gewünscht>`; die Antwort entsteht im Browser. Ein Layer
  ist `keep`, wenn die gezeigte Seite an derselben Stelle dieselbe Datei
  hat, sonst `new`. Geladen wird nur, was `new` ist: beim Öffnen einer
  Lightbox `page.json` und `lightbox.json`. PUT und POST bekommen eine
  leere Antwort. Eine Seite außerhalb der Version oder nicht für diesen
  Player: 404, der Player bleibt stehen und meldet es als Fehler.
- **Schlüssel**: Er kommt mit der Start-Adresse `/player/?key=…` und liegt
  danach im Tab (`sessionStorage`, ebenso `ws` und `debug`). Die Adressen
  der Seiten tragen ihn nicht.
- **Welche Seite nach einem vollen Laden**: An der Start-Adresse zeigt ein
  Player mit Schlüssel seine Seite aus dem CMS, egal was `url` sagt. An der
  Adresse einer Seite zählt die Adresse: Ein Neuladen von
  `/insel_02/jakob_goldschmidt/` zeigt wieder diese Seite, wie auf der
  Website. Darf der Player die Seite nicht zeigen, zeigt er seine eigene.
  *Reload* aus dem CMS und der neue Versuch bei fehlendem Inhalt gehen auf
  die Start-Adresse zurück, also auf die Seite aus dem CMS.
- **Loader je Adresse**: Der Agent (0.6) legt beim Aktivieren an jeder
  Adresse der Version eine Kopie des Loaders ab
  (`site/insel_02/jakob_goldschmidt/index.html`) und merkt sie in
  `addresses.json`; Adressen, die die neue Version nicht mehr hat, räumt er
  ab. Der DEV-Server liefert sie ohne Änderung aus.
- **Testen** (DEV-Server): `http://127.0.0.1:8402/player/?key=<key>`; im
  Netzwerk-Tab sieht man beim Klick auf einen Kasten zwei Abrufe unter
  `/v<n>/pages/…`. `&mode=body` zeigt dieselbe Version auf die alte Art.
- **Noch nicht**: die Vorschau im CMS im Client-Modus (sie spielt unter
  einem Pfad und bleibt bei body); der NanoPi (`fluxo-server`) kennt weder
  Format 2 noch die Loader-Kopien; `keep`-Layer ohne HTML auch auf der
  Website.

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
| *Build*: `Cannot fetch /…/: SSL certificate OpenSSL verify result: self-signed certificate (18)` | bis 2026-12-14 holte der Builder die Seiten per HTTPS vom CMS selbst; auf DEV (Laragon) ist das Zertifikat selbstsigniert | erledigt: der Builder rendert über die CLI-Strecke (`SiteProcess`). Für den DEV-Daemon steht `SIGNAGE_CMS_CA_FILE` = `C:/laragon/etc/ssl/laragon.crt` als `FcgidInitialEnv` in `C:/laragon/etc/apache2/fcgid.conf` (das Zertifikat nennt `192.168.10.157` im SAN) |
| *Build*: `Cannot render /…/: the request failed` oder `No PHP for the command line` | Der PHP-Prozess ist fehlgeschlagen oder hat keinen HTTP-Status geliefert. | Projekt-PHP-Log prüfen. Bei abweichendem PHP `SIGNAGE_PHP_CLI` auf die zur Site passende CLI-Version setzen. |
| *Build*: `the request timed out` oder `the site returned HTTP 5xx` | Der Seitenabruf im PHP-Prozess hat das Zeitlimit von 120 Sekunden erreicht oder einen Serverfehler geliefert. | Betroffene Seite und Projekt-PHP-Log prüfen. Die bisherige Inhaltsversion bleibt aktiv. |
| Build über die CLI-Strecke langsamer als über HTTP (19 Seiten: 13 s) | je Abruf (Seite, Ajax-Baum, fehlendes Bildformat) startet ein PHP; unter Windows kostet der Start mit allen Erweiterungen ~0,2 s (`php -n`: 0,04 s) | hinnehmen; schneller ginge es mit parallelen Prozessen |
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
| DEV-Server: Apache antwortet 403, Log `AH00038 … doesn't point to a file or directory` | Apache (Laragon, Windows) folgt keiner Junction, auch nicht einer mit `mklink /J` | keine Links mehr: seit Agent 0.4 (2026-12-10) liegt alles echt unter `site/`, `dev-server-daemon.py` liefert es selbst aus |
| DEV-Player unter `<site>/var/signage/…/player/` ohne CSS und Bilder (Splash fehlt), ein Test mit `structure.json` sieht trotzdem gut aus | eine Version adressiert ihre Dateien ab der Wurzel des Hosts (`/css/…`), unter einem Pfad des CMS zeigen sie ins Leere | eigener Webserver an der Wurzel (`dev-server-daemon.py`, Port 8402); beim Testen einen Screenshot ansehen, nicht nur Statuscodes |
| Build zieht den ganzen Baum mit (v5: 289 Dateien, 2,9 GB statt 87) | dem Link-Folgen reichte jede mitgeschriebene Seitenadresse, auch die im Breadcrumb-JSON-LD des Heads | nur Links folgen, deren Adresse im Body des Layers steht (`Builder::shows`) |
| Version gehört „keinem Server“ nach dem Umbau | `signage_version_server_id` fehlt, solange keine Abfrage sie nennt | `Versions.sql` nennt alle Spalten; die Migration `VersionServer` füllt sie beim Anlegen |
| DEV-Player reagiert nach dem Wechsel auf eine alte Version auf keinen Befehl mehr | `player.js` vor v4 (2026-12-09) kennt `ws=` nicht und verbindet sich unter einem Pfad nicht | Version neu bauen; einmal von Hand neu laden |
| `__pycache__/` im Paket nach `dev-server-daemon.py` | `importlib` schreibt Bytecode neben das geladene Modul | `sys.dont_write_bytecode = True` vor dem Laden (drin) |
| *Start* (DEV-Server) startet nichts, `daemon.log` bleibt unberührt — aus der CLI geht es | unter Apache (mod_fcgid) enthält `PATH` nur PHP und system32 (`FcgidInitialEnv` in `fcgid.conf`), `powershell.exe` wird nicht gefunden | PowerShell über den vollen Pfad (`%SystemRoot%\System32\WindowsPowerShell\v1.0\`); testen mit `env -i` und den Variablen aus `fcgid.conf` |
| Konsolenzeile des DEV-Servers: `can't open file 'C:\Users\…\vendor\…'` | in `cmd` wechselt `cd V:\…` das Laufwerk nicht (braucht `/d`) | Befehl mit absoluten Pfaden, ohne `cd` (`DevServer::command()`) |
| DEV-Daemon aus einem CLI-Test gestartet: holt Versionen, meldet aber nie, Befehle bleiben „Waiting for the server“ | in der CLI ist `Endpoint::url()` `http://`; Apache leitet auf https um, der POST des Berichts wird zum GET | im Payload `"server": {"HTTPS": "on", "SERVER_PORT": "443"}`; aus dem Browser kommt https von selbst |
| Agent: `manifest vN: format 1 … build again on the hub` | Version vor 2026-12-10 (volle Ordner, kein `v` je Datei); Agent 0.4 nimmt sie nicht | im CMS neu bauen (*Build*), die neue Version liefern |
| Agent wirft beim Format-Check, obwohl das Manifest Format 2 hat | die Meta des Manifests steht **oben** (`format`, `version`, …), nur die Dateien unter `files` — kein `meta`-Schlüssel im JSON | `manifest.get('format')`; in PHP `Manifest::load()` legt sie in `$meta` |
| Entfernen meldet viel mehr freien Platz, als da war (12,4 GB statt ~3 GB) | die alte Ablage verlinkte jede Datei hart aus dem Store; jede gelöschte Verknüpfung zählte voll | `Cleanup::delete` zählt eine Datei nur, wenn sie die letzte Verknüpfung war (`stat()['nlink']`, geht auch unter Windows) |
| DEV-Player reagiert nach dem Umstieg auf den Centrifugo des CMS auf keinen Befehl, Presence „offline“ | `player.js` kommt mit der Version: eine Version vor 2026-12-10 mittags kennt das Kanal-Präfix nicht und hört auf `signage:all`, der Agent sendet auf `signage:<präfix>all` | neu bauen, liefern, aktivieren, dann den Player einmal von Hand neu laden |
| `dev-server-daemon.py` bricht beim Start ab: `UnicodeEncodeError: 'charmap' codec can't encode character` | Windows-Konsole (cp1252) druckt kein `→` oder `…` | Ausgaben in ASCII halten; zur Not `PYTHONIOENCODING=utf-8` |
| Entfernen einer Version: `1451 Cannot delete or update a parent row … signage_server_staged_version_id` | die Server-Zeile nennt die Version (gehalten/staged, aktiv, deliver, activate) per Fremdschlüssel | `Cleanup::remove` setzt diese Felder vor dem Löschen auf null; die nächste Meldung des Agents setzt sie neu |
| Bild oder Video 404 nur auf dem Server, die Seite selbst stimmt | Projekt-JS setzt eine Adresse selbst zusammen (`'/var/formats/' + name`); `Rebase` sieht nur fertige Adressen und setzt `/v<k>/` nicht ein | Adresse aus dem HTML nehmen (`data-…`, `currentSrc`), nicht im JS bauen |
| Nach dem Update auf Agent 0.4 antwortet `/player/` mit 404 | der Agent entfernt beim Start die alte Ablage (`store/`, `versions/`, `current`); bis eine Version im neuen Format geliefert und aktiv ist, liegt unter `site/` kein Loader | Version bauen, *Deliver*, *Activate* (oder *Activate: As soon as staged*) |
