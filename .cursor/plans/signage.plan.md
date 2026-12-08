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
| `signage_servers` | `signage_server` | `name`, `hub_id`, `package_id`, `key` (Identität am Hub), `vpn_address`, `active_version_id`, `staged_version_id`, `status`, `last_seen`, `info` (JSON: Hardware, Temperatur, Platz) |
| `signage_players` | `signage_player` | `name`, `server_id`, `node_id` (Seite → Start-URL), `key`, `width`, `height`, `orientation` (`landscape`, `portrait`), `input` (`none`, `touch`), `status`, `last_seen` |
| `signage_packages` | `signage_package` | `name`, `node_id` (`NULL` = alles), `auto_activate`, `latest_version_id` |
| `signage_versions` | `signage_version` | `package_id`, `number` (fortlaufend je Package), `manifest_hash`, `files`, `size`, `created`, `created_by`, `released`, `released_by` |
| `signage_deliveries` | `signage_delivery` | `version_id`, `server_id`, `state` (`queued`, `transferring`, `staged`, `active`, `failed`, `rolled_back`), Zeitpunkte, `message` |
| `signage_events` | `signage_event` | `server_id`, `player_id`, `type`, `message`, `created` — Protokoll aus Status und Aktionen |

Geheimnisse (Hub-Schlüssel, WireGuard-Keys) stehen nicht in der DB, sondern
in `config.local.json` unter `packages.signage.hubs.<hub>`
(`system/.cursor/docs/config-struktur.md`).

Ein Server hat genau ein Package. Ein Package kann an mehrere Server gehen
(z. B. zwei Standorte, Ersatzgerät).

---

## 3. Package und Version

`Export\Builder` erzeugt aus einem Package eine Version:

```
var/signage/<package>/<number>/       (nicht gesynct)
  manifest.json         package, number, created, created_by, files: { path: { sha256, size } }
  structure.json        die Gesamtstruktur, siehe unten
  layers/<page>.json    je URL die strukturierte Einzeldatei: das, was der
                        PagesRenderer dem Client beim Seitenwechsel liefert
  assets/               CSS, Schriften, JS des Projekts und der Player-Loader
  media/<sha256>.<ext>  alle verwendeten Medien, inhaltsadressiert → inkrementell
```

`structure.json`:

```json
{
  "package": "dekarium", "version": 15, "created": "2026-12-08T11:02:00+01:00",
  "root": 12,
  "pages": {
    "12": { "url": "/", "layer": "layers/12.json", "parent": null, "template": "100_dekarium" },
    "14": { "url": "/insel_01/", "layer": "layers/14.json", "parent": 12, "template": "200_insel01" }
  },
  "players": {
    "a7f3…": { "name": "Insel 01", "node_id": 14, "url": "/insel_01/",
               "width": 1920, "height": 1080, "orientation": "landscape", "input": "touch" }
  },
  "assets": { "css": ["assets/css/dekarium.css"], "js": ["assets/js/…"] }
}
```

- **Start-URL** eines Players: `signage_player_node_id` → Seite → URL; der
  Builder schreibt sie in `players`. Liegt die Seite nicht im Teilbaum des
  Packages, bricht der Bau mit einer Meldung ab.
- **Rendern** über die normale Route mit einem Export-Schalter: Medien-URLs
  zeigen auf `media/<sha256>.<ext>`, Links auf die URL der Zielseite (die
  `structure.json` löst sie auf), keine CMS-Skripte, kein Relay zum CMS.
  Dekarium hat dafür schon `dekariumAsset()` — das wird die allgemeine
  Abbildung im Paket.
- **Nur veröffentlichte Seiten** (Veröffentlichungsfenster von cms). Seiten
  mit Zeitfenster kommen mit `start`/`end` ins Package, der Player blendet
  sie zeitgesteuert ein und aus.
- **Diff**: vor dem Bau zeigt die GUI, was sich seit der letzten Version
  geändert hat (Seiten, Medien, Bytes zur Übertragung). Gleicher
  `manifest_hash` = keine neue Version.
- PDF → Bilder und Video-Transcoding sind Sache des Projekts bzw. später
  (E6); das Package nimmt die Medien so, wie die Templates sie ausgeben.

---

## 4. Player

Der Kiosk-Browser hat eine feste URL auf seinem Server:

```
http://<server>/player/?key=<player-key>
```

1. `player/index.html` lädt den **Loader** (`player.js`).
2. Der Loader holt `current/structure.json`, sucht sich über `key` in
   `players`, setzt Größe/Ausrichtung und lädt `layers/<start>.json`.
3. Die Seite wird gerendert; Navigation (Touch, Links) lädt die Layer-Datei
   der Ziel-URL statt eines Requests ans CMS.
4. Der Loader verbindet sich mit dem Centrifugo des Servers (Kanal des
   Players und des Servers): `reload` bei neuer Version, `identify`,
   `screen on|off`; er meldet `status` (URL, Version, Fehler).
5. Ohne Verbindung spielt der Player weiter, was er hat.

Unbekannter `key`: der Player zeigt seinen Schlüssel groß an und meldet sich
beim Server; im CMS erscheint er als „New player“ unter dem Server. Ein Name
und eine Seite zuweisen → nächste Version enthält ihn.

Zu klären am Client-Kern (`public/js/core/`, Oliver): die Strecke
Seitenwechsel → Layer so öffnen, dass ein Transport „Datei aus dem Package“
statt Request möglich ist. Bis dahin ein eigener, kleiner Renderer im Loader.

---

## 5. Server

NanoPi (z. B. R6S, 2× LAN): WAN-Port ins Kundennetz (nur ausgehend), LAN-Port
ins Player-Netz (eigenes Subnetz, DHCP, Gateway). Debian, ein Image für alle.

| Dienst | Aufgabe |
|---|---|
| WireGuard-Client | Verbindung zum Hub |
| Webserver (Caddy) | liefert `current/` und `player/` aus, `/connection/` → Centrifugo |
| Centrifugo | WebSocket zu den Playern: `reload`, Befehle, Status, Presence |
| `signage-agent` | holt Versionen, prüft, schaltet um, meldet an den Hub, führt Befehle aus |

Ablauf einer Version:

1. Agent erfährt vom Hub von einer neuen Version (Push oder Abfrage).
2. Holt `manifest.json`, vergleicht mit seinem Hash-Store, lädt nur fehlende
   Dateien (Diff).
3. **Stage**: Vollständigkeit, sha256, `structure.json` lesbar, jede Start-
   URL vorhanden. Das laufende Programm bleibt aktiv.
4. **Activate** (sofort bei `auto_activate`, sonst auf Befehl): Symlink
   `current` atomar umschalten, `reload` an alle Player.
5. Meldet `staged`/`active`/`failed` an den Hub → CMS (`signage_deliveries`).
   Rollback = Activate der Vorversion; ein unvollständiges Paket wird nie aktiv.

Befehle vom CMS: `reboot`, `restart` (Dienste), `sync`, `activate <n>`,
`rollback`, an Player weitergereicht: `reload`, `identify`, `screen`,
`reboot` (braucht einen Agenten auf dem Player, E4).

---

## 6. Status und Befehle

Gleiches Nachrichtenformat auf allen Wegen (JSON, Version 1):

| Richtung | Nachricht |
|---|---|
| Player → Server | `hello {key}`, `status {url, version, error}` |
| Server → Hub → CMS | `status {version, staged, players[], info}`, `delivery {version, state, message}`, `event {…}` — **selektiv**: der Hub reicht weiter, was das CMS abonniert |
| CMS → Hub → Server | `deliver {version}`, `activate {version}`, `rollback`, `reboot`, `restart`, `sync` |
| Server → Player | `reload {version}`, `identify`, `screen {on\|off}`, `reboot` |

---

## 7. Hub

| Typ | Wofür | Übertragung |
|---|---|---|
| `local` | DEV, Tests ohne VPN | `var/signage/` ist die Ablage; der Server im LAN zieht per Download (token-geschützte Route des CMS), meldet per HTTP |
| `server` | Betrieb | WireGuard-Server mit Zwischenspeicher: CMS legt die Version ab, Hub leitet an die Server weiter (keine direkte Verbindung CMS ↔ Standort) |
| `remote` | Hub eines Dritten / beim Kunden | wie `server`, Endpunkt und Schlüssel vom Betreiber |

Im Paket ein Treiber je Typ (`src/Hub/{Hub,Local,Server}.php`) mit derselben
Schnittstelle:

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
| Overview | `/admin/signage/` | `cmsAdmin`, `cmsEditor` | was offline ist, was nicht aktuell ist, letzte Deliveries; Dashboard-Widget `signage.status` |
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
- **Open locally** spielt die Version aus `var/signage/` im Browser ab,
  wählbar als welcher Player.
- In Pages: Kontextmenü „Signage package from here“, im Seitenkopf
  „live in Dekarium v14“.

---

## 9. Paketstruktur `systopic/signage`

```
src/Tables/{Hubs,Servers,Players,Packages,Versions,Deliveries,Events}/
src/Export/        Builder, Manifest, Structure, LayerWriter, MediaMap
src/Hub/           Hub (Interface), Local, Server, Command, Status
src/Import/        Hotfolder, HotfolderName                  ✓ 2026-11-26 (HZD-Altstand)
panels/admin/015_signage/   Overview, devices/, packages/
public/player/     index.html, player.js (Loader, Renderer, Transport)
public/hub/        Route für den Hub-Typ local (Download der Versionen per Token)
server/            Image: install.sh (Debian/NanoPi), Caddyfile, centrifugo.json,
                   signage-agent, systemd-Units, Netz (WAN/LAN, DHCP)
bin/import-hotfolder.php                                     ✓ 2026-11-26
```

---

## 10. Phasen

Erster Fall: **Dekarium** (Templates fertig, Bedarf an der Offline-Box).

| # | Schritt | Stand |
|---|---|---|
| 1 | Tabellen, Hauptpanel Signage mit Devices/Packages (Anlegen, Bearbeiten), Player an Seite | ✓ 2026-12-08 (Test: dekarium.screens) |
| 2 | Builder: Version nach `var/signage/`, `structure.json`, Layer, Medien, Manifest, Diff | |
| 3 | Player-Loader: Version im Browser lauffähig (*Open locally*), Navigation offline | |
| 4 | Hub `local` + Server-Image auf NanoPi: Download, Stage, Activate, `reload`, Rollback; Test ohne Netz | |
| 5 | Status und Befehle (Events, Reboot, Identify), Overview | |
| 6 | Hub `server` (mit Lars): VPN, Zwischenspeicher, Weiterleitung | |
| 7 | Dekarium vor Ort in Betrieb | |
| 8 | HZD-Lobby: Wand + Touch (Zustand in der Wand, Anhang A) | |

---

## 11. Offene Entscheidungen

| # | Frage | Vorschlag |
|---|---|---|
| E1 | Schnittstelle zu Lars' Hub (API, Auth, Ablage) | gemeinsam festlegen; `Hub\Local` als Referenz der Schnittstelle |
| E2 | Identifikation des Players | `key` in der Kiosk-URL; später optional über MAC aus den DHCP-Leases des Servers |
| E3 | Renderer im Player | Client-Kern mit Datei-Transport, sonst eigener kleiner Renderer im Loader |
| E4 | Hardware/OS der Player, Reboot | Player-Agent nötig für `reboot`/`screen`; abhängig vom Gerät (NanoPi, Mini-PC, Android-Box) |
| E5 | Freigabe | Vier-Augen optional je Package (`released_by` ≠ `created_by`) |
| E6 | Medien | so wie die Templates sie ausgeben; Transcoding (ffmpeg) später |
| E7 | Mehrere Packages je Server | vorerst nein (ein Server = ein Package) |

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
