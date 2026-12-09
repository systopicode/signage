# Signage auf DEV — Ablauf, Ordner, Prozesse

Wie eine Version vom CMS bis in den Browser-Player kommt, wenn der Rechner
des CMS auch den Server spielt (Phase 6). Bedienung und Fallen:
[signage.md](signage.md) → „DEV-Server auf diesem Rechner“.

Beispiel: Projekt `dekarium.screens`, Package 1 „Dekarium“, Server
`dekarium-01`, Player „Insel 01“ (Key `beafc0d27384a3ef`), Stand 2026-12-09.
Pfade relativ zum Projektordner `V:\www\projects.signage\dekarium.screens`.

Diagramme: Mermaid (VS Code: Erweiterung *Markdown Preview Mermaid Support*).

## 1. Überblick

Drei Rollen auf einem Rechner: **Hub** (das CMS selbst), **Server**
(Agent + Centrifugo) und **Player** (ein Browser). Sie reden nur über HTTP
und WebSocket miteinander — genau wie später über das Netz.

```mermaid
flowchart LR
  subgraph HUB["HUB = das CMS · Apache + PHP (Laragon)"]
    ED["Editor im Admin<br/>Signage › Packages, Devices"]
    BUILD["Builder<br/>src/Export/Builder.php"]
    SITE["die Website selbst<br/>(Seiten, Medien)"]
    EP["Hub-Endpoint<br/>public/signage/hub/v1/<br/>src/Hub/Endpoint.php"]
    PREV["Vorschau Open<br/>public/signage/preview/1/4/"]
    DB[("MySQL dekarium.screens<br/>Tabellen signage_*")]
  end

  subgraph HFS["var/signage/ · Build-Ordner des Hubs"]
    HSTORE["store/ sha256"]
    HV["1/4/ = Package 1, Version 4"]
  end

  subgraph SRV["SERVER = python signage-dev.py"]
    AG["Agent<br/>server/agent/signage-agent.py"]
    CF["Centrifugo 6.9.7<br/>WebSocket 127.0.0.1:8400<br/>API 127.0.0.1:8401"]
  end

  subgraph SFS["var/signage-dev/dekarium-01/ · Arbeitsordner des Agents"]
    SSTORE["store/ sha256"]
    SV["versions/3, versions/4"]
  end

  ACT["public/var/signage/dekarium-01/<br/>= aktive Version (current)"]
  PL["PLAYER = Browser, nicht angemeldet<br/>.../dekarium-01/player/?key=...&ws=..."]

  ED -->|Build| BUILD
  BUILD -->|rendert jede Seite per HTTP, ohne Session| SITE
  BUILD --> HSTORE
  BUILD --> HV
  BUILD -->|neue Version| DB
  ED -->|Deliver, Activate, Befehle| DB
  ED -->|Open| PREV
  PREV -.liest.-> HV

  AG -->|POST status alle 10 s| EP
  EP <-->|Soll und Ist| DB
  AG -->|GET manifest/4, GET file/sha256| EP
  EP -.liest.-> HV
  EP -.liest.-> HSTORE
  AG --> SSTORE
  SSTORE -->|Hardlinks| SV
  SV -->|Activate: Hardlinks| ACT
  AG <-->|HTTP-API: publish, presence, history| CF

  PL -->|statische Dateien über Apache| ACT
  PL <-->|WebSocket| CF
```

Der Player spricht **nie** mit dem CMS: nur mit den statischen Dateien in
`public/var/signage/dekarium-01/` und mit Centrifugo. Dass beides unter der
Adresse des CMS liegt, ist auf DEV Zufall (Apache ist halt schon da).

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
  E->>C: Packages › Build
  C->>C: jede Seite per curl rendern → layers/, Dateien → store/, var/signage/1/4/
  C->>C: DB: signage_versions v4

  Note over E,A: Ausliefern
  E->>C: Deliver v4 (DB: Soll deliver = 4)
  loop alle 10 s
    A->>H: POST status (aktive Version, Versionen, Player, done)
    H-->>A: deliver 4, activate, commands
  end
  A->>H: GET manifest/4
  A->>H: GET file/sha256 (nur was im store fehlt, fortsetzbar)
  A->>A: sha256 prüfen, versions/4 aus Hardlinks, structure.json prüfen
  A->>H: POST status (versions: 3, 4)

  Note over E,P: Aktivieren
  E->>C: Activate v4 (oder sofort, wenn Package auf „As soon as staged“)
  A->>H: POST status
  H-->>A: activate 4
  A->>A: public/var/signage/dekarium-01 neu aus Hardlinks von versions/4
  A->>F: publish signage:all {reload, version 4}
  F-->>P: reload
  P->>P: lädt structure.json, layers/2.json neu
  P->>F: publish signage:status.key (zeigt /insel_01/)

  Note over E,P: Status und Befehle
  A->>F: presence signage:player.key, history signage:status.key
  A->>H: POST status (Player online, url)
  H->>C: DB: Server, Player, Events → Overview, Devices
  E->>C: Devices › Identify (DB: signage_commands)
  H-->>A: commands [identify, player key]
  A->>F: publish signage:player.key {identify}
  F-->>P: identify (Overlay)
  A->>H: POST status (done: id)
```

## 3. Was in den Ordnern liegt

### Hub-Seite: `var/signage/` (vom Builder geschrieben, PHP)

```
var/signage/
├── store/                         jede Datei aller Versionen genau einmal, Name = ihr sha256
│   ├── 0c78…dbf1c                 z. B. ein Video (128 MB)
│   ├── …                          335 Dateien
│   └── hashes.json                Cache Pfad → [Größe, Zeit, sha256]: große Dateien
│                                  werden nur neu gehasht, wenn sie sich geändert haben
└── 1/                             Package-ID 1 „Dekarium“
    ├── 2/  3/                     ältere Versionen
    └── 4/                         Version 4 — genau das, was ein Server ausliefert;
        │                          ihre Wurzel ist "/" (Adressen sind umgeschrieben)
        ├── manifest.json          alle 336 Dateien mit sha256 + Größe, contentHash, Package, Nummer
        ├── structure.json         Startseite, Seiten (Knoten → URL, Titel, Layer),
        │                          URL → Knoten, Player (Key → Server, Startseite
        │                          /insel_01/, Auflösung, Touch), CSS/JS/Meta
        ├── index.html             Lader: holt nur player/player.js
        ├── player/                index.html + player.js (aus public/player/ des Pakets)
        ├── layers/<knoten>.json   60 Seiten: Titel, Body-Klasse, Body-HTML
        ├── css/ js/ fonts/ img/   die Projektdateien, die die Seiten benutzen
        └── var/formats/… var/original/…   Medien: Bildformate, Videos (261 Dateien)
```

- **Keine HTML-Datei pro Seite.** Eine Seite ist `layers/<knoten>.json`;
  `player.js` setzt ihren Body ein und lädt CSS/JS des Projekts einmal.
  Links zwischen Seiten lädt der Player selbst (kein Request ans CMS).
- **Alles außer `manifest.json` ist ein Hardlink in `store/`.** Version 4
  zeigt 2,9 GB, belegt aber nur, was neu ist; zehn Versionen mit denselben
  Videos kosten die Videos einmal.
- **Wie der Builder baut** (`src/Export/`):
  1. Seiten unter dem Knoten des Packages (`PageChoice`).
  2. Jede Seite per **PHP curl** von der Website holen, ohne Session — was
     ein Besucher sieht, kommt in die Version; unveröffentlicht = 404 =
     bleibt draußen.
  3. `Layer` zieht Titel, Body-Klasse und Body heraus, `Rebase` schreibt
     die Adressen auf `/` um.
  4. Benutzte Dateien aus `public/` dazulegen (auch `url()` in CSS;
     fehlende Bildformate erst bei der Site anfordern) → `Store` hasht und
     verlinkt.
  5. Player-Dateien, `structure.json` (mit den Playern aller Server dieses
     Packages), `manifest.json`.
  6. Gleicher `contentHash` wie die letzte Version → keine neue Version.
- Der **Hub hat keinen eigenen Ordner**: Er ist die PHP-Route
  `signage/hub/v1/` im CMS und liest direkt aus diesem Build-Ordner.

### Server-Seite: `var/signage-dev/dekarium-01/` (vom Agent geschrieben, Python)

Auf dem NanoPi heißt dieser Ordner `/var/lib/signage/`.

```
var/signage-dev/dekarium-01/
├── store/<sha256>       vom Hub geholt und geprüft (335 Dateien)
├── versions/
│   ├── 3/               Hardlinks in store/ — behalten werden: aktive,
│   └── 4/               gewünschte und eine ältere zum Zurückschalten
├── active               "4" — nur Windows; auf Linux ist current ein Symlink
├── commands.json        ausgeführte Befehle (IDs), bis der Hub sie als done kennt
├── centrifugo.json      Config des lokalen Centrifugo (Ports, Namespace, API-Key)
└── centrifugo.log
```

### Was ausgeliefert wird: `public/var/signage/dekarium-01/`

Der Ordner `current` des Servers: dieselben Dateien wie `versions/4`, als
Hardlinks (Apache unter Windows folgt keiner Junction). Bei *Activate* baut
der Agent ihn neu und tauscht per Umbenennen. `public/var` ist weder in Git
noch im Sync.

## 4. Prozesse und Bibliotheken

| Prozess | Gestartet von | Code | Bibliotheken |
|---|---|---|---|
| Apache + PHP (fcgid) | Laragon | CMS, Panels `015_signage`, Builder, Hub-Endpoint (`hub.php`), Vorschau (`preview.php`) | PHP curl (Builder), `systopic/db` (ORM) |
| MySQL 8.4 | Laragon | Tabellen `signage_hubs`, `_packages`, `_versions`, `_servers`, `_players`, `_commands`, `_events` | — |
| `python …/server/dev/signage-dev.py` | du, Konsole im Projektordner | schreibt `centrifugo.json`, startet Centrifugo, lädt den Agent, beendet beides mit Ctrl+C | nur Python-Standardbibliothek |
| Agent (im selben Python-Prozess) | `signage-dev.py` | `server/agent/signage-agent.py`: Hub-Protokoll, store, Versionen, Aktivieren, Befehle | nur Standardbibliothek: `urllib`, `ssl`, `hashlib`, `json` — keine pip-Pakete |
| `centrifugo.exe` 6.9.7 | `signage-dev.py` (Kindprozess) | `C:/laragon/bin/centrifugo/` | — |
| Browser-Player | du, Browser ohne Anmeldung | `player/player.js` | kein Framework; WebSocket direkt mit dem JSON-Protokoll von Centrifugo |

## 5. Centrifugo-Kanäle (Namespace `signage`)

| Kanal | sendet | hört | Inhalt |
|---|---|---|---|
| `signage:all` | Agent (API) | alle Player | `reload` nach Activate, Befehle an alle |
| `signage:player.<key>` | Agent (API) | ein Player — seine Presence heißt „online“ | `identify`, `screenOff`, `screenOn`, `reload` |
| `signage:status.<key>` | Player | Agent (letzter Eintrag der History) | was er zeigt (`url`), Fehler |
| `signage:hello` | Player | Agent (History, 50) | sein Key — auch wenn er in der Version unbekannt ist |

Ports auf DEV: 8400 WebSocket (`&ws=ws://127.0.0.1:8400/connection/websocket`),
8401 API und `/health`. Auf dem Gerät reicht Caddy `/connection/` am selben
Host weiter, dort braucht der Player kein `ws=`.

## 6. DEV und Gerät nebeneinander

| | Gerät (NanoPi) | DEV auf diesem Rechner |
|---|---|---|
| Hub | CMS über VPN (später Hub `server` von Lars) | dasselbe CMS, Hub `local` |
| Arbeitsordner des Agents | `/var/lib/signage/` | `var/signage-dev/dekarium-01/` |
| aktive Version | `current` → `versions/4` (Symlink) | `public/var/signage/dekarium-01/` (Hardlinks) |
| Webserver für Player | Caddy | Apache (Laragon) |
| Centrifugo | systemd-Dienst `signage-centrifugo`, über Caddy am selben Host | Kindprozess, `127.0.0.1:8400` |
| Agent | systemd-Dienst `signage-agent` | in `signage-dev.py` |
| Befehle reboot / restart | per sudo systemctl | schlagen fehl (kein sudo), der Hub bekommt sie als Fehler zurück |
| Player | Kiosk-Browser / App am Bildschirm | Browserfenster, `…/player/?key=…&ws=…` |

## 7. Abgrenzung: Vorschau „Open“

*Open* in Packages zeigt eine Version **ohne** Server:
`public/signage/preview/1/4/player/?key=…` liest direkt aus
`var/signage/1/4/` (PHP, nur angemeldet, Adressen beim Ausliefern
umgeschrieben). Kein Agent, kein Centrifugo, keine Befehle, kein Status —
zum Ansehen einer Version. Der DEV-Server dagegen prüft den ganzen Weg.
