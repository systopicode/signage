# Fluxo Signage — Gesamtkonzept

Stand 2026-12-08 · überarbeitet, Grundlage für die Umsetzung

Grundlage: die Pakete `system`, `cms`, `relay`. Ziel: Inhalte für Public
Screens, Touch-Terminals und Präsentationswände im CMS pflegen und als
**unveränderliche Pakete** auf Server vor Ort übertragen, die ohne PHP,
Datenbank und Internet abspielen.

Entschieden:

- 2026-12-08: **keine Sites.** Je Installation ein eigenes Projekt (z. B.
  `projects.signage/dekarium.screens`, `projects.signage/hzd-lobby.wall`).
  Ein Projekt kann mehrere Packages haben (Teilbäume, `node_id`).
- 2026-12-08: vier Items: **Hub, Server, Player, Package** (§2).
- 2026-12-08: GUI, Bezeichner, Tabellen, Meldungen: **Englisch**.
- 2026-12-08: Die Start-URL eines Players ist die URL der Seite, an der er
  hängt (`signage_player_node_id` → Seite → URL). Sie steht in der
  Strukturdatei des Packages.
- Der Hub (VPN, Zwischenspeicher, Weiterleitung) wird **parallel von Lars**
  gebaut; dieses Paket spricht ihn über eine Schnittstelle an (§7).
- 2026-12-08: **DEV-Server ohne Lars:** zum Testen spielt der lokale
  Webserver des CMS selbst den Server. Die Dateien der aktiven Version
  liegen unter `public/signage/…/…` (statisch, ohne PHP und ohne Login),
  der Player ist ein Browserfenster auf demselben Rechner (zum Testen ein
  anderer Browser, nicht angemeldet). Aufruf über einen Link wie die
  Vorschau. Das kommt vor den Hub `server` (Phase 6).

---

## 1. Kurzfassung

```
 Redaktion ──https──▶ Fluxo CMS (Projekt, z. B. dekarium.screens)
                         │  Package = Export eines Teilbaums (node_id | null)
                         │  Version  = unveränderlicher Stand mit Manifest
                         ▼
                      Hub  (WireGuard-Server; local | server | remote)
                         │  Pakete zwischenspeichern und weiterleiten,
                         │  Status nach oben, Befehle nach unten
                         ▼
 Standort-LAN ── Server (NanoPi, 2× LAN, kein PHP, keine DB)
                    WireGuard-Client · Webserver · Centrifugo · Gateway
                    Version empfangen (Diff), prüfen, atomar umschalten,
                    „new content“ per WebSocket an die Player
                         ├── Player 1: Kiosk-Browser → HDMI-Display (+ USB-Touch)
                         └── Player n: …
```

Grundsätze:

1. **Redaktion zentral, Wiedergabe autark.** Nach der Übertragung braucht der
   Standort weder Internet noch CMS.
2. **Keine direkte Verbindung CMS ↔ Server.** Alles läuft über den Hub; er
   kann Pakete zwischenspeichern und Meldungen gezielt weitergeben.
3. **Eine Version ist unveränderlich.** Manifest mit sha256 je Datei,
   übertragen wird nur, was dem Server fehlt; Umschalten atomar, die
   Vorversion bleibt für den Rollback.
4. **Gleiches Rendern wie im CMS.** Die Seiten eines Packages werden mit den
   Templates des Projekts erzeugt, nicht mit eigenen Export-Templates.

---

## 2. Die vier Items

| Item | Was | Wo gepflegt |
|---|---|---|
| **Hub** | VPN-Server, mit dem sich CMS und Server verbinden; Zwischenspeicher und Weiterleitung von Versionen, Status, Befehlen | CMS (Eintrag), Betrieb durch Lars' Hub |
| **Server** | Gerät im Zielnetz (NanoPi), mit einem Hub verbunden; empfängt Versionen, installiert, schaltet um, meldet; Gateway zu den Playern | CMS |
| **Player** | Abspieleinheit: Kiosk-Browser, HDMI zum Display, optional USB-Touch o. a. Eingabe; hängt an einem Server und an einer Seite | CMS |
| **Package** | Export der Seiten unterhalb einer `node_id` (`null` = alles); jeder Bau ergibt eine **Version** | CMS |

### Datenmodell (`src/Tables/`)

Tabellen und Spalten nach dem ORM (`system/.cursor/docs/orm.md`):
`TABLE_PREFIX = 'signage'`, Spaltenpräfix je Tabelle.

| Tabelle | Präfix | Spalten (Auswahl) |
|---|---|---|
| `signage_hubs` | `signage_hub` | `name`, `type` (`local`, `server`, `remote`), `endpoint`, `status`, `last_seen` |
| `signage_servers` | `signage_server` | `name`, `hub_id`, `package_id`, `key` (Identität am Hub), `vpn_address`; gewollt: `deliver_version_id`, `activate_version_id`; gemeldet: `active_version_id`, `staged_version_id`, `report` (JSON der letzten Meldung: Versionen, Transfer, Fehler, Platz), `last_seen` |
| `signage_players` | `signage_player` | `name`, `server_id`, `node_id` (Seite → Start-URL), `key`, `width`, `height`, `orientation` (`landscape`, `portrait`), `input` (`none`, `touch`), `status`, `last_seen` |
| `signage_packages` | `signage_package` | `name`, `node_id` (`NULL` = alles), `auto_activate`, `latest_version_id` |
| `signage_versions` | `signage_version` | `package_id`, `number` (fortlaufend je Package), `manifest_hash`, `files`, `size`, `created`, `created_by`, `released`, `released_by` |
| `signage_deliveries` | `signage_delivery` | Phase 5, als Verlauf: `version_id`, `server_id`, `state` (`queued`, `transferring`, `staged`, `active`, `failed`, `rolled_back`), Zeitpunkte, `message`. Den aktuellen Stand tragen seit Phase 4 die Spalten der Server (gewollt/gemeldet) |
| `signage_events` | `signage_event` | `server_id`, `player_id`, `type`, `message`, `created`, `created_by` — Protokoll aus Meldungen und Aktionen ✓ Phase 5. Den Verlauf der Lieferungen tragen seither die Events (`deliver`, `held`, `activate`, `active`, `rollBack`); `signage_deliveries` ist nicht nötig |
| `signage_commands` | `signage_command` | `server_id`, `player_id` (`NULL`: Server bzw. alle Player), `command`, `created`, `created_by`, `sent`, `done`, `ok`, `result` ✓ Phase 5 |

Geheimnisse (Hub-Schlüssel, WireGuard-Keys) stehen nicht in der DB, sondern
in `config.local.json` unter `packages.signage.hubs.<hub>`
(`system/.cursor/docs/config-struktur.md`).

Ein Server hat genau ein Package. Ein Package kann an mehrere Server gehen
(z. B. zwei Standorte, Ersatzgerät).

---

## 3. Package und Version

`Export\Builder` erzeugt aus einem Package eine Version (Button *Build* in
Packages oder `bin/build.php` für den ersten, großen Bau):

```
var/signage/                          (nicht gesynct)
  store/<sha256>        jede Datei einmal; Versionen sind Hardlinks darauf
  store/hashes.json     Cache [size, mtime, sha256] je Quelldatei → Folgebau in Sekunden
  <package>/<number>/   eine Version, ausgeliefert an der Wurzel ihres Hosts
    manifest.json       meta (package, version, created, contentHash), files: { path: { sha256, size } }
    structure.json      die Gesamtstruktur, siehe unten
    layers/<node>.json  je Seite: title, lang, bodyClass/Id, body (HTML), css, js, meta
    index.html, player/ der Player (aus public/player/ des Pakets)
    css/ js/ var/formats/ var/original/ …   die Dateien des Projekts unter
                        ihrem Pfad relativ zu public/
```

`structure.json`:

```json
{
  "package": { "id": 1, "name": "Dekarium" },
  "start": "/dekarium/",
  "pages":   { "2": { "url": "/insel_01/", "title": "Insel 01", "parent": 1, "layer": "layers/2.json" } },
  "urls":    { "/insel_01/": 2 },
  "players": { "beafc0d2…": { "name": "Insel 01", "server": "dekarium-01", "node": 2, "url": "/insel_01/",
                              "width": 1920, "height": 1080, "orientation": "landscape", "input": "touch" } },
  "assets":  { "css": ["/css/dekarium.css"], "js": ["/js/dekarium.js"], "meta": [ … ] }
}
```

- **Rendern** über HTTP wie ein Besucher (anonym, Browser-UA, damit das
  Projekt-JS dabei ist). `Export\Layer` zerlegt das HTML (`Dom\HTMLDocument`):
  eigenes CSS/JS und Meta in die Assets, der Body ohne CMS-Skripte und
  Layer-Platzhalter in die Layer-Datei.
- **Rebase** (`Export\Rebase`): alle Adressen des Projekts (siteUrl http und
  https, Root, JSON-escaped) wandern an `/` — die Version liegt an der Wurzel
  ihres Hosts. Pfade bleiben wie in `public/`; kein Umschreiben auf
  `media/<sha>`, so funktionieren auch Adressen, die das Projekt-JS selbst
  zusammensetzt.
- **Dateien**: jede adressierte Datei unter `public/` (auch aus CSS:
  `url(…)`, `@import`) kommt mit. Fehlende Bildformate (`var/formats/`, lazy
  erzeugt) holt der Builder per HTTP und erzeugt sie damit.
- **Start-URL** eines Players: `signage_player_node_id` → Seite → URL (schon
  beim Zuweisen geprüft: Seite im Teilbaum des Packages).
- **Inkrementell**: gleicher `contentHash` wie die letzte Version = keine neue
  Version. `Manifest::diff` zeigt je Version `+neu ~geändert −entfernt` und
  die Bytes, die ein Server mit der Vorversion holen muss (Spalten *Changes*,
  *To fetch*).
- Seiten, die nicht mit 200 antworten oder auf einen anderen Pfad umleiten,
  bleiben mit Hinweis draußen.
- Offen: **nur veröffentlichte Seiten** / Zeitfenster (`start`/`end` in
  `structure.json`, Player blendet ein und aus) — heute liefert die Route,
  was ein anonymer Besucher sieht.
- PDF → Bilder und Video-Transcoding sind Sache des Projekts bzw. später
  (E6); das Package nimmt die Medien so, wie die Templates sie ausgeben.

---

## 4. Player

Der Kiosk-Browser hat eine feste URL auf seinem Server:

```
http://<server>/player/?key=<player-key>
```

1. `player/index.html` lädt `player/player.js` — ein eigener, kleiner
   Renderer, nicht der System-Client (E3 entschieden).
2. `player.js` holt `/structure.json` (no-store), sucht sich über `key` in
   `players` und lädt die Layer-Datei der Start-URL.
3. Erste Seite: Meta und CSS laden (abgewartet), dann Titel, `lang`,
   Body-Klasse/-Id und Body setzen, Inline-Skripte ausführen, Projekt-JS
   einmal laden. Danach je Seite das Event `signage:page`.
4. Navigation: Klicks auf Links zu Seiten aus `structure.urls` laden deren
   Layer statt eines Requests; History mit `?key=…&url=…`, `popstate`.
   `window.signagePlayer` für das Projekt-JS.
5. Centrifugo des Servers (`/connection/websocket`, rohes JSON-Protokoll,
   anonym, Kanäle `signage:all` und `signage:player.<key>`): `reload` bei
   neuer Version ✓ 2026-12-08; nicht in der Vorschau (Wurzel ≠ `/`).
   `identify`, `screenOff`/`screenOn`, Status an `signage:status.<key>`
   (URL, Fehler, Zeit, Bildschirm), `hello` an `signage:hello` ✓ Phase 5
   (`server/README.md`). Ohne Verbindung spielt der Player weiter, was er hat, und
   verbindet sich neu (bis 30 s Abstand).

Unbekannter `key`: der Player zeigt seinen Schlüssel groß an (heute), meldet
sich später beim Server; im CMS erscheint er als „New player“ unter dem
Server. Ein Name und eine Seite zuweisen → nächste Version enthält ihn.

`player.js` nimmt seine Wurzel aus der eigenen Adresse (der Ordner über
`player/`): `/` auf dem Server, ein Pfad des CMS in der Vorschau.

**Open** (Vorschau im CMS, Spalte *Open* der Versionen):

```
<root>signage/preview/<package>/<number>/player/?key=<player-key>
```

`Preview\Server` (über `Frontend::early()`, vor Panels und Seiten-Route,
nur `cmsAdmin`/`cmsEditor`) liefert die Dateien der Version; in Text-Dateien
(JSON, CSS, JS, HTML, SVG; nicht `player/`) setzt `Preview\Readdress` den
Pfad vor jede Adresse der Version — umgekehrt zu `Export\Rebase`, nur für
Namen an der Wurzel der Version und erste Segmente der Seiten-URLs. Die
Version selbst bleibt unverändert. Videos mit Range.

Ohne CMS: `php -S 127.0.0.1:8090 -t var/signage/<package>/<number>`, dann
`http://127.0.0.1:8090/player/?key=<player-key>`.

---

## 5. Server

Der fluxo SERVER nutzt einen NanoPi R3S-LTS mit Debian 13 auf dem internen
eMMC. WAN baut den WireGuard-Tunnel nach außen auf. Der separate Player-LAN
liefert im isolierten Profil DHCP, DNS, mDNS und HTTPS ohne Standardroute
für die Player. Provisionierung siehe §12 und
[Betrieb und Wiederherstellung](fluxo-server.plan.md).

Der CMS-Auslieferungsagent läuft aktuell auf einem separaten DEV-System.
Die Integration seiner Auslieferung, Aktivierung und Befehle mit dem
fluxo SERVER ist Teil der weiteren Abnahme.

| Dienst | Aufgabe |
|---|---|
| WireGuard-Client | Verbindung zum Hub |
| Webserver (Caddy) | liefert `current/` und `player/` aus, `/connection/` → Centrifugo |
| Centrifugo | WebSocket zu den Playern: `reload`, Befehle, Status, Presence |
| `signage-agent` | holt Versionen, prüft, schaltet um, meldet an den Hub, führt Befehle aus |

Umgesetzt für DEV in `server/` (✓ 2026-12-08, Phase 4;
[Bedienung des CMS-Agenten](../../server/CMS-AGENT.md)):
Agent in Python 3 (nur Standardbibliothek, auf Debian vorhanden),
`install.sh` (Debian 12, arm64/amd64; Centrifugo mit Prüfsumme von GitHub,
Caddy aus Debian), systemd-Units.

Ablauf einer Version — der Agent **fragt ab** (alle 10 s `POST status`, die
Antwort sagt, was zu tun ist; kein Push nötig, geht durch jede NAT):

1. CMS *Deliver vN* setzt `deliver_version_id` der Server des Packages
   (bei `auto_activate` auch `activate_version_id`).
2. Agent holt `manifest/N`, lädt nur Dateien, deren sha256 sein Store nicht
   hat (`file/<sha256>`, Range → Abbruch wird fortgesetzt), prüft jede.
3. **Stage**: `versions/N` aus Hardlinks, Struktur geprüft (jede Seite hat
   ihren Layer, jeder Player seine Seite, Player-Dateien da). Erst dann
   „gehalten“. Das laufende Programm bleibt aktiv.
4. **Activate** (CMS *Activate*, oder sofort bei `auto_activate`): Symlink
   `current` per rename ersetzt, `reload` auf `signage:all`.
5. Jede Meldung trägt `active`, `versions` (gehalten), `transfer`, `error`,
   `disk` → CMS (`report`, `active_version_id`, `staged_version_id`).
   *Roll back* = Activate der neuesten gehaltenen Version unter der aktiven;
   der Agent behält aktive, gewollte und eine Vorversion, der Store nur
   deren Dateien. Eine unvollständige Version wird nie aktiv.

Getestet 2026-12-08 in WSL (Ubuntu, `install.sh --prefix`) gegen das CMS auf
DEV: v2 3,0 GB in 43 s, v3 als Diff 1 Datei/9 KB, Activate/Roll back aus
dem CMS, Reload über Centrifugo (Node-Client als Player), Fortsetzen einer
halben Datei, ohne Hub (Fehler gemeldet, `current` bleibt). **Nicht
getestet:** Caddy (Download in der Session gesperrt), echtes Gerät, Netz.

Befehle vom CMS (✓ Phase 5): `reboot`, `restart` (Dienste); an Player
weitergereicht: `reload`, `identify`, `screenOff`, `screenOn`. `activate`
und Roll back laufen über die gewollte Version des Servers (Phase 4).
Offen: `sync` (sofort melden), `reboot` eines Players (braucht einen
Agenten auf dem Player, E4).

Getestet 2026-12-08 (Phase 5) in WSL mit echtem `player.js` in headless
Edge (ein Node-Server statt Caddy reichte `/connection/websocket` an
Centrifugo weiter): Presence und Status in der Meldung, Events, *Identify*,
*Reload* (einer/alle), *Screen off/on* über Reload hinweg, unbekannter
Schlüssel → *Add as player*, `restart`/`reboot` ohne sudo-Recht sauber als
*Failed* gemeldet, Befehle nicht doppelt.

---

## 6. Status und Befehle

Gleiches Nachrichtenformat auf allen Wegen (JSON, Version 1):

| Richtung | Nachricht |
|---|---|
| Player → Server | `hello {key}`, `status {url, error, time, screen}` (über Centrifugo, ✓ Phase 5) |
| Server → Hub → CMS | `status {version, staged, players[], info}`, `delivery {version, state, message}`, `event {…}` — **selektiv**: der Hub reicht weiter, was das CMS abonniert |
| CMS → Hub → Server | `deliver {version}`, `activate {version}`, `rollback`, `reboot`, `restart`, `sync` |
| Server → Player | `reload {version}`, `identify`, `screen {on\|off}`, `reboot` |

---

## 7. Hub

| Typ | Wofür | Übertragung |
|---|---|---|
| `local` | DEV, Tests ohne VPN | `var/signage/` ist die Ablage; das CMS selbst spricht das Hub-Protokoll v1 (`signage/hub/v1/`, `src/Hub/Endpoint.php`, ✓ 2026-12-08), der Server zieht und meldet per HTTPS |
| `server` | Betrieb | WireGuard-Server mit Zwischenspeicher: CMS legt die Version ab, Hub leitet an die Server weiter (keine direkte Verbindung CMS ↔ Standort) |
| `remote` | Hub eines Dritten / beim Kunden | wie `server`, Endpunkt und Schlüssel vom Betreiber |

**Hub-Protokoll v1** (Server ↔ Hub, Header `X-Signage-Key: <server key>`) —
Vorschlag als Schnittstelle für Lars' Hub (E1): ein Hub vom Typ `server`
spricht es gegenüber seinen Servern genauso.

```
POST status          Meldung des Agenten → Antwort: deliver {version, contentHash, files, size}, activate, poll
GET  manifest/<n>    manifest.json der Version n seines Packages
GET  file/<sha256>   eine Datei einer Version, die er halten oder spielen soll; Range
```

Für `server`/`remote` braucht das CMS zusätzlich einen Treiber, der Versionen
beim Hub ablegt und den gewollten Stand weitergibt — Schnittstelle (offen, mit
Lars):

```
status(): HubStatus                         erreichbar, Speicher, verbundene Server
servers(): ServerStatus[]                   Status je Server (letzte Meldung)
put(Version): void                          Version ablegen (nur fehlende Dateien)
send(Server, Command): void                 Befehl an einen Server
events(since): Event[]                      Status/Deliveries/Events seit …
```

Die Schnittstelle zum Hub von Lars (API, Authentifizierung, Ablage,
Weiterleitung) wird mit ihm festgelegt; bis dahin läuft alles über `local`.

---

## 8. GUI

Neues Hauptpanel **Signage** (`panels/admin/015_signage/`, nach Pages),
Symbol: zwei Bildschirme, quer und hoch (Duotone, neues SVG — Vorschlag an
Lars über `system/.cursor/team/`).

| Panel | URL | Rechte (`panel.config.json`) | Inhalt |
|---|---|---|---|
| Overview | `/admin/signage/overview/` (erstes Kind, öffnet mit `/admin/signage/`) | `cmsAdmin`, `cmsEditor` | was offline ist, Fehler, was nicht aktuell ist, neue Player; alle Server; letzte Events; Dashboard-Widget *Signage* ✓ Phase 5 |
| Devices | `/admin/signage/devices/` | `cmsAdmin` | Baum Hub ▸ Server ▸ Player |
| Packages | `/admin/signage/packages/` | `cmsAdmin`, `cmsEditor` | Packages und ihre Versionen |

### Devices

```
┌───────────────────────────┬────────────────────────────────────────────────┐
│ Devices     ⌕  ☐ Problems │ ▤ dekarium-01                ● online · 12 s  │
│                           │ [Reboot] [Sync now] [Roll back] [⋯]            │
│ ▾ ◉ hub.systopic.net    ● ├────────────────────────────────────────────────┤
│   ▾ ▤ dekarium-01       ● │ Package  Dekarium · v14 active · v13 fallback  │
│       ▭ Insel 01        ● │ Hub      hub.systopic.net · 10.8.0.12          │
│       ▯ Zeitzeugen      ○ │ Device   NanoPi R6S · 41 °C · 62 % free        │
│       ? New player      ◌ │ ── Players ─────────────────────────────────── │
│   ▸ ▤ hzd-lobby         ● │ ▭ Insel 01    1920×1080  /insel_01/    ● v14   │
│ ▾ ◉ DEV (local)         ● │ ▯ Zeitzeugen  1080×1920  /zeitzeugen/  ○ 3 h   │
│   ▸ ▤ test-lan          ● │ ── Events ──────────────────────────────────── │
│ [+ Hub]                   │ 10:42  v14 activated (oj)                      │
└───────────────────────────┴────────────────────────────────────────────────┘
```

- Pylon: Baum mit Statuspunkt (● online, ○ offline, ◌ unknown), Player mit
  Format-Symbol (▭ landscape, ▯ portrait), Filter „Problems“, Kontextmenü
  (New server, New player, Reboot, …).
- **Hub**: Typ, Endpunkt, Speicher, verbundene Server, Events. *Test
  connection*.
- **Server**: Package, aktive/staged/Fallback-Version, Hardware, Players,
  Events. *Reboot*, *Sync now*, *Roll back*, *Activate*. *Add server* erzeugt
  Key und Setup-Befehl (Einzeiler/QR) für das Image.
- **Player**: Vorschau der Start-Seite im Format des Displays; Felder Name,
  Page (Auswahl im Baum des Packages → Start-URL), Width/Height/Orientation,
  Input. *Reload*, *Identify*, *Screen off/on*, *Reboot*.

### Packages

```
┌───────────────────────────┬────────────────────────────────────────────────────────┐
│ Packages                  │ Dekarium                                               │
│                           │ Source: „Dekarium“ (node 12) · Servers: dekarium-01    │
│ ▸ Dekarium         v14  ● │ [Build]  since v14: 3 pages, 2 media, +48 MB           │
│ ▸ Test (all)       v41  ○ ├────────────────────────────────────────────────────────┤
│                           │ Version  Created       By    Files  Size   dekarium-01 │
│ [+ Package]               │ v15      today 11:02   oj    +5 −1  48 MB  [Deliver]   │
│                           │ v14      05.12. 16:10  oj    +2     3 MB   ● active    │
│                           │ v13      03.12. 09:30  lars  +140   2,9 GB fallback    │
│                           │ [Open locally] [Manifest] [Diff to v14]                │
└───────────────────────────┴────────────────────────────────────────────────────────┘
```

- **Package**: Name, Source (Knoten oder „all“), Servers, Auto-activate.
- **Build** zeigt vorher den Diff; **Deliver** legt die Version beim Hub ab,
  die Spalte je Server zeigt `queued → transferring → staged → active`.
  ✓ 2026-12-08 als *Deliver* je Version; die Server-Tabelle zeigt *Plays*,
  *Holds*, *Wanted* bzw. den Transfer. *Activate*/*Roll back* am Server
  (Devices), dort auch *Setup* (Befehl für `install.sh`).
- **Open** spielt die Version aus `var/signage/` im Browser ab (neuer Tab),
  als Start-Seite oder als einer der Player der Version (§4). ✓ 2026-12-08
- In Pages: Kontextmenü „Signage package from here“, im Seitenkopf
  „live in Dekarium v14“.

---

## 9. Paketstruktur `systopic/signage`

```
src/Tables/{Hubs,Servers,Players,Packages,Versions,Deliveries,Events}/
src/Export/        Builder, Layer, Rebase, Store, Manifest, Cli      ✓ 2026-12-08
src/Hub/           Endpoint (Hub-Protokoll v1 für `local`)          ✓ 2026-12-08
                   später: Hub (Interface), Server, Command, Status
src/Http/Send.php  Antworten vor dem Panel-Baum (Datei mit Range, JSON)
src/Import/        Hotfolder, HotfolderName                  ✓ 2026-11-26 (HZD-Altstand)
panels/admin/015_signage/   Overview, devices/, packages/
src/Preview/       Server, Readdress (Vorschau im CMS)            ✓ 2026-12-08
src/Frontend.php, preview.php  Einstieg der Vorschau (Frontend::early)
public/player/     index.html, player.js (Renderer; Transport folgt) ✓ 2026-12-08
hub.php            Einstieg des Hub-Protokolls (Frontend::early)
server/            Image: install.sh (Debian/NanoPi), Caddyfile, centrifugo.json,
                   signage-agent, systemd-Units, Netz (WAN/LAN, DHCP)
bin/import-hotfolder.php                                     ✓ 2026-11-26
bin/build.php                                                ✓ 2026-12-08
```

---

## 10. Phasen

Erster Fall: **Dekarium** (Templates fertig, Bedarf an der Offline-Box).

| # | Schritt | Stand |
|---|---|---|
| 1 | Tabellen, Hauptpanel Signage mit Devices/Packages (Anlegen, Bearbeiten), Player an Seite | ✓ 2026-12-08 (Test: dekarium.screens) |
| 2 | Builder: Version nach `var/signage/`, `structure.json`, Layer, Medien, Manifest, Diff | ✓ 2026-12-08 (Dekarium: 336 Dateien, 2,9 GB; Folgebau 3 s) |
| 3 | Player-Loader: Version im Browser lauffähig (*Open locally*), Navigation offline | ✓ 2026-12-08: Renderer, *Open* (Vorschau im CMS), Navigation über Layer (headless Edge an `/` und unter Pfad); offen: Test am Touch-Gerät |
| 4 | Hub `local` + Server-Image auf NanoPi: Download, Stage, Activate, `reload`, Rollback; Test ohne Netz | ✓ 2026-12-08 in WSL (§5); offen: Caddy-Test, NanoPi, Netz (WAN/LAN, DHCP) |
| 5 | Status und Befehle (Events, Reboot, Identify), Overview | ✓ 2026-12-08 in WSL (§5): Befehle über Hub-Antwort und Centrifugo, Player-Status und Presence, Events, Overview und Dashboard-Widget; offen: `sudo` am echten Gerät, Bildschirm wirklich aus (E4) |
| 6 | DEV-Server auf dem lokalen Webserver (ohne Lars): aktive Version unter `public/signage/…`, Player als Browserfenster, Status und Befehle ohne NanoPi | |
| 6b | Hub `server` (mit Lars): VPN, Zwischenspeicher, Weiterleitung | |
| 7 | Dekarium vor Ort in Betrieb | |
| 8 | HZD-Lobby: Wand + Touch (Zustand in der Wand, Anhang A) | |

---

## 11. Offene Entscheidungen

| # | Frage | Vorschlag |
|---|---|---|
| E1 | Schnittstelle zu Lars' Hub (API, Auth, Ablage) | gemeinsam festlegen; Hub-Protokoll v1 (§7, `src/Hub/Endpoint.php`) als Vorschlag für die Seite Server ↔ Hub |
| E2 | Identifikation des Players | `key` in der Kiosk-URL; später optional über MAC aus den DHCP-Leases des Servers |
| E3 | Renderer im Player | ✓ entschieden 2026-12-08: eigener kleiner Renderer (`player.js`), nicht der System-Client |
| E4 | Hardware/OS der Player, Reboot | Player-Agent nötig für `reboot`/`screen`; abhängig vom Gerät (NanoPi, Mini-PC, Android-Box) |
| E5 | Freigabe | Vier-Augen optional je Package (`released_by` ≠ `created_by`) |
| E6 | Medien | so wie die Templates sie ausgeben; Transcoding (ffmpeg) später |
| E7 | Mehrere Packages je Server | vorerst nein (ein Server = ein Package) |

---

## 12. fluxo SERVER provisionieren und ans Standortnetz anschließen

1. **Feste Geräte-ID vergeben.** Server und Player teilen die vierstellige
   Nummernreihe ab `1001`. Die nächste freie Nummer vor der Einrichtung im
   internen Geräteverzeichnis außerhalb des Repositories eintragen.
   `fluxo-server install` übernimmt die zugewiesene oder die bereits auf
   dem Gerät hinterlegte Nummer. Aus `5873` wird der feste Gerätename
   `fluxo-5873`. Ein erneuter Installationslauf übernimmt diese Identität.
   Die Gerätekopplung im CMS unter **Screens → fluxo SERVER** verknüpft die ID
   mit dem zugehörigen WireGuard-Peer. Die ID dient zur Zuordnung. Der
   tatsächliche Zugriff setzt den registrierten Peer und die Berechtigung
   für den jeweiligen Dienst voraus.
2. **Standortlabel optional vergeben.** Der Manager nimmt ein frei
   formuliertes Label entgegen und zeigt vor dem Speichern die daraus
   abgeleitete URL. Aus „LED-Wand Foyer“ wird der DNS-Alias
   `led-wand-foyer`. Leerzeichen werden zu Bindestrichen, Umlaute werden
   zu `ae`, `oe` und `ue`, `ß` wird zu `ss`. Der vorgeschlagene Alias
   kann separat bearbeitet werden. Er hat maximal 63 Zeichen, beginnt
   mit einem Kleinbuchstaben, enthält Kleinbuchstaben, Ziffern und
   Bindestriche und endet mit einem Buchstaben oder einer Ziffer.
   Bereits belegte oder reservierte Namen wie `localhost` und
   `fluxo-####` sind als Alias gesperrt. Änderungen am Anzeigetext
   lassen einen bereits vergebenen Alias bestehen. Bei einem
   Gerätetausch kann der Standort den Alias auf eine vorprovisionierte
   Ersatzbox umziehen. Geräte-ID und VPN-Schlüssel bleiben gerätebezogen.
3. **Lokale HTTPS-Adressen ausgeben.** Im isolierten Player-LAN sind
   `https://fluxo-5873.local/` und mit vergebenem Alias
   `https://led-wand-foyer.local/` die per mDNS verfügbaren Adressen.
   Die Kurznamen `https://fluxo-5873/` und `https://led-wand-foyer/`
   bleiben über DNS erreichbar. Jede URL verwendet genau einen lokalen
   Hostnamen. Alle zeigen auf dieselbe LAN-IP und liefern dieselben
   Pfade und Dienste aus. Die vorgesehenen Player müssen die Kurznamen
   über ihren lokalen DNS auflösen können. Caddy bekommt für jeden
   aktiven Namen ein passendes Zertifikat der internen CA. Deren
   Stammzertifikat wird beim Player-Onboarding installiert. Der
   Standortalias kann die feste Start-URL der Player sein. Die
   CMS-Verbindung verwendet weiterhin die VPN-Adresse des Servers.
4. **LAN-Modus auswählen.** Am eigenen, isolierten Player-Switch vergibt
   der Server per dnsmasq IPv4-Adressen und kündigt sich als lokalen
   DNS-Resolver an. Zusätzlich kündigt er beide `.local`-Namen per mDNS
   nur auf diesem Port an. Im bestehenden Kundennetz kommen Adressen und
   Namensauflösung von der Standort-IT. Dort läuft der fluxo SERVER mit
   reservierter oder fest zugewiesener LAN-IP. DHCP und mDNS sind in diesem Modus aus.

| Vorgabe für einen isolierten Player-Switch | Beispielwert |
|---|---|
| LAN-Subnetz | `172.27.73.0/24` |
| Server und lokaler DNS | `172.27.73.1` |
| DHCP-Pool für Player | `172.27.73.50–172.27.73.199` |
| Standardroute für Player | Im isolierten Netz per DHCP keine anbieten |

Das Subnetz ist ein überschreibbarer Vorschlag. Die Installation prüft es
gegen bekannte WAN-Netze und WireGuard-Routen. Die Standort-IT prüft es
zusätzlich gegen ihren Adressplan. WAN bezieht seine Verbindung vom
Standortrouter und baut den WireGuard-Tunnel nach außen auf. DHCP am
Server ist ausschließlich für den isolierten LAN-Port vorgesehen.
Zwischen LAN und WAN gibt es keine Weiterleitung. Damit versorgt die
Box Player mit Inhalten und DNS, ohne ihnen einen Internet-Uplink
bereitzustellen.

Geräte-ID, Alias, Netzkonfiguration und Identität liegen im persistenten
Datenbereich. Bei einem System-Rückfall werden DHCP, DNS und mDNS daraus erneut
konfiguriert. Bei einer Neueinrichtung liefert das CMS die Standortdaten
und Spielerzuordnungen. Die Inbetriebnahme prüft eine DHCP-Zuweisung am
Player-Port im isolierten Modus, die aktiven HTTPS-Namen auf den
vorgesehenen Playern, das Ausbleiben von DHCP-Antworten am WAN-Port und
die lokale Wiedergabe ohne VPN.

---

## Anhang A — HZD-Lobby (Altstand Hotfolder, Wand + Touch)

Bestand: Hotfolder `var/media/` (`4x2A_Titel.pdf` = Rasterplatz + Flags,
`R` Rubrik, `A` Autoplay, `H` hervorgehoben, `screensaver_*` Playlist,
`Welcome.txt`, `config.txt`) und ein PHP-WebSocket-Server, der den Zustand
hält. Übernommen mit `bin/import-hotfolder.php` (27 Seiten, 69 Medien;
Templates `signage_start`, `signage_topic`, `signage_section`,
`signage_playlist`, Details in `docs/signage.md`).

Für Phase 8 bleibt der Ansatz: **die Wand führt den Zustand** (Thema,
Folie, Video, Autoplay, Bildschirmschoner), das Touch schickt nur Befehle
(`select`, `close`, `slide`, `video`) über den Centrifugo des Servers, die
Wand veröffentlicht `state`. Beides sind Player desselben Servers; PDF →
Folien beim Bau der Version.
