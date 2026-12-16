# Signage auf DEV — Ablauf, Ordner, Prozesse

Für echte Geräte gilt der [Büroablauf für NanoPi, R1 und Android](../../EINRICHTUNG.md).

Wie eine Version vom CMS bis in den Browser-Player kommt, wenn der Rechner
des CMS auch den Server spielt (Phase 6). Bedienung und Fallen:
[signage.md](signage.md) → „DEV-Server auf diesem Rechner“.

Beispiel: Projekt `dekarium.screens`, Server `dekarium-01` (id 1, Key
`b0bfaa1d5af4812d`), Player „Insel 01“ (Key `beafc0d27384a3ef`), Stand
2026-12-10 (Versionsadressen `/v<k>/…`, kein Store, Plan §12.3). Pfade relativ zum
Projektordner `V:\www\projects.signage\dekarium.screens`.

Diagramme: Mermaid (VS Code: Erweiterung *Markdown Preview Mermaid Support*).

## 1. Überblick

Drei Rollen auf einem Rechner: **Hub** (das CMS selbst), **Server**
(Agent + Centrifugo + kleiner Webserver) und **Player** (ein Browser). Sie
reden nur über HTTP und WebSocket miteinander — genau wie später über das
Netz.

```mermaid
flowchart LR
  subgraph HUB["HUB = das CMS · Apache + PHP (Laragon)"]
    ED["Editor im Admin<br/>Signage › Devices › Server"]
    BUILD["Builder<br/>src/Export/Builder.php"]
    SITE["die Website selbst<br/>(Seiten, Medien)<br/>schreibt mit: Recording"]
    EP["Hub-Endpoint<br/>public/signage/hub/v1/<br/>src/Hub/Endpoint.php"]
    PREV["Vorschau Open<br/>public/signage/preview/1/12/"]
    DB[("MySQL dekarium.screens<br/>Tabellen signage_*")]
  end

  subgraph HFS["var/signage/hub/ · was der Hub hält"]
    HV["servers/dekarium-01/v10/, v12/<br/>je Ordner nur Neues"]
    REC[".recordings/ (nur während Build)"]
  end

  subgraph SRV["SERVER = python dev-server-daemon.py"]
    AG["Agent<br/>server/agent/signage-agent.py"]
    WS["Webserver der Player<br/>127.0.0.1:8402<br/>/ = site/, /connection/ → 8000"]
  end

  CF["Centrifugo des CMS (systopic/relay, Laragon)<br/>127.0.0.1:8000, API 8001<br/>Kanäle signage:dekarium.screens.dekarium-01.…"]

  subgraph SFS["var/signage/dev/dekarium-01/ · Arbeitsordner des Agents"]
    SV["site/v10/, site/v12/<br/>manifests/v10.json, v12.json"]
    ACT["site/current.json = aktive Version"]
  end

  PL["PLAYER = Browser, nicht angemeldet<br/>http://127.0.0.1:8402/player/?key=..."]

  ED -->|Build| BUILD
  BUILD -->|rendert die Seiten der Player je in einem<br/>eigenen PHP-Prozess (CLI), X-Signage-Record| SITE
  SITE -->|Dateien, Seitenlinks| REC
  BUILD -.liest.-> REC
  BUILD --> HV
  BUILD -->|neue Version des Servers| DB
  ED -->|Deliver, Activate, Befehle| DB
  ED -->|Open| PREV
  PREV -.liest.-> HV

  AG -->|POST status alle 10 s| EP
  EP <-->|Soll und Ist| DB
  AG -->|GET manifest/12, GET file/sha256| EP
  EP -.liest.-> HV
  AG -->|Dateien an ihre Adresse| SV
  SV -->|Activate: current.json, Loader| ACT
  AG <-->|HTTP-API: publish, presence, history| CF
  CF -->|SSE: poke auf …agent| AG
  EP -->|Relay: Tabelle geändert| CF
  C2["Hub\Push (Deliver, Activate, Befehl)"] -->|poke| CF
  WS -.liefert.-> SV
  WS -.liefert.-> ACT

  PL -->|statische Dateien an der Wurzel| WS
  PL <-->|WebSocket über /connection/| WS
```

Der Player spricht **nie** mit dem CMS: nur mit dem Webserver auf 8402,
der `site/` an der Wurzel ausliefert und `/connection/` an Centrifugo
weiterreicht — wie Caddy auf dem Gerät.

## 2. Der Ablauf Schritt für Schritt

```mermaid
sequenceDiagram
  autonumber
  actor E as Editor
  participant C as CMS (PHP)
  participant H as Hub-Endpoint (PHP)
  participant A as Agent (Python)
  participant F as Centrifugo
  participant P as Player (Browser)

  Note over E,C: Bauen
  E->>C: Devices › dekarium-01 › Build
  C->>C: Seite jedes Players rendern (php public/index.php + X-Signage-Record), Unterseiten,<br/>bei Navigation „links“ die verlinkten Seiten (nur Links im Body)
  C->>C: nur neue/geänderte Dateien → servers/dekarium-01/v12/, Adressen /v<k>/…, changes.txt
  C->>C: DB: signage_versions v12 (server 1)

  Note over E,A: Ausliefern
  E->>C: Deliver v12 (DB: Soll deliver = 12)
  C->>F: poke auf signage:<präfix>agent (Hub\Push über Relay)
  F-->>A: poke (SSE) — sonst spätestens nach 10 s
  A->>H: POST status (aktive Version, Versionen, Player, done)
  H-->>A: deliver 12, activate, commands, versions
  A->>H: GET manifest/12
  A->>H: GET file/sha256 (nur was unter site/v<k>/<pfad> fehlt, fortsetzbar)
  A->>A: sha256 prüfen, nach site/v<k>/<pfad>, structure.json prüfen, manifests/v12.json
  A->>H: POST status (versions: 10, 12)

  Note over E,P: Aktivieren
  E->>C: Activate v12 (oder sofort, wenn der Server auf „As soon as staged“ steht)
  C->>F: poke
  F-->>A: poke (SSE)
  A->>H: POST status
  H-->>A: activate 12
  A->>A: Loader nach site/, site/current.json per rename
  A->>F: publish signage:all {reload, version 12}
  F-->>P: reload
  P->>P: liest /current.json, lädt /v12/player/player.js, /v12/structure.json, /v12/layers/2.json
  P->>F: publish signage:status.key (zeigt /insel_01/)

  Note over E,P: Status und Befehle
  A->>F: presence signage:player.key, history signage:status.key
  A->>H: POST status (Player online, url, Fehler)
  H->>C: DB: Server, Player, Events → Overview, Devices
  E->>C: Devices › Identify (DB: signage_commands)
  H-->>A: commands [identify, player key]
  A->>F: publish signage:player.key {identify}
  F-->>P: identify (Overlay)
  A->>H: POST status (done: id)
```

## 3. Was in den Ordnern liegt

### Hub-Seite: `var/signage/hub/` (vom Builder geschrieben, PHP)

```
var/signage/hub/
├── hashes.json                    Cache Pfad → [Größe, Zeit, sha256]: große Dateien
│                                  werden nur neu gehasht, wenn sie sich geändert haben
├── .recordings/<id>/<knoten>.json während eines Builds: was jede Seite benutzt hat
└── servers/
    └── dekarium-01/               ein Server = sein Paket (Name als Slug)
        ├── v10/                   nur, was mit v10 neu kam: dekarium.css samt
        │                          Schriften und SVGs (114 KB), Rest lag in v9
        └── v12/                   konsolidiert: alle 87 Dateien im eigenen Ordner
            ├── changes.txt        gegen v10: +neu ~geändert -entfernt, KB zum Holen, Pfade
            │                      (nur für Menschen, nicht im Manifest)
            ├── manifest.json      format 2; je Datei sha256, Größe und v (ihr Ordner)
            ├── source.json        Rohstruktur und Roh-Layer: Consolidate ohne Rendern
            ├── structure.json     Startseite, Seiten (Knoten → URL, Titel, Layer
            │                      /v12/layers/2.json), URL → Knoten, Player (Key →
            │                      Startseite, reach, pages, Auflösung, Touch), CSS/JS/Meta
            ├── index.html         Loader (wie player/index.html)
            ├── player/            index.html (Loader: liest /current.json) + player.js
            ├── layers/<knoten>.json   5 Seiten: Titel, Body-Klasse, Body-HTML
            ├── css/ js/ fonts/ img/   die Projektdateien, die die Seiten benutzen
            └── var/formats/… var/original/…   Medien: Bildformate, Videos
```

- **Keine HTML-Datei pro Seite.** Eine Seite ist `layers/<knoten>.json`;
  `player.js` setzt ihren Body ein und lädt CSS/JS des Projekts einmal.
  Links zwischen Seiten lädt der Player selbst (kein Request ans CMS);
  Links auf Seiten außerhalb (oder außerhalb der `pages` des Players)
  sperrt er und meldet sie als Fehler.
- **Ein Ordner enthält nur, was mit seiner Version neu kam; nichts ist
  verlinkt.** Jede Adresse nennt den Ordner (`/v9/var/formats/…`). Eine
  unveränderte Datei bleibt, wo sie ist; Bildvarianten und eine CSS mit
  ihren Schriften ziehen nur gemeinsam um. *Consolidate* legt alles in
  eine neue Version, danach lassen sich die alten entfernen.
- **Wie der Builder baut** (`src/Export/`):
  1. Die Player des Servers mit Seite; je Player Seite + Unterseiten
     (`PageChoice`), bei *Navigation: links* rekursiv die verlinkten Seiten.
  2. Jede Seite in einem **eigenen PHP-Prozess** rendern (`SiteProcess`:
     `php public/index.php -`, die CLI-Strecke von `systopic/system`), ohne
     Benutzer und Session, mit `X-Signage-Record` — was ein Besucher sieht, kommt in die Version;
     unveröffentlicht = 404 = bleibt draußen. Die Seite schreibt dabei mit,
     welche Dateien (`Sources::url/href/prefix`, auch Assets) und Seiten
     (`Sources::page`) sie benutzt (`Recording`).
  3. `Layer` zieht Titel, Body-Klasse und Body heraus (Adressen noch roh,
     so auch in `source.json`). Einem Seitenlink wird nur gefolgt, wenn er
     im Body steht.
  4. Mitgeschriebene Dateien aus `public/` dazunehmen (auch `url()` in CSS;
     fehlende Bildformate erst bei der Site anfordern), hashen
     (`hashes.json`). `Folders` entscheidet je Datei den Ordner, `Rebase`
     schreibt die Adressen auf `/v<k>/…` um. Von Hand gebaute
     `var/`-Adressen im HTML → Hinweis.
  5. Neue Dateien kopieren, Player-Dateien, `structure.json`,
     `manifest.json`, `source.json`, `changes.txt`.
  6. Gleicher `contentHash` wie die letzte Version → keine neue Version.
- Der **Hub hat keinen eigenen Prozess**: Er ist die PHP-Route
  `signage/hub/v1/` im CMS und liest direkt aus `var/signage/hub/`.

### Server-Seite: `var/signage/dev/dekarium-01/` (vom Agent geschrieben, Python)

Auf dem NanoPi heißt dieser Ordner `/var/lib/signage/`.

```
var/signage/dev/dekarium-01/
├── site/                das liefert der Webserver an der Wurzel aus
│   ├── v9/ v10/ v12/    die Dateien unter /v<k>/<pfad>, vom Hub geholt und
│   │                    geprüft; was keine behaltene Version braucht, geht
│   ├── current.json     {"version":12,"structure":"/v12/structure.json",
│   │                     "player":"/v12/player/player.js"}
│   ├── index.html       Loader der aktiven Version
│   └── player/index.html
├── manifests/           v10.json, v12.json: gehaltene Versionen — behalten
│                        werden aktive, gewünschte und eine ältere zum Zurückschalten
├── incoming/            Dateien im Transfer (<sha256>.part, fortsetzbar)
└── commands.json        ausgeführte Befehle (IDs), bis der Hub sie als done kennt
```

`current.json` nennt auf DEV auch das Kanal-Präfix: `"channels":
"dekarium.screens.dekarium-01."`.

Bis 2026-12-10 (Agent 0.3): `store/`, `versions/v<n>/` aus Hardlinks,
`current` (Symlink bzw. unter Windows ein Ordner aus Hardlinks). Agent 0.4
entfernt das beim Start.

`var/` ist weder in Git noch im Sync (`.htsync` → `ignore`).

## 4. Prozesse und Bibliotheken

| Prozess | Gestartet von | Code | Bibliotheken |
|---|---|---|---|
| Apache + PHP (fcgid) | Laragon | CMS, Panels `015_signage`, Builder, Hub-Endpoint (`hub.php`), Vorschau (`preview.php`), Recording (`Frontend::boot`) | PHP-CLI je Seite (Builder, `SiteProcess`), `systopic/db` (ORM), `systopic/system` `Http\Sources` |
| MySQL 8.4 | Laragon | Tabellen `signage_hubs`, `_servers`, `_players`, `_versions`, `_commands`, `_events` (`_packages` nur Altlast) | — |
| `python …/server/dev/dev-server-daemon.py` | du, Konsole im Projektordner | prüft die Config des Centrifugo des CMS, startet den Webserver, lädt den Agent, Ctrl+C beendet beides | nur Python-Standardbibliothek |
| Agent (im selben Python-Prozess) | `dev-server-daemon.py` | `server/agent/signage-agent.py`: Hub-Protokoll, Dateien nach `site/v<k>/`, Versionen, Aktivieren (`current.json`), Befehle; Thread `push` hört per SSE auf das poke | nur Standardbibliothek: `urllib`, `ssl`, `hashlib`, `hmac`, `json` — keine pip-Pakete |
| Webserver der Player (Thread) | `dev-server-daemon.py` | `http.server` mit Range, WebSocket-Tunnel für `/connection/` | Standardbibliothek |
| `centrifugo.exe` | Laragon (Procfile, systopic/relay) | `C:/laragon/bin/centrifugo/`, Config `C:/laragon/etc/centrifugo/config.json` — derselbe für Relay und Signage | — |
| Browser-Player | du, Browser ohne Anmeldung | `player/player.js` | kein Framework; WebSocket direkt mit dem JSON-Protokoll von Centrifugo |

## 5. Centrifugo-Kanäle (Namespace `signage`)

Auf DEV mit Präfix nach `signage:` (`dekarium.screens.dekarium-01.`), auf
dem Gerät ohne.

| Kanal | sendet | hört | Inhalt |
|---|---|---|---|
| `signage:agent` | Hub (`Hub\Push`) | Agent (SSE, Token mit `channels`) | `poke`: melde dich jetzt |
| `signage:all` | Agent (API) | alle Player | `reload` nach Activate, Befehle an alle |
| `signage:player.<key>` | Agent (API) | ein Player — seine Presence heißt „online“; der Agent hört dort `join`/`leave` (SSE) und meldet sie sofort | `identify`, `screenOff`, `screenOn`, `reload` |
| `signage:status.<key>` | Player | Agent (SSE: meldet sofort; Inhalt aus dem letzten Eintrag der History) | was er zeigt (`url`), Fehler |
| `signage:hello` | Player | Agent (SSE: meldet sofort; History, 50) | sein Key — auch wenn er in der Version unbekannt ist |

Ports auf DEV: 8000 WebSocket/SSE, 8001 API und `/health` (Centrifugo des
CMS), 8402 Webserver der Player (reicht `/connection/` an 8000 weiter, der
Player braucht kein `ws=`). Daneben der Relay-Kanal `data:dekarium.dev/signage_servers`:
eine Meldung des Agents zeichnet offene Admin-Seiten neu, wenn sie etwas
Sichtbares ändert (seit 2026-12-13, vorher jede).

## 6. DEV und Gerät nebeneinander

| | Gerät (NanoPi) | DEV auf diesem Rechner |
|---|---|---|
| Hub | CMS über VPN (später Hub `server` von Lars) | dasselbe CMS, Hub `local` |
| Arbeitsordner des Agents | `/var/lib/signage/` | `var/signage/dev/dekarium-01/` |
| aktive Version | `site/current.json` | dasselbe |
| Cache | Caddy: `/v<k>/` immutable, sonst no-cache | dasselbe im Webserver-Thread |
| Webserver für Player | Caddy | Thread in `dev-server-daemon.py`, `127.0.0.1:8402` |
| Centrifugo | systemd-Dienst `signage-centrifugo`, über Caddy am selben Host; der des CMS getrennt, Verbindung über das VPN | einer für CMS und Server (Laragon), Kanäle mit Präfix |
| Agent | systemd-Dienst `signage-agent` | in `dev-server-daemon.py` |
| Befehle reboot / restart | per sudo systemctl | schlagen fehl (kein sudo), der Hub bekommt sie als Fehler zurück |
| Player | Kiosk-Browser / App am Bildschirm | Browserfenster, `http://127.0.0.1:8402/player/?key=…` |

## 7. Abgrenzung: Vorschau „Open“

*Open* in der Versionsliste des Servers zeigt eine Version **ohne** Server:
`public/signage/preview/1/12/player/?key=…` (Server-ID, Nummer) liest direkt
aus `var/signage/hub/servers/dekarium-01/v<k>/` (PHP, nur angemeldet;
`current.json` wird erzeugt, Adressen beim Ausliefern umgeschrieben). Kein Agent, kein Centrifugo, keine Befehle,
kein Status — zum Ansehen einer Version. Der DEV-Server dagegen prüft den
ganzen Weg.
